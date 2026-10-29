import os
import subprocess

import pytest
from fastapi.testclient import TestClient

from app import config, sessions, store
from app.cleanup import cleanup_downloads
from app.main import create_app


def job_files(state, **updates):
    job, _ = store.create(f'https://youtu.be/{state}', 'youtube', '720')
    store.update(job['id'], state=state, **updates)
    directory = config.DOWNLOADS / job['id']
    directory.mkdir()
    return job, directory


def test_preview_and_cleanup_preserve_saved_video_active_jobs_and_private_data():
    job, completed = job_files('completed')
    saved = completed / 'keep.mp4'
    saved.write_bytes(b'finished video')
    store.update(job['id'], file_path=str(saved))
    (completed / 'source.webm').write_bytes(b'old source')
    failed_job, failed = job_files('failed')
    (failed / 'video.mp4.part').write_bytes(b'partial')
    canceled_job, canceled = job_files('canceled')
    (canceled / 'nested').mkdir()
    (canceled / 'nested' / 'fragment').write_bytes(b'fragment')
    protected = []
    for state in ['pending','ready','queued','inspecting','downloading','processing','retry_wait','waiting_auth']:
        _, directory = job_files(state)
        file = directory / 'work.part'
        file.write_bytes(b'active')
        protected.append(file)
    root_video = config.DOWNLOADS / '29-10-26.mp4'
    root_video.write_bytes(b'root video')
    unknown = config.DOWNLOADS / 'my-files'
    unknown.mkdir()
    (unknown / 'personal.txt').write_bytes(b'personal')
    sessions.save('douyin', 'sessionid=keep-me')
    before = store.jobs()
    preview = cleanup_downloads()
    assert preview == {'files':3, 'bytes':25, 'folders':3, 'errors':0}
    assert (completed / 'source.webm').exists()
    assert cleanup_downloads(delete=True) == preview
    assert saved.read_bytes() == b'finished video'
    assert root_video.read_bytes() == b'root video'
    assert all(path.exists() for path in protected)
    assert (unknown / 'personal.txt').read_bytes() == b'personal'
    assert sessions.load('douyin') == 'sessionid=keep-me'
    assert store.jobs() == before
    assert cleanup_downloads() == {'files':0, 'bytes':0, 'folders':0, 'errors':0}


def test_completed_job_with_moved_output_and_live_worker_skip():
    _, directory = job_files('completed')
    (directory / 'old.mkv').write_bytes(b'old')
    job, failed = job_files('failed')
    file = failed / 'still-writing.part'
    file.write_bytes(b'live')
    result = cleanup_downloads(delete=True, running_ids={job['id']})
    assert result['files'] == 1 and result['folders'] == 1
    assert file.exists()


def test_cleanup_never_follows_external_directory_links(tmp_path):
    _, directory = job_files('failed')
    outside = tmp_path / 'outside-downloads'
    outside.mkdir()
    kept = outside / 'important.mp4'
    kept.write_bytes(b'keep outside')
    link = directory / 'external'
    if os.name == 'nt':
        result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], capture_output=True)
        assert result.returncode == 0
    else:
        link.symlink_to(outside, target_is_directory=True)
    try:
        assert cleanup_downloads(delete=True)['files'] == 0
        assert kept.read_bytes() == b'keep outside'
    finally:
        if os.name == 'nt':
            link.rmdir()
        else:
            link.unlink()


def test_cleanup_endpoint_requires_csrf_and_reports_deleted_bytes():
    _, directory = job_files('failed')
    (directory / 'video.part').write_bytes(b'12345')
    with TestClient(create_app(start_worker=False)) as client:
        assert client.get('/api/cleanup').json()['bytes'] == 5
        assert client.post('/api/cleanup').status_code == 403
        token = client.get('/api/bootstrap').json()['csrf']
        response = client.post('/api/cleanup', headers={'x-csrf-token':token})
        assert response.status_code == 200
        assert response.json() == {'files':1,'bytes':5,'folders':1,'errors':0}
        assert client.post('/api/cleanup', headers={'x-csrf-token':token}).json()['files'] == 0


def test_delete_downloaded_videos_clears_file_links_but_keeps_history():
    old, directory = job_files('completed', title='Old video')
    old_file = directory / 'old-title.mp4'
    old_file.write_bytes(b'old video')
    (directory / 'extra.webm').write_bytes(b'extra')
    store.update(old['id'], file_path=str(old_file), file_size=9)
    new, _ = store.create('https://youtu.be/new-video', 'youtube', '720')
    new_file = config.DOWNLOADS / '29-10-26.mp4'
    new_file.write_bytes(b'new video')
    store.update(new['id'], state='completed', file_path=str(new_file), title='New video', file_size=9)
    unknown = config.DOWNLOADS / 'personal.mp4'
    unknown.write_bytes(b'keep personal file')
    with TestClient(create_app(start_worker=False)) as client:
        assert client.post('/api/cleanup/downloaded').status_code == 403
        token = client.get('/api/bootstrap').json()['csrf']
        preview = client.get('/api/cleanup/downloaded').json()
        assert preview['videos'] == 2 and preview['files'] == 3 and preview['bytes'] == 23
        assert old_file.exists() and new_file.exists()
        result = client.post('/api/cleanup/downloaded', headers={'x-csrf-token':token}).json()
        assert result == preview
        assert not old_file.exists() and not new_file.exists() and not directory.exists()
        assert unknown.exists()
        for job in [old, new]:
            saved = store.get(job['id'])
            assert saved['state'] == 'completed' and saved['title']
            assert saved['file_path'] == '' and saved['file_size'] == 0
            assert client.get(f"/api/jobs/{job['id']}/file").status_code == 409
        assert all(not j['has_file'] for j in client.get('/api/jobs').json())
        assert client.post('/api/cleanup/downloaded', headers={'x-csrf-token':token}).json()['videos'] == 0


def test_downloaded_cleanup_keeps_active_shared_and_outside_files(tmp_path):
    active, directory = job_files('downloading')
    shared = directory / 'video.mp4'
    shared.write_bytes(b'active video')
    store.update(active['id'], file_path=str(shared))
    completed, _ = store.create('https://youtu.be/shared', 'youtube', '720')
    store.update(completed['id'], state='completed', file_path=str(shared))
    outside = tmp_path / 'outside.mp4'
    outside.write_bytes(b'outside video')
    other, _ = store.create('https://youtu.be/outside', 'youtube', '720')
    store.update(other['id'], state='completed', file_path=str(outside))
    assert cleanup_downloads(delete=True, include_videos=True)['videos'] == 0
    assert shared.exists() and outside.exists()
    assert store.get(completed['id'])['file_path']


def test_locked_download_keeps_its_history_link(monkeypatch):
    from pathlib import Path
    job, directory = job_files('completed')
    video = directory / 'locked.mp4'
    video.write_bytes(b'locked')
    store.update(job['id'], file_path=str(video))
    original = Path.unlink
    def locked(path, *args, **kwargs):
        if path == video:
            raise PermissionError('in use')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'unlink', locked)
    result = cleanup_downloads(delete=True, include_videos=True)
    assert result['errors'] == 1 and result['videos'] == 0
    assert store.get(job['id'])['file_path'] == str(video)
    assert video.exists()
