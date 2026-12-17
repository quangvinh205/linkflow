# LinkFlow

Ứng dụng web tải video cá nhân chạy cục bộ trên máy tính bằng Python, giao diện tiếng Việt, xuất chuẩn **MP4 (H.264 / AAC)** và quản lý hàng đợi trực quan tại `http://127.0.0.1:8000`.

![Giao diện LinkFlow](docs/preview.png)

## Tính năng chính

- **Hỗ trợ nhiều nền tảng:** YouTube, Douyin, TikTok, Facebook, Instagram, Bilibili (nhận tối đa 50 link/lượt, hỗ trợ dán trực tiếp đoạn văn bản chia sẻ chứa link).
- **Tối ưu tốc độ tải & xuất MP4:**
  - Tải song song nhiều phân mảnh (HLS/DASH) với `yt-dlp`.
  - Ưu tiên chọn sẵn luồng **H.264 + AAC** để đóng gói MP4 tức thì (*stream-copy*, không cần nén lại).
  - Khi nguồn chỉ có codec khác (VP9/AV1/HEVC), tự động phát hiện tăng tốc phần cứng GPU (**NVENC / Intel QSV / AMD AMF**) và tự fallback an toàn về CPU (`libx264`).
- **Hỗ trợ Douyin tự động (phiên khách):**
  - Tự khởi tạo phiên khách tách biệt bằng trình duyệt headless (Edge/Chrome hoặc Chromium của Playwright) để tải video công khai mà không bắt buộc nhập cookie ngay từ đầu.
  - Có thể thêm cookie cá nhân trong **Cài đặt → Phiên truy cập nền tảng** (được mã hóa cục bộ).
- **Quản lý hàng đợi & dọn rác:**
  - Phân tích trước thông tin/chất lượng hoặc tải ngay; hỗ trợ hủy, thử lại, tự khôi phục tác vụ dang dở khi mở lại app.
  - Đặt tên file hoàn tất theo ngày (UTC+7), dạng `dd-MM-yy.mp4` (`_02`, `_03`… nếu trùng ngày).
  - Tích hợp công cụ **Xóa video đã tải và dọn rác** trong Cài đặt mà vẫn giữ lịch sử.
- **Tự động dừng gọn gàng:** Đóng hết tab LinkFlow sẽ tự dừng server và các tiến trình tải sau ~8 giây (hoặc sau 2 phút nếu mở app nhưng chưa vào trình duyệt).

## Yêu cầu hệ thống

- **Windows** với **Python 3.11+** (đã kiểm thử đến Python 3.15).
- **FFmpeg & FFprobe** trong `PATH` (dùng để ghép luồng và xuất MP4).
- **Node.js** trong `PATH` (khuyến nghị để `yt-dlp` xử lý các nguồn YouTube cần JavaScript).
- **Microsoft Edge / Google Chrome** (hoặc chạy `.venv\Scripts\python.exe -m playwright install chromium`) để dùng phiên khách Douyin.

## Cài đặt & sử dụng

1. Chạy **`setup.bat`** để tự tạo môi trường ảo `.venv` và cài đặt toàn bộ thư viện (`requirements.txt` và `requirements/douyin.txt`).
2. Chạy **`start.bat`**, sau đó mở trình duyệt tại **http://127.0.0.1:8000**.

Hoặc chạy thủ công bằng PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 run.py
```

Nếu cổng `8000` đang bận, đổi cổng bằng:

```powershell
.\.venv\Scripts\python.exe -X utf8 run.py --port 8001
```

> Có thể đặt biến môi trường `LINKFLOW_DOWNLOADS` hoặc `LINKFLOW_DATA` trước khi chạy để đổi thư mục lưu video/database (không đổi khi còn tác vụ đang chạy).

## Cấu trúc dự án

```text
linkflow/
├── app/                 # Mã nguồn backend FastAPI, worker, adapter và giao diện web (app/static/)
├── docs/                # Ảnh minh họa giao diện cho README
├── requirements/        # Phụ thuộc bổ sung cho Douyin (F2)
├── requirements.txt     # Thư viện Python chính
├── run.py               # Điểm khởi chạy server uvicorn
├── setup.bat            # Tạo .venv và cài thư viện
└── start.bat            # Khởi chạy LinkFlow trên Windows
```

Dữ liệu sinh ra khi sử dụng (được bỏ qua bởi `.gitignore`):
- `Downloads/<job_id>/`: video tải về và file tạm.
- `data/app.db` & `data/.session.key`: cơ sở dữ liệu hàng đợi, cài đặt và khóa mã hóa cookie (giữ riêng tư, không đưa lên Git).

## Lưu ý bảo mật & giới hạn

- Phiên bản cá nhân chỉ bind trên `127.0.0.1` (localhost), không dùng `0.0.0.0` để mở công khai ra mạng ngoài.
- Chỉ hỗ trợ video đơn; chưa hỗ trợ playlist/kênh, livestream, bài chỉ có ảnh hoặc vượt CAPTCHA.

## Thành phần bên thứ ba

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense)
- [F2](https://github.com/Johnserf-Seed/f2) (Apache-2.0, cố định theo commit đã kiểm chứng trong `requirements/douyin.txt`)
- FFmpeg / FFprobe (tuân theo giấy phép đi kèm bản build)
