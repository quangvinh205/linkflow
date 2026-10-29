from fastapi.testclient import TestClient

from app.browser_lifetime import BrowserLifetime
from app.main import create_app


def lifetime():
    now = [0.0]
    return BrowserLifetime(clock=lambda: now[0]), now


def test_last_tab_closes_after_grace_and_reload_cancels_shutdown():
    tabs, now = lifetime()
    tabs.connect('first')
    tabs.disconnect('first')
    now[0] = 7
    assert not tabs.should_stop()
    tabs.connect('reload')
    now[0] = 100
    assert not tabs.should_stop()
    tabs.disconnect('reload')
    now[0] = 108
    assert tabs.should_stop()


def test_other_tab_and_background_socket_keep_server_alive():
    tabs, now = lifetime()
    tabs.connect('one')
    tabs.connect('two')
    tabs.disconnect('one')
    now[0] = 10000
    assert not tabs.should_stop()
    tabs.disconnect('two')
    now[0] += 8
    assert tabs.should_stop()


def test_missing_unload_and_http_only_client_expire():
    tabs, now = lifetime()
    tabs.heartbeat('http-only')
    now[0] = 29
    assert not tabs.should_stop()
    tabs.heartbeat('http-only')
    now[0] = 60
    assert not tabs.should_stop()
    now[0] = 68
    assert tabs.should_stop()


def test_no_browser_startup_timeout_and_idempotent_close():
    tabs, now = lifetime()
    now[0] = 119
    assert not tabs.should_stop()
    now[0] = 120
    assert tabs.should_stop()
    tabs.connect('one')
    tabs.disconnect('one')
    now[0] = 125
    tabs.disconnect('one')
    now[0] = 128
    assert tabs.should_stop()


def test_browser_routes_require_csrf_and_track_real_websocket():
    app = create_app(start_worker=False)
    with TestClient(app) as client:
        token = client.get('/api/bootstrap').json()['csrf']
        assert client.post('/api/browser/close', json={'client_id':'tab'}).status_code == 403
        client.headers['x-csrf-token'] = token
        assert client.post('/api/browser/heartbeat', json={'client_id':'tab'}).status_code == 200
        assert 'tab' in app.state.browser_lifetime.clients
        with client.websocket_connect('/ws/jobs', headers={'origin':'http://testserver'}) as ws:
            ws.send_json({'token':token, 'client_id':'tab'})
            ws.receive_json()
            assert app.state.browser_lifetime.clients['tab'] is None
        assert client.post('/api/browser/close', json={'client_id':'tab'}).status_code == 200
        assert 'tab' not in app.state.browser_lifetime.clients
        assert client.post('/api/browser/heartbeat', json={'client_id':'x'*65}).status_code == 422


def test_lifespan_requests_server_shutdown_when_last_tab_leaves():
    import threading
    stopped = threading.Event()
    app = create_app(start_worker=False, on_browser_exit=stopped.set)
    tabs = app.state.browser_lifetime
    tabs.grace = 0
    with TestClient(app) as client:
        client.headers['x-csrf-token'] = client.get('/api/bootstrap').json()['csrf']
        client.post('/api/browser/heartbeat', json={'client_id':'one'})
        client.post('/api/browser/close', json={'client_id':'one'})
        assert stopped.wait(3)


def test_shutdown_stops_worker_process_and_keeps_job_for_restart():
    import os
    import subprocess
    import sys
    import time
    from app import store
    from app.queue import Supervisor
    supervisor = Supervisor()
    supervisor.start()
    job, _ = store.create('https://youtu.be/shutdown-test', 'youtube', '720')
    store.update(job['id'], state='downloading')
    kwargs = {'creationflags':subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session':True}
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], **kwargs)
    try:
        with supervisor.lock:
            supervisor.children[job['id']] = (child, time.monotonic())
        supervisor.close()
        assert child.poll() is not None
        assert store.get(job['id'])['state'] == 'downloading'
        store.recover()
        assert store.get(job['id'])['state'] == 'queued'
    finally:
        if child.poll() is None:
            child.kill()
