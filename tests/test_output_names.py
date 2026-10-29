from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.media import name_by_download_date


def test_date_uses_local_day_and_does_not_overwrite(tmp_path):
    # 18:00 UTC on Oct 28 is Oct 29 in the user's UTC+7 timezone.
    moment = datetime(2026, 10, 28, 18, tzinfo=timezone.utc)
    existing = tmp_path / '29-10-26.mp4'
    existing.write_bytes(b'existing video')
    source = tmp_path / 'original-title.mp4'
    source.write_bytes(b'new video')
    result = name_by_download_date(source, tmp_path, completed_at=moment)
    assert result.name == '29-10-26_02.mp4'
    assert result.read_bytes() == b'new video'
    assert existing.read_bytes() == b'existing video'
    assert not source.exists()


def test_parallel_downloads_get_distinct_names_and_keep_contents(tmp_path):
    moment = datetime(2026, 10, 29, 9, tzinfo=timezone.utc)
    sources = []
    for index in range(6):
        source = tmp_path / f'source-{index}.mp4'
        source.write_bytes(str(index).encode())
        sources.append(source)
    with ThreadPoolExecutor(max_workers=6) as pool:
        outputs = list(pool.map(lambda source: name_by_download_date(source, tmp_path, completed_at=moment), sources))
    assert len(set(outputs)) == 6
    assert {p.name for p in outputs} == {'29-10-26.mp4', *{f'29-10-26_{i:02d}.mp4' for i in range(2, 7)}}
    assert [p.read_bytes() for p in outputs] == [str(i).encode() for i in range(6)]
