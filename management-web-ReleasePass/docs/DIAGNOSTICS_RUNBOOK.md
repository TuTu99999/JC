# Điều tra sự cố và báo cáo tổng hợp

Developer mở **Chi tiết yêu cầu → Các lần triển khai → Điều tra sự cố**. Approver mở từ **Triển khai → Chi tiết → Điều tra sự cố**. Nhập sự cố, bắt đầu, xem nhận định và bằng chứng, rồi bấm **Tải báo cáo tổng hợp**. Khi chưa đủ log, màn hình và PDF nói rõ phần còn thiếu.

Developer được mở điều tra cho yêu cầu của mình; Approver được mở trong dự án được cấp quyền. Admin chỉ có quyền đọc. Báo cáo không cấp quyền triển khai, không thay chữ ký thẻ. Nút tạo yêu cầu rollback chỉ hiện với Developer và một bản trước đủ điều kiện; Approver chỉ mở yêu cầu rollback đã tồn tại. Yêu cầu vẫn cần ký duyệt riêng.

## Cấu hình 9Router

Backend gọi Responses API của gateway. Không gọi trực tiếp OpenAI và không tự đổi model khi lỗi.

```dotenv
DIAGNOSTICS_ENABLED=true
DIAGNOSTICS_BASE_URL=http://127.0.0.1:20128/v1
DIAGNOSTICS_MODEL=cx/gpt-6.1-sol
DIAGNOSTICS_API_KEY_FILE=D:/JavaCard/management-web-ReleasePass/.runtime/diagnostics/router.key
DIAGNOSTICS_MAX_TOKENS=80000
```

Tệp khóa chứa khóa API **của gateway**, nằm ngoài Git và chỉ tài khoản chạy dịch vụ được đọc. Có thể dùng `OPENAI_API_KEY` thay tệp; tên này để tương thích OpenAI API, giá trị vẫn là khóa gateway. Không đặt khóa trong biến `VITE_*`, URL hoặc mã React. Với máy khác, thay đường dẫn khóa và địa chỉ gateway; gateway từ xa bắt buộc HTTPS.

Bật 9Router đã cài trên máy và đăng nhập nhà cung cấp trong dashboard. Khi gateway báo `PROVIDER_AUTH_EXPIRED`, đăng nhập lại nhà cung cấp rồi chọn phân tích lại. Không hạ mức xác thực hoặc đổi sang một model khác để che lỗi. `store:false` được gửi trong mọi lượt gọi; chính sách lưu log của gateway/nhà cung cấp vẫn do người vận hành cấu hình.

## Bật hệ thống

Trong thư mục repo:

```powershell
.\scripts\start-oracle-demo.ps1
```

Launcher bật backend, web, Oracle và hai tiến trình điều tra `worker`/`collector`. Sau khi đổi cấu hình backend:

```powershell
.\scripts\start-oracle-demo.ps1 -RestartBackend
```

Không cần giữ trang điều tra mở. Công việc và lease lưu trong PostgreSQL. Worker nhận lại công việc khi lease cũ hết hạn; deadline và ngân sách không được nới vô hạn. Thay đổi mã đang chạy cần khởi động lại worker cùng backend. Launcher không tự tải hoặc cài 9Router.

Log vận hành chỉ ghi loại lỗi:

- `.runtime/diagnostic-worker.stderr.log`
- `.runtime/diagnostic-collector.stderr.log`
- `.runtime/backend.stderr.log`

## Thu thập dữ liệu

Collector dùng runner token hiện có và những lệnh ADB cố định: kiểm tra thiết bị, đọc SDK/package/version, đọc hash APK và log theo UID. Không có lệnh shell do AI viết; không cài/gỡ/chạy lại app hay xóa log. Không đọc PIN, khóa thẻ, hồ sơ hoặc ảnh chủ thẻ.

Chỉ lấy log runtime khi đúng bản hiện tại, version/hash APK khớp và UID không dùng chung với package khác. Bản lịch sử hoặc bản đang cài khác sẽ được ghi rõ giới hạn thay vì dùng nhầm log. Chỉ hỗ trợ APK đơn có `base.apk`; split APK chưa được xác minh sẽ không thu runtime log.

Mỗi case nhận tối đa hai nguồn trực tiếp: quan sát thiết bị và log ứng dụng đã che thông tin nhạy cảm; nội dung mỗi nguồn tối đa 64 KiB. Log giới hạn 1.200 dòng, lọc trong khoảng 5 phút trước đến 1 phút sau lúc mở điều tra. Collector chụp một lần, không theo dõi log liên tục. Agent có thể đọc từng đoạn và tra báo cáo cũ cùng dự án/package.

## Vòng agent và lưu trữ

Hai agent APK/môi trường và log/lịch sử chạy song song; agent tổng hợp đọc lại bằng chứng rồi chốt báo cáo. Mỗi lượt dùng `cx/gpt-6.1-sol`, công cụ có schema/allowlist riêng. Mặc định tối đa 5 vòng/agent, 16 lần đọc công cụ/case, 80.000 token ước lượng/case, deadline 180 giây, một case được thực thi tại một thời điểm. Token thực được ghi từ phản hồi gateway; việc đặt trước ngân sách là ước lượng, không phải đo lường hóa đơn chính xác.

Snapshot, mô tả, nội dung bằng chứng, kết quả agent và báo cáo được mã hóa qua cơ chế AES-256-GCM hiện có của backend. Agent chỉ nhận dữ liệu do các công cụ trong phạm vi case trả về, không có kết nối SQL hay thông tin đăng nhập DB. Kết luận bắt buộc dẫn bằng chứng đã đọc; tham chiếu lạ bị từ chối. Không lưu suy nghĩ nội bộ của model.

Phân tích lại tạo case mới; không ghi đè bằng chứng cũ. PDF lấy từ báo cáo đã lưu và phiên bản được yêu cầu, dùng Times New Roman, nội dung cỡ 13, giãn dòng 19,5 và tiêu đề lớn hơn. **Ngày giờ trong tên file là lúc agent hoàn tất báo cáo (`updated_at` lưu tại bước chốt kết quả), theo giờ Việt Nam; tải lại không thay timestamp.** Ví dụ `ReleasePass_Bao-cao-su-co_22-12-2026_19-15-36_v4.pdf`. Linux có thể cấu hình `DIAGNOSTICS_PDF_FONT` trỏ tới tệp Times New Roman đã được cấp phép; mặc định dự phòng Liberation Serif/DejaVu khi thiếu font. Báo cáo có mục dữ kiện/giả thuyết/thông tin thiếu/đề xuất/danh mục bằng chứng; không xuất log thô và không mang chữ ký ECDSA của thẻ.

## Kiểm thử

Mặc định các kiểm thử không gọi AI. Các ca thật cần bật rõ ràng, cấu hình gateway và Chrome đã cài:

```powershell
# Trong backend/, chạy riêng từng lệnh bằng .venv/Scripts/python.exe
$env:LIVE_DIAGNOSTICS_TEST='1'
.venv\Scripts\python.exe -m pytest tests/test_diagnostics.py::test_live_three_agents_through_9router -v

$env:LIVE_DIAGNOSTICS_BROWSER='1'
.venv\Scripts\python.exe -m pytest tests/test_diagnostics_browser.py -v
```

Ca trình duyệt dùng schema kiểm thử riêng cùng cổng 18101/5183, collector chỉ đọc Emulator thật. Không ghi lượt triển khai giả vào DB demo. Nếu các cổng kiểm thử bị chiếm, ca kiểm thử dừng và không tắt tiến trình lạ. Biến `DEBUG_DIAGNOSTICS_PROVIDER=1` chỉ dùng trong kiểm thử trình duyệt để thay provider bằng fixture khi chẩn đoán lỗi UI; đây không phải chế độ chạy thật.

Các khả năng như upload source/mapping, retrace, báo cáo phản hồi người dùng và collector chờ thêm log là hướng mở rộng trong tài liệu thiết kế, chưa có trong phiên bản này.
