import shutil
import subprocess

import pytest

from app.media import ensure_mp4, probe


@pytest.mark.parametrize("extension,video_codec,audio_codec", [
    ("mkv", "libx264", "aac"),
    ("webm", "libvpx-vp9", "libopus"),
    ("mp4", "libx264", "aac"),
])
def test_mp4_finalization_preserves_video_and_audio(tmp_path, extension, video_codec, audio_codec):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg required")
    source = tmp_path / ("video." + extension)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "1", "-c:v", video_codec,
                    "-pix_fmt", "yuv420p", "-c:a", audio_codec, str(source)], check=True, capture_output=True)
    original = source.read_bytes()
    output = ensure_mp4(source)
    data = probe(output)
    assert output.suffix == ".mp4"
    assert "mp4" in data["format"]["format_name"]
    assert any(s["codec_type"] == "video" and s["codec_name"] == "h264" for s in data["streams"])
    assert any(s["codec_type"] == "audio" and s["codec_name"] == "aac" for s in data["streams"])
    assert abs(float(data["format"]["duration"]) - 1) < .2
    assert source.read_bytes() == original
