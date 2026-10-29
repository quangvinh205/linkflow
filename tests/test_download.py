"""Real downloader + FFmpeg integration against a generated local fixture.

Only the test overrides metadata; production URL/network guards stay enabled.
"""
import functools
import hashlib
import http.server
import shutil
import subprocess
import threading
import re

import pytest
from fastapi.testclient import TestClient

from app import adapters, config, store
from app.engine_worker import verify_file
from app.main import create_app


def test_real_download_verify_and_serve(monkeypatch, tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Requires FFmpeg and FFprobe")
    source = tmp_path / "source"
    source.mkdir()
    fixture = source / "fixture.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(fixture)], check=True, capture_output=True)

    class Silent(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args): pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Silent, directory=str(source)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        async def fixture_info(url):
            return {"id": "local-fixture", "title": "Video kiểm thử tiếng Việt", "formats": [{"url": f"http://127.0.0.1:{server.server_port}/fixture.mp4", "ext": "mp4", "format_id": "test", "height": 90, "vcodec": "h264", "acodec": "aac", "protocol": "http"}]}
        monkeypatch.setattr(adapters, "douyin_info", fixture_info)
        job, _ = store.create("https://www.douyin.com/video/123", "douyin", "720")
        store.update(job["id"], metadata={"engine_name": "f2"})
        events = []
        path = adapters.download_video(store.get(job["id"]), events.append)
        assert path.parent == config.DOWNLOADS
        assert re.fullmatch(r'\d{2}-\d{2}-\d{2}(?:_\d+)?\.mp4', path.name)
        verify_file(path)
        assert hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(fixture.read_bytes()).digest()
        assert any(event["status"] == "finished" for event in events)
        store.update(job["id"], state="completed", file_path=str(path.resolve()), file_size=path.stat().st_size)
        with TestClient(create_app(start_worker=False)) as client:
            response = client.get(f'/api/jobs/{job["id"]}/file')
            assert response.status_code == 200 and response.content == fixture.read_bytes()
            assert "attachment" in response.headers["content-disposition"]
            assert f'filename="{path.name}"' in response.headers['content-disposition']
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_invalid_video_not_marked_complete(tmp_path):
    path = tmp_path / "bad.mp4"
    path.write_bytes(b"not a video" * 100)
    with pytest.raises(adapters.EngineError):
        verify_file(path)
