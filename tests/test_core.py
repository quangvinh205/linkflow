import socket
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import config, sessions, store
from app.main import create_app
from app.security import extract_urls, is_public_ip, normalize_url


@pytest.fixture
def client():
    with TestClient(create_app(start_worker=False)) as client:
        csrf = client.get("/api/bootstrap").json()["csrf"]
        client.headers["x-csrf-token"] = csrf
        yield client


def add(client, **kw):
    return client.post("/api/jobs", json={"text": "https://www.youtube.com/watch?v=example", **kw})


def test_share_text_and_host_validation():
    urls = extract_urls("Dán chia sẻ https://v.douyin.com/abc/。\nhttps://www.youtube.com/watch?v=abc")
    assert len(urls) == 2
    assert normalize_url(urls[0])[1] == "douyin"
    for url in ["http://127.0.0.1/a", "https://douyin.com.attacker.test/v", "https://user:pass@douyin.com/v", "https://youtube.com:8080/v"]:
        with pytest.raises(ValueError):
            normalize_url(url)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "::1", "::ffff:127.0.0.1", "224.0.0.1"])
def test_blocks_private_media_targets(ip):
    assert not is_public_ip(ip)


def test_atomic_claim_and_duplicate_input():
    first, created = store.create("https://youtu.be/abc", "youtube", "1080")
    assert created
    second, created = store.create("https://youtu.be/abc", "youtube", "1080")
    assert not created and second["id"] == first["id"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        claimed = list(pool.map(lambda _: store.claim(), range(4)))
    assert sum(j is not None for j in claimed) == 1


def test_restart_recovers_active_and_preserves_choices():
    j, _ = store.create("https://youtu.be/abc", "youtube", "720", "yt-dlp")
    store.update(j["id"], state="downloading", title="Saved", downloaded=123)
    store.recover()
    current = store.get(j["id"])
    assert current["state"] == "queued" and current["quality"] == "720"
    assert current["downloaded"] == 123 and current["engine"] == "yt-dlp"


def test_web_boundaries(client):
    assert client.get("/").status_code == 200
    assert client.get("/", headers={"Host": "evil.test"}).status_code == 403
    assert client.get("/api/jobs", headers={"Origin": "https://evil.test"}).status_code == 403
    assert client.post("/api/jobs", json={"text": "https://youtu.be/abc"}, headers={"x-csrf-token": "wrong"}).status_code == 403
    assert client.post("/api/jobs", json={"text": "no link"}).status_code == 400
    assert add(client).status_code == 202
    assert not any("file_path" in j for j in client.get("/api/jobs").json())


def test_cookie_encryption_scope_and_delete(client):
    response = client.put("/api/sessions/douyin", json={"text": "sessionid=secret_test_value; ttwid=abc"})
    assert response.status_code == 200
    assert sessions.load("douyin").startswith("sessionid=")
    assert "secret_test_value" not in client.get("/api/bootstrap").text
    with store.connection() as db:
        assert b"secret_test_value" not in db.execute("SELECT secret FROM sessions").fetchone()[0]
    assert list(sessions.cookie_jar("douyin"))[0].domain == ".douyin.com"
    bad = ".youtube.com\tTRUE\t/\tTRUE\t0\tSID\tsecret"
    assert client.put("/api/sessions/douyin", json={"text": bad}).status_code == 400
    assert client.delete("/api/sessions/douyin").status_code == 200
    assert sessions.load("douyin") == ""


def test_retry_keeps_quality_and_completed_requires_file(client, tmp_path):
    j = add(client, quality="720").json()["added"][0]["job"]
    store.update(j["id"], state="failed", title="A title", error_code="NETWORK")
    assert client.post(f'/api/jobs/{j["id"]}/retry').status_code == 200
    assert store.get(j["id"])["quality"] == "720"
    assert client.get(f'/api/jobs/{j["id"]}/file').status_code == 409
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"private")
    store.update(j["id"], state="completed", file_path=str(outside))
    assert client.get(f'/api/jobs/{j["id"]}/file').status_code == 404


def test_cancel_and_invalid_transitions(client):
    j = add(client).json()["added"][0]["job"]
    assert client.post(f'/api/jobs/{j["id"]}/start', json={"quality": "720"}).status_code == 409
    assert client.post(f'/api/jobs/{j["id"]}/cancel').status_code == 200
    assert store.get(j["id"])["state"] == "canceled"
    assert client.post(f'/api/jobs/{j["id"]}/cancel').status_code == 409


def test_websocket_origin_and_live_snapshot(client):
    token = client.get("/api/bootstrap").json()["csrf"]
    add(client)
    with client.websocket_connect("/ws/jobs", headers={"origin": "http://testserver"}) as ws:
        ws.send_json({"token": token})
        data = ws.receive_json()
        assert len(data) == 1 and data[0]["state"] == "pending"
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/jobs", headers={"origin": "https://evil.test"}):
            pass


def test_network_guard_checks_dns_and_direct_ip(monkeypatch):
    from app.security import install_network_guard
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))])
    # Restore patched global socket methods after the guard is installed.
    monkeypatch.setattr(socket.socket, "connect", socket.socket.connect)
    monkeypatch.setattr(socket.socket, "connect_ex", socket.socket.connect_ex)
    monkeypatch.setattr(socket, "socketpair", socket.socketpair)
    install_network_guard()
    with pytest.raises(OSError, match="chặn"):
        socket.getaddrinfo("redirect.example", 80)
    with socket.socket() as sock:
        with pytest.raises(OSError, match="chặn"):
            sock.connect(("127.0.0.1", 80))
    a, b = socket.socketpair()
    a.close()
    b.close()


def test_douyin_automatically_uses_public_browser_result(monkeypatch):
    import asyncio
    from app import adapters, douyin_guest
    monkeypatch.setattr(douyin_guest, "cached", lambda: None)
    async def public_page(url, refresh=False):
        return {"detail": {"aweme_id": "7294994585925848359", "desc": "Public video", "video": {"play_addr": {"url_list": ["https://example.org/video.mp4"], "height": 720}}}, "guest": {"cookies": [], "user_agent": "guest-browser"}}
    monkeypatch.setattr(douyin_guest, "inspect_public_page", public_page)
    info = asyncio.run(adapters.douyin_info("https://www.douyin.com/video/7294994585925848359"))
    assert info["id"] == "7294994585925848359" and info["title"] == "Public video"
    assert info["http_headers"]["User-Agent"] == "guest-browser"


def test_guest_status_never_exposes_cookies(client):
    from app import douyin_guest
    douyin_guest.save([{"name": "guest_test", "value": "private_guest_value", "domain": ".douyin.com", "path": "/", "expires": -1}], "test-agent")
    assert "private_guest_value" not in client.get("/api/bootstrap").text
    assert "private_guest_value" not in client.get("/api/douyin/guest").text


def test_cancel_stops_real_child_process():
    import os
    import subprocess
    import sys
    import time
    from app.queue import Supervisor
    j, _ = store.create("https://youtu.be/cancel-test", "youtube", "720")
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **kwargs)
    supervisor = Supervisor()
    supervisor.children[j["id"]] = (child, time.monotonic())
    try:
        supervisor.cancel(j["id"])
        assert child.poll() is not None
        assert store.get(j["id"])["state"] == "canceled"
    finally:
        if child.poll() is None:
            child.kill()
