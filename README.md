# LinkFlow — app web tải video bằng Python

Ứng dụng cá nhân chạy trên máy của bạn, mở bằng Chrome/Edge tại **http://127.0.0.1:8000**.

## Chạy app

Trên máy hiện tại đã cài môi trường riêng `.venv` và các engine. Mở **start.bat**, sau đó truy cập địa chỉ trên. Đóng hết tab LinkFlow: app tự bắt đầu dừng sau khoảng 8 giây và kết thúc các tiến trình tải, không chạy ngầm. Tải lại trang trong khoảng chờ này hoặc giữ một tab LinkFlow khác mở sẽ giữ app hoạt động. Chuyển sang tab khác hay thu nhỏ trình duyệt không dừng app. Nếu mở app mà không vào web trong 2 phút, app cũng tự dừng. Dùng Ctrl+C để dừng ngay; các tác vụ dang dở sẽ được khôi phục khi chạy lại.

Chạy bằng terminal:

```powershell
cd D:\Down_vd
.\.venv\Scripts\python.exe -X utf8 run.py
```

Nếu cổng 8000 đang dùng: `run.py --port 8001` rồi mở địa chỉ tương ứng. Chỉ chạy một server dùng cùng database.

Máy khác cài Python 3.11 trở lên (đã kiểm thử trên Python 3.14.8), FFmpeg và FFprobe trong PATH. Node.js trong PATH giúp yt-dlp xử lý các nguồn YouTube cần JavaScript. Chạy `setup.bat`, rồi `start.bat`. Script setup cần Python có pip; F2 được lấy từ commit đã nghiên cứu, nên cần truy cập GitHub.

## Cách sử dụng

1. Dán một hoặc nhiều link, tối đa 50 link mỗi lượt. Có thể dán cả nội dung chia sẻ chứa link.
2. Chọn chất lượng tối đa và engine; mặc định 1080p, engine tự động.
3. **Phân tích trước** để xem tiêu đề và thông tin rồi chọn tải; hoặc **Tải video** để tự chạy cả luồng.
4. Theo dõi ở **Hàng đợi**. Có thể hủy hoặc thử lại tác vụ lỗi. Đóng tab cuối cùng sẽ dừng cả app và tác vụ tải; mở lại bằng start.bat để khôi phục tác vụ dang dở.
5. Khi hoàn tất, bấm **Lưu về máy** để nhận file qua trình duyệt. **Xem** mở trình phát; nếu định dạng không được trình duyệt hỗ trợ, dùng trình phát trên máy.

Chất lượng là giới hạn tối đa, không nâng độ phân giải nguồn. File hoàn tất luôn lưu dạng **MP4** với hình H.264 và tiếng AAC (nếu nguồn có âm thanh). App giữ nguyên luồng đã tương thích; nếu cần sẽ chuyển mã bằng FFmpeg, có thể mất thêm thời gian. Bản đầu chỉ nhận video đơn, chưa có playlist/kênh, livestream, bài ảnh, đăng lại hoặc tạo phụ đề.

## Douyin: tự động dùng phiên khách

- Chọn **Tự động** hoặc **F2**, dán link Douyin công khai rồi tải. App thử phiên khách; không yêu cầu bạn nhập cookie ngay từ đầu.
- Backend mở trình duyệt headless riêng (ưu tiên Edge/Chrome đã cài), nhận cookie khách và User-Agent, rồi dùng cùng phiên cho F2. Không mở hồ sơ trình duyệt cá nhân và không tự đăng nhập.
- Nếu trang trả sẵn thông tin đúng video, app đọc trực tiếp. Nếu chưa có, app dùng phiên khách để yêu cầu metadata từ nguồn.
- Phiên được mã hóa trong bảng `guest_sessions`, tách hoàn toàn cookie tài khoản bạn tự nhập. Phiên có thời hạn tối đa 20 phút; phiên bị từ chối được vô hiệu hóa, mỗi tác vụ chỉ thử tạo lại một lần.
- Trong **Cài đặt**, app hiển thị phiên chưa tạo, đang kiểm tra, đã dùng được hoặc cần làm mới. Không trả giá trị cookie về trình duyệt.
- Máy cần Edge/Chrome hoặc Chromium của Playwright. Nếu chưa có browser, chạy `.\.venv\Scripts\python.exe -m playwright install chromium`.
- Chỉ khi cần sử dụng phiên của bạn, thêm Cookie header hoặc cookies.txt Netscape ở **Cài đặt → Phiên truy cập nền tảng**. Cookie có thể hết hạn; app không bảo đảm mọi nội dung đều truy cập được.
- Nếu nguồn yêu cầu xác minh, app dừng và báo riêng; không giải CAPTCHA hoặc tự thao tác đăng nhập. Video riêng tư, bị xóa hoặc giới hạn truy cập vẫn có thể không tải được.
- Đã kiểm chứng ngày 29/10/2026: metadata của 3 video công khai; tải đầy đủ video `7294994585925848359` (26,748 giây) qua worker thật với database mới, không có cookie tài khoản, nhận MP4 2.442.323 byte. API cấp file trả `video/mp4`, hỗ trợ Range HTTP 206.

## Các file và dữ liệu

- `Downloads/<job_id>/`: video và file tạm; job_id giúp tách file, tránh ghi đè giữa tác vụ.
- `data/app.db`: hàng đợi, metadata, tùy chọn, lịch sử và cookie mã hóa.
- `data/.session.key`: khóa giải mã cookie tài khoản và phiên khách. Giữ riêng tư cùng thư mục data; không đưa lên GitHub.
- `app/`: mã Python; `app/static/`: giao diện HTML/CSS/JavaScript gốc.
- `requirements.txt`: thư viện chính; `requirements/`: thư viện Douyin và công cụ kiểm thử.

Thư mục video phía Python mặc định là `D:\Down_vd\Downloads`. Trình duyệt có cài đặt nơi lưu riêng khi bấm **Lưu về máy**. Có thể đặt biến môi trường `LINKFLOW_DOWNLOADS` hoặc `LINKFLOW_DATA` trước khi khởi chạy để đổi kho file/database. Không đổi đường dẫn kho khi còn tác vụ dang dở.

Video tải mới được đặt tên theo ngày hoàn tất ở múi giờ UTC+7, dạng `dd-MM-yy.mp4` (ví dụ `29-10-26.mp4`). Nếu cùng ngày đã có file, app thêm số thứ tự `_02`, `_03`… để không ghi đè, kể cả khi tải đồng thời. Tên khi bấm **Lưu về máy** giống tên file này. Dấu `/` được thay bằng `-` vì Windows không cho dùng `/` trong tên file. File và lịch sử đã có trước thay đổi này giữ nguyên.

Trong **Cài đặt → Xóa video đã tải và dọn rác**, app hiển thị số video, số file và dung lượng có thể giải phóng. Nhấn nút sẽ xóa toàn bộ video hoàn tất trong kho LinkFlow cùng file dư của tác vụ đã hoàn tất, lỗi hoặc hủy. Lịch sử vẫn giữ và ghi “Đã xóa file”; các nút xem/lưu file đã xóa sẽ được ẩn. App bỏ qua tác vụ đang chạy/chờ xử lý, file cá nhân không được app quản lý, liên kết thư mục và junction. Database, lịch sử, cài đặt, khóa mã hóa và cookie không bị xóa. Bản sao đã nhận qua trình duyệt ở thư mục khác không bị xóa. File đang bị khóa được bỏ qua và báo trong kết quả; có thể dọn lại sau.

Bản này bind localhost, một người dùng. Điện thoại/VPS và chia sẻ LAN cần thêm xác thực, quyền người dùng, HTTPS, quota và triển khai phù hợp trước khi mở mạng. Không đổi host thành 0.0.0.0 để sử dụng công khai bản hiện tại.

## Kiểm thử và kết quả thực tế

```powershell
python -m pip --python .venv install -r requirements/dev.txt
.\.venv\Scripts\python.exe -m pytest -q --basetemp .test-tmp\manual
```

Tạo thư mục `.test-tmp` trước nếu chưa có. Chọn đường dẫn basetemp riêng cho test: pytest sẽ dọn thư mục này khi chạy. Kiểm thử sinh video mẫu bằng FFmpeg, dùng engine tải thật với máy chủ HTTP thử nghiệm, kiểm tra file và API cấp file; dữ liệu test tách khỏi dữ liệu người dùng.

Kiểm chứng ngày 28/10/2026 (20 ca kiểm thử tự động đã qua):

- Đã tải video YouTube công khai **Me at the zoo** (`jNQXAC9IVRw`), nhận file 474.561 byte; FFprobe xác nhận luồng video AV1, audio Opus, thời lượng 19,021 giây.
- Đã bấm **Lưu về máy** trên trình duyệt và nhận file MKV vào thư mục Downloads của trình duyệt.
- Đã kiểm tra trạng thái app và bố cục ở breakpoint mobile/desktop.
- Các nền tảng khác là các tích hợp engine, chưa được xác nhận từng nền tảng bằng video thực tế trong phiên này.

## Thành phần bên thứ ba

Giao diện, API, hàng đợi và adapter của app được viết riêng. F2 được cài như dependency từ commit `f6be8c0ffba9a127075bbeafe4838716650b6325` (Apache-2.0); yt-dlp dùng Unlicense ở lõi. Giữ giấy phép/thông báo của các dependency khi phân phối; bản build FFmpeg và các thành phần kèm theo có giấy phép riêng. Không chép mã MeTube, TikTokDownloader hoặc douyin-parse vào ứng dụng này.

Nguồn chính: [F2](https://github.com/Johnserf-Seed/f2) và [yt-dlp](https://github.com/yt-dlp/yt-dlp).

## Cập nhật 0.2.0

Đã bổ sung phiên khách Douyin tự động; cần dừng phiên Python cũ bằng Ctrl+C rồi chạy lại start.bat để API và giao diện nạp đủ bản mới. Tải lại trang, mở hàng đợi và bấm Thử lại ở video Douyin từng báo thiếu cookie. Các video và lịch sử hiện có được giữ nguyên.

Bộ kiểm thử hiện gồm 31 ca; phần guest cache, bảo mật dữ liệu phiên, nhận diện đúng video, làm mới một lần, lỗi xác minh và luồng tải cũ được kiểm tra độc lập. Kết quả cũ trong mục kiểm chứng bên trên là lịch sử của bản đầu.

## Cập nhật 0.2.1

Sửa trường hợp trang Douyin phản hồi chậm làm tác vụ hết thời gian chờ: giới hạn thời gian từng bước, vẫn kiểm tra phiên khách đã nhận được khi trang chưa tải xong và làm mới phiên khách khi kết nối thất bại. Hàng đợi hiển thị bước đang xử lý. Link chia sẻ được đổi sang mã video trước khi tải; lỗi mạng được tự thử lại có giới hạn. Bộ kiểm thử hiện có 34 ca đã qua.
