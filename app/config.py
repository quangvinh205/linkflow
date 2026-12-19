import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("LINKFLOW_DATA", str(ROOT / "data"))).resolve()
DOWNLOADS = Path(os.environ.get("LINKFLOW_DOWNLOADS", str(ROOT / "Downloads"))).resolve()
DB = DATA / "app.db"
PLATFORMS = {
    "douyin": ("Douyin", ("douyin.com", "iesdouyin.com")),
    "tiktok": ("TikTok", ("tiktok.com",)),
    "youtube": ("YouTube", ("youtube.com", "youtu.be")),
    "facebook": ("Facebook", ("facebook.com", "fb.watch", "fb.com")),
    "instagram": ("Instagram", ("instagram.com",)),
    "bilibili": ("Bilibili", ("bilibili.com", "b23.tv")),
}
ACTIVE = {"pending", "inspecting", "queued", "downloading", "processing", "retry_wait"}
TERMINAL = {"completed", "failed", "canceled", "waiting_auth"}


def _extend_tool_path():
    current = os.environ.get("PATH", "")
    entries = current.split(os.pathsep) if current else []
    lowered = {os.path.normcase(p) for p in entries}
    extra = []
    for base in (ROOT.parent / "tools", Path(r"D:\Antigravity_Data\tools")):
        for candidate in (base / "ffmpeg" / "bin", base / "nodejs"):
            if candidate.is_dir():
                text = str(candidate)
                if os.path.normcase(text) not in lowered:
                    extra.append(text)
                    lowered.add(os.path.normcase(text))
    if extra:
        os.environ["PATH"] = os.pathsep.join(extra + entries)


_extend_tool_path()


def prepare():
    DATA.mkdir(parents=True, exist_ok=True)
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
