"""Finalize downloads as genuine, browser-friendly MP4 files."""
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path


class MediaError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)


def name_by_download_date(source, directory, *, completed_at=None):
    """Publish a date-named MP4 without overwriting another download."""
    source, directory = Path(source), Path(directory)
    local_time = completed_at or datetime.now(timezone(timedelta(hours=7)))
    stamp = local_time.astimezone(timezone(timedelta(hours=7))).strftime('%d-%m-%y')
    index = 1
    while True:
        suffix = '' if index == 1 else f'_{index:02d}'
        destination = directory / f'{stamp}{suffix}.mp4'
        # Lexical comparison avoids opening another worker's reserved file on Windows.
        if source.absolute() == destination.absolute():
            return source
        try:
            # Exclusive creation reserves the name across concurrent workers.
            with destination.open('xb'):
                pass
        except FileExistsError:
            index += 1
            continue
        try:
            os.replace(source, destination)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
        return destination


def probe(path):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise MediaError("FFMPEG", "Cần FFprobe để kiểm tra file MP4.")
    result = subprocess.run([ffprobe, "-v", "error", "-protocol_whitelist", "file,pipe",
                             "-show_streams", "-show_format", "-of", "json", str(path)],
                            capture_output=True, timeout=30,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        data = json.loads(result.stdout)
    except (ValueError, UnicodeDecodeError):
        data = {}
    if result.returncode or not any(s.get("codec_type") == "video" for s in data.get("streams", [])):
        raise MediaError("FILE_INVALID", "File nguồn chưa có luồng video hợp lệ để chuyển MP4.")
    return data


@lru_cache(maxsize=1)
def _hardware_h264_encoder(ffmpeg):
    """Return a working hardware H.264 encoder argument list, or None."""
    candidates = [
        ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22", "-pix_fmt", "yuv420p"]),
        ("h264_qsv", ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "22", "-pix_fmt", "nv12"]),
        ("h264_amf", ["-c:v", "h264_amf", "-quality", "balanced", "-pix_fmt", "yuv420p"]),
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        listed = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=10, creationflags=flags).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for name, args in candidates:
        if name not in listed:
            continue
        probe_cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
                     "-f", "lavfi", "-i", "color=c=black:s=160x90:r=10:d=0.2",
                     *args, "-f", "null", "-"]
        try:
            if subprocess.run(probe_cmd, capture_output=True, timeout=10, creationflags=flags).returncode == 0:
                return tuple(args)
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def _run_transcode(ffmpeg, source, temporary, video_args, audio_args):
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
               "-protocol_whitelist", "file,pipe", "-i", str(source),
               "-map", "0:v:0", "-map", "0:a:0?",
               *video_args, *audio_args,
               "-movflags", "+faststart", "-f", "mp4", str(temporary)]
    return subprocess.run(command, capture_output=True, timeout=1800,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def ensure_mp4(source):
    source = Path(source)
    data = probe(source)
    video = next(s for s in data["streams"] if s.get("codec_type") == "video")
    audio = next((s for s in data["streams"] if s.get("codec_type") == "audio"), None)
    copy_video = video.get("codec_name") == "h264" and video.get("pix_fmt") in {"yuv420p", "yuvj420p"}
    copy_audio = audio is None or audio.get("codec_name") == "aac"
    mp4_container = "mp4" in data.get("format", {}).get("format_name", "").split(",")
    if source.suffix.lower() == ".mp4" and mp4_container and copy_video and copy_audio:
        return source
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MediaError("FFMPEG", "Cần FFmpeg để lưu video dưới dạng MP4.")
    destination = source.with_suffix(".mp4")
    temporary = destination.with_suffix(".mp4.part")
    audio_args = ["-c:a", "copy"] if copy_audio else ["-c:a", "aac", "-b:a", "192k"]
    cpu_video_args = ["-c:v", "copy"] if copy_video else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    result = None
    if not copy_video:
        hw_args = _hardware_h264_encoder(ffmpeg)
        if hw_args:
            result = _run_transcode(ffmpeg, source, temporary, hw_args, audio_args)
    if result is None or result.returncode != 0:
        temporary.unlink(missing_ok=True)
        result = _run_transcode(ffmpeg, source, temporary, cpu_video_args, audio_args)
    if result.returncode:
        temporary.unlink(missing_ok=True)
        raise MediaError("FFMPEG", "Không chuyển được video sang MP4. File nguồn vẫn được giữ để thử lại.")
    try:
        output = probe(temporary)
        if "mp4" not in output.get("format", {}).get("format_name", "").split(","):
            raise MediaError("FILE_INVALID", "File chuyển đổi chưa phải định dạng MP4 hợp lệ.")
        if audio and not any(s.get("codec_type") == "audio" for s in output["streams"]):
            raise MediaError("FILE_INVALID", "File chuyển đổi bị thiếu âm thanh. File nguồn vẫn được giữ.")
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    os.replace(temporary, destination)
    return destination
