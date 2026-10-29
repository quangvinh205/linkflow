import asyncio
import importlib.util
import os
import secrets
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, sessions, store
from . import douyin_guest
from .queue import Supervisor
from .security import extract_urls, normalize_url
from .browser_lifetime import BrowserLifetime
from .cleanup import cleanup_downloads

TOKEN = secrets.token_urlsafe(32)
QUALITY = Literal["best", "2160", "1080", "720", "480", "360"]
ENGINE = Literal["auto", "yt-dlp", "f2"]


def instance_lock():
    """One scheduler per database, even if the app is launched twice."""
    f = (config.DATA / ".instance.lock").open("a+b")
    # Windows forbids even reading a byte locked by another process.
    # Locking beyond EOF is supported; no initialization is needed.
    f.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise RuntimeError("LinkFlow đã chạy với database này. Chỉ mở một phiên server.") from None
    return f


def create_app(start_worker=True, on_browser_exit=None):
    browser_lifetime = BrowserLifetime()

    async def watch_browser():
        while True:
            await asyncio.sleep(.5)
            if browser_lifetime.should_stop():
                on_browser_exit()
                return

    @asynccontextmanager
    async def lifespan(app):
        store.init()
        lock = instance_lock() if start_worker else None
        app.state.supervisor = Supervisor()
        if start_worker:
            app.state.supervisor.start()
        watcher = asyncio.create_task(watch_browser()) if on_browser_exit else None
        try:
            yield
        finally:
            if watcher:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)
            if start_worker:
                app.state.supervisor.close()
            if lock:
                lock.close()

    app = FastAPI(title="LinkFlow", version="0.2.1", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.browser_lifetime = browser_lifetime

    def allowed_origin(value, host):
        try:
            return urlsplit(value).scheme == "http" and urlsplit(value).netloc == host
        except ValueError:
            return False

    @app.middleware("http")
    async def local_guard(request: Request, call_next):
        host = request.headers.get("host", "")
        try:
            hostname = urlsplit("http://" + host).hostname
        except ValueError:
            hostname = None
        if hostname not in {"127.0.0.1", "localhost", "::1", "testserver"}:
            return JSONResponse({"detail": "Bản cá nhân chỉ phục vụ trên localhost."}, status_code=403)
        origin = request.headers.get("origin")
        if origin and not allowed_origin(origin, host):
            return JSONResponse({"detail": "Nguồn yêu cầu không được phép."}, status_code=403)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if not secrets.compare_digest(request.headers.get("x-csrf-token", ""), TOKEN):
                return JSONResponse({"detail": "Phiên trang đã thay đổi. Hãy tải lại trang."}, status_code=403)
            size = request.headers.get("content-length", "0")
            if not size.isdigit() or int(size) > 300000:
                return JSONResponse({"detail": "Nội dung yêu cầu quá lớn."}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.get("/")
    def index():
        return FileResponse(config.ROOT / "app" / "static" / "index.html")

    @app.get("/api/bootstrap")
    def bootstrap():
        from yt_dlp.version import __version__
        settings = store.settings()
        return {"csrf": TOKEN, "settings": settings, "platforms": {k: v[0] for k, v in config.PLATFORMS.items()},
                "sessions": sessions.status(), "douyin_guest": douyin_guest.status(), "environment": {
                    "yt_dlp": __version__, "f2": importlib.util.find_spec("f2") is not None,
                    "ffmpeg": bool(shutil.which("ffmpeg")), "ffprobe": bool(shutil.which("ffprobe")),
                    "download_directory": str(config.DOWNLOADS), "version": "0.2.1"}}

    @app.get("/api/douyin/guest")
    def guest_status():
        return douyin_guest.status()

    class BrowserTab(BaseModel):
        client_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")

    @app.post("/api/browser/heartbeat")
    async def browser_heartbeat(payload: BrowserTab):
        browser_lifetime.heartbeat(payload.client_id)
        return {"ok": True}

    @app.post("/api/browser/close")
    async def browser_close(payload: BrowserTab):
        browser_lifetime.disconnect(payload.client_id)
        return {"ok": True}

    @app.get("/api/jobs")
    def jobs():
        return [store.public(j) for j in store.jobs()]

    @app.get('/api/cleanup')
    def cleanup_preview():
        with app.state.supervisor.lock:
            return cleanup_downloads(running_ids=app.state.supervisor.children)

    @app.post('/api/cleanup')
    def cleanup_files():
        with app.state.supervisor.lock:
            return cleanup_downloads(delete=True, running_ids=app.state.supervisor.children)

    @app.get('/api/cleanup/downloaded')
    def downloaded_cleanup_preview():
        with app.state.supervisor.lock:
            return cleanup_downloads(include_videos=True, running_ids=app.state.supervisor.children)

    @app.post('/api/cleanup/downloaded')
    def delete_downloaded_videos():
        with app.state.supervisor.lock:
            return cleanup_downloads(delete=True, include_videos=True, running_ids=app.state.supervisor.children)

    class AddJobs(BaseModel):
        text: str = Field(min_length=1, max_length=30000)
        quality: QUALITY = "1080"
        engine: ENGINE = "auto"
        auto_start: bool = False

    @app.post("/api/jobs", status_code=202)
    def add_jobs(payload: AddJobs):
        urls = extract_urls(payload.text)
        if not urls:
            raise HTTPException(400, "Chưa tìm thấy link HTTP(S). Bạn có thể dán cả nội dung chia sẻ chứa link.")
        if len(urls) > 50:
            raise HTTPException(400, "Mỗi lượt nhận tối đa 50 link.")
        if sum(j["state"] in config.ACTIVE for j in store.jobs()) + len(urls) > 100:
            raise HTTPException(429, "Hàng đợi đã đầy. Hãy đợi các tác vụ hiện tại hoàn tất.")
        added, errors = [], []
        for url in urls:
            try:
                normalized, platform = normalize_url(url)
                job, created = store.create(normalized, platform, payload.quality, payload.engine, payload.auto_start)
                added.append({"job": store.public(job), "created": created})
            except ValueError as e:
                errors.append({"url": url, "message": str(e)})
        return {"added": added, "errors": errors}

    def require_job(job_id):
        job = store.get(job_id)
        if not job:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        return job

    class StartJob(BaseModel):
        quality: QUALITY = "1080"

    @app.post("/api/jobs/{job_id}/start")
    def start_job(job_id: str, payload: StartJob):
        job = require_job(job_id)
        if job["state"] != "ready":
            raise HTTPException(409, "Tác vụ chưa sẵn sàng để tải.")
        store.update(job_id, state="queued", quality=payload.quality, message="Đang chờ tải", error_code="", retry_at=0)
        return store.public(store.get(job_id))

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        job = require_job(job_id)
        if job["state"] not in config.ACTIVE | {"ready"}:
            raise HTTPException(409, "Tác vụ đã dừng.")
        app.state.supervisor.cancel(job_id)
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str):
        job = require_job(job_id)
        if job["state"] not in {"failed", "canceled", "waiting_auth"}:
            raise HTTPException(409, "Chỉ thử lại tác vụ đã lỗi hoặc hủy.")
        store.update(job_id, state="pending", message="Đang phân tích lại", progress=0, speed=0, attempt=0,
                     error_code="", retry_at=0, auto_start=1)
        return {"ok": True}

    @app.get("/api/jobs/{job_id}/file")
    def get_file(job_id: str, preview: bool = False):
        job = require_job(job_id)
        if job["state"] != "completed" or not job["file_path"]:
            raise HTTPException(409, "File chưa tải xong.")
        path = Path(job["file_path"]).resolve()
        if not path.is_relative_to(config.DOWNLOADS) or not path.is_file():
            raise HTTPException(404, "File không còn trong thư mục tải. Có thể bạn đã di chuyển hoặc xóa file.")
        return FileResponse(path, filename=path.name, content_disposition_type="inline" if preview else "attachment")

    class Settings(BaseModel):
        quality: QUALITY
        concurrency: int = Field(ge=1, le=3)
        engine: ENGINE

    @app.patch("/api/settings")
    def settings(payload: Settings):
        if payload.engine == "f2" and importlib.util.find_spec("f2") is None:
            raise HTTPException(400, "F2 chưa được cài. Hãy chọn Tự động hoặc yt-dlp.")
        store.save_settings(payload.model_dump())
        return store.settings()

    class CookiePayload(BaseModel):
        text: str = Field(max_length=262144)

    @app.put("/api/sessions/{platform}")
    def save_cookie(platform: str, payload: CookiePayload):
        if platform not in config.PLATFORMS:
            raise HTTPException(404, "Nền tảng không hợp lệ.")
        sessions.save(platform, payload.text)
        return {"sessions": sessions.status()}

    @app.delete("/api/sessions/{platform}")
    def delete_cookie(platform: str):
        sessions.remove(platform)
        return {"sessions": sessions.status()}

    @app.websocket("/ws/jobs")
    async def events(websocket: WebSocket):
        host = websocket.headers.get("host", "")
        if (urlsplit("http://" + host).hostname not in {"127.0.0.1", "localhost", "::1", "testserver"}
                or not allowed_origin(websocket.headers.get("origin", ""), host)):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            auth = await asyncio.wait_for(websocket.receive_json(), timeout=5)
            if not isinstance(auth, dict) or not isinstance(auth.get("token"), str) or not secrets.compare_digest(auth["token"], TOKEN):
                await websocket.close(code=1008)
                return
        except (asyncio.TimeoutError, ValueError, WebSocketDisconnect):
            await websocket.close(code=1008)
            return
        client_id = auth.get("client_id")
        if client_id is not None:
            try:
                client_id = BrowserTab(client_id=client_id).client_id
            except ValueError:
                await websocket.close(code=1008)
                return
            browser_lifetime.connect(client_id)
        previous = None
        try:
            while True:
                current = [store.public(j) for j in store.jobs()]
                if current != previous:
                    await websocket.send_json(current)
                    previous = current
                else:
                    await websocket.send_json({"ping": int(time.time())})
                await asyncio.sleep(1)
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass
        finally:
            if client_id:
                browser_lifetime.disconnect(client_id)

    app.mount("/static", StaticFiles(directory=config.ROOT / "app" / "static"), name="static")
    return app


app = create_app()
