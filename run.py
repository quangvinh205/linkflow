import argparse
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="LinkFlow — local Python web downloader")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Port must be between 1024 and 65535")
    os.chdir(Path(__file__).resolve().parent)
    from app import config
    from app.main import create_app, instance_lock
    config.prepare()
    try:
        lock = instance_lock()
    except RuntimeError as exc:
        print(f"\n  {exc}\n  Mở trang LinkFlow đang chạy trong trình duyệt.\n"
              "  Nếu cần khởi động lại, nhấn Ctrl+C ở cửa sổ server cũ trước.\n", flush=True)
        return
    else:
        lock.close()
    print(f"\n  LinkFlow: http://127.0.0.1:{args.port}\n  Dong het tab LinkFlow de dung app (khoang 8 giay).\n  Stop: Ctrl+C\n", flush=True)
    import uvicorn
    app = create_app(on_browser_exit=lambda: setattr(server, "should_exit", True))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port,
                                         access_log=False, timeout_graceful_shutdown=2))
    server.run()


if __name__ == "__main__":
    main()
