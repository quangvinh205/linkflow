import asyncio
import json
import time

import pytest

from app import adapters, douyin_guest, sessions, store


def detail(ident="123"):
    return {"aweme_id": ident, "desc": "Video", "video": {"play_addr": {"url_list": ["https://media.example.org/a.mp4"], "height": 720}}}


def guest():
    return {"cookies": [{"name": "ttwid", "value": "test-value", "domain": ".douyin.com", "path": "/", "expires": -1}], "user_agent": "matching-browser"}


def test_guest_encrypted_expiry_and_manual_session_separation():
    sessions.save("douyin", "sessionid=manual-value")
    g = guest()
    douyin_guest.save(g["cookies"], g["user_agent"])
    assert douyin_guest.cached() == g
    assert sessions.load("douyin") == "sessionid=manual-value"
    with store.connection() as db:
        assert b"test-value" not in db.execute("SELECT secret FROM guest_sessions").fetchone()[0]
        db.execute("UPDATE guest_sessions SET expires=?", (time.time() - 1,))
    assert douyin_guest.cached() is None
    assert sessions.load("douyin") == "sessionid=manual-value"


def test_reject_recommended_video_in_nested_payload():
    payload = {"data": [detail("999"), {"aweme_detail": detail("123")} ]}
    assert douyin_guest.find_detail(payload, "123")["aweme_id"] == "123"
    assert douyin_guest.find_detail(payload, "444") is None
    with pytest.raises(adapters.EngineError):
        adapters.detail_to_info(detail("999"), "123")


def test_embedded_router_data_is_parsed_as_json_not_executed():
    html = '<script>window._ROUTER_DATA = ' + json.dumps({"loaderData": {"post": detail()}}) + ';</script>'
    assert douyin_guest.embedded_detail(html, "123")["aweme_id"] == "123"
    assert douyin_guest.embedded_detail('<script>window._ROUTER_DATA = alert(1)</script>', "123") is None


def test_cookie_header_excludes_expired_and_other_domain():
    g = guest()
    g["cookies"] += [{"name": "expired", "value": "x", "domain": ".douyin.com", "expires": 1},
                     {"name": "other", "value": "x", "domain": ".iesdouyin.com", "expires": -1},
                     {"name": "live-only", "value": "x", "domain": "live.douyin.com", "expires": -1}]
    assert douyin_guest.cookie_header(g) == "ttwid=test-value"


def test_cached_guest_works_without_launching_browser(monkeypatch):
    g = guest()
    monkeypatch.setattr(douyin_guest, "cached", lambda: g)
    async def fetch(ident, cookie, ua):
        assert cookie == "ttwid=test-value" and ua == "matching-browser"
        return detail(ident)
    async def no_browser(*args, **kwargs):
        pytest.fail("A usable cached guest must not launch another browser")
    monkeypatch.setattr(adapters, "fetch_douyin_detail", fetch)
    monkeypatch.setattr(douyin_guest, "inspect_public_page", no_browser)
    assert asyncio.run(adapters.douyin_info("https://www.douyin.com/video/123"))["id"] == "123"


def test_stale_guest_refreshes_once_and_keeps_new_user_agent(monkeypatch):
    old = guest()
    old["user_agent"] = "old-agent"
    monkeypatch.setattr(douyin_guest, "cached", lambda: old)
    calls = []
    async def fetch(ident, cookie, ua):
        calls.append(ua)
        if ua == "old-agent":
            raise adapters.EngineError("UPSTREAM_REJECTED", "old session")
        return detail(ident)
    async def browser(url, refresh=False):
        assert refresh
        return {"detail": None, "guest": guest()}
    monkeypatch.setattr(adapters, "fetch_douyin_detail", fetch)
    monkeypatch.setattr(douyin_guest, "inspect_public_page", browser)
    result = asyncio.run(adapters.douyin_info("https://www.douyin.com/video/123"))
    assert result["id"] == "123" and calls == ["old-agent", "matching-browser"]


def test_failed_refresh_does_not_loop_or_falsely_demand_cookie(monkeypatch):
    monkeypatch.setattr(douyin_guest, "cached", lambda: None)
    calls = []
    async def fetch(*args):
        raise adapters.EngineError("UPSTREAM_REJECTED", "rejected")
    async def browser(url, refresh=False):
        calls.append(url)
        return {"detail": None, "guest": guest()}
    monkeypatch.setattr(adapters, "fetch_douyin_detail", fetch)
    monkeypatch.setattr(douyin_guest, "inspect_public_page", browser)
    with pytest.raises(douyin_guest.DouyinError) as error:
        asyncio.run(adapters.douyin_info("https://www.douyin.com/video/123"))
    assert error.value.code == "UPSTREAM_REJECTED" and len(calls) == 1


def test_source_challenge_is_distinct_from_network_and_login(monkeypatch):
    monkeypatch.setattr(douyin_guest, "cached", lambda: None)
    async def browser(*args, **kwargs):
        raise douyin_guest.DouyinError("SOURCE_CHALLENGE", "source verification")
    monkeypatch.setattr(douyin_guest, "inspect_public_page", browser)
    with pytest.raises(douyin_guest.DouyinError) as error:
        asyncio.run(adapters.douyin_info("https://www.douyin.com/video/123"))
    assert adapters.classify_error(error.value)[0] == "SOURCE_CHALLENGE"


def test_short_link_resolves_before_fetching_cached_guest(monkeypatch):
    monkeypatch.setattr(adapters, "resolve_douyin", lambda url: "https://www.douyin.com/video/123?previous_page=web_code_link")
    monkeypatch.setattr(douyin_guest, "cached", guest)
    async def fetch(ident, cookie, ua):
        assert ident == "123"
        return detail(ident)
    monkeypatch.setattr(adapters, "fetch_douyin_detail", fetch)
    assert asyncio.run(adapters.douyin_info("https://v.douyin.com/short-code/"))["id"] == "123"


def test_cached_guest_network_timeout_can_refresh(monkeypatch):
    monkeypatch.setattr(douyin_guest, "cached", guest)
    calls = []
    async def fetch(*args):
        raise TimeoutError()
    async def browser(url, refresh=False):
        calls.append(refresh)
        return {"detail": detail("123"), "guest": guest()}
    monkeypatch.setattr(adapters, "fetch_douyin_detail", fetch)
    monkeypatch.setattr(douyin_guest, "inspect_public_page", browser)
    assert asyncio.run(adapters.douyin_info("https://www.douyin.com/video/123"))["id"] == "123"
    assert calls == [True]


def test_resolver_has_overall_deadline(monkeypatch):
    async def too_slow(url):
        await asyncio.sleep(1)
    original = asyncio.wait_for
    async def short_budget(awaitable, timeout):
        assert timeout == 75
        return await original(awaitable, timeout=.01)
    monkeypatch.setattr(adapters, "_douyin_info", too_slow)
    monkeypatch.setattr(asyncio, "wait_for", short_budget)
    with pytest.raises(adapters.EngineError) as error:
        asyncio.run(adapters.douyin_info("https://www.douyin.com/video/123"))
    assert error.value.code == "NETWORK"
