# JCIDE đã cài trên ổ D

Ngày cài: 07/11/2026.

- Phiên bản JCIDE: **7.3.0.0**, build 2021-07-07.
- Thư mục JCKit: `D:\JavaCard\tools\JCIDE`.
- Chương trình: `D:\JavaCard\tools\JCIDE\SDK\Tools\JCIDE\JCIDE.exe`.
- Shortcut mở nhanh: `D:\JavaCard\JCIDE.lnk`.
- Dung lượng tệp đã cài: khoảng **540 MiB**, gồm SDK và các công cụ đi kèm.
- Bộ cài dự phòng còn giữ tại `tools\downloads\JCKit_Release_Version_v7.3.0.0.zip` (khoảng 289 MiB).

## Nguồn và xác minh

Bộ cài lấy từ Google Drive do bài phát hành chính thức của JavaCardOS liên kết:
https://www.javacardos.com/javacardforum/viewtopic.php?t=3569

Bài viết mang tên 7.4.0.3 nhưng liên kết cung cấp bản 7.3.0.0; phiên bản được xác nhận lại trực tiếp từ JCIDE.exe sau cài.

Gói 2024 trên máy chủ FEITIAN truyền quá chậm nên đã dừng tải, không cài bản đó.

SHA-256 của ZIP đã tải:
`e6c431ecef1a5715bc019ba2706aa715cda8807592fb224db7a2cfd43b401fe2`

Setup NSIS hoàn tất với exit code 0. Cửa sổ JCIDE `Start Page` đã khởi động và phản hồi.

## Đầu đọc ảo

Driver đi kèm dùng catalog có chữ ký FEITIAN hợp lệ theo Windows Authenticode. Không sử dụng bộ cài BixVReader hoặc chứng thư thử nghiệm của BixVReader.

Sau cài đặt, Windows xác nhận:

- JAVACOS Virtual Contactless Reader: OK, mã lỗi thiết bị 0.
- JAVACOS Virtual Contact Reader: OK, mã lỗi thiết bị 0.
- Dịch vụ Smart Card (`SCardSvr`): Running.

Thư mục ứng dụng nằm ở D; driver và đăng ký dịch vụ hệ thống vẫn được Windows quản lý trên ổ hệ thống.

Để dùng applet qua PC/SC trong JCIDE, mở Tool → IDE Options → Run/Debug/Configuration, bật Enable PCSC Interface rồi chạy project applet. Tham khảo:
https://javacardos.com/javacardforum/viewtopic.php?t=3

Demo cũ ở `simulator-demo/DemoApplet.java` vẫn thuộc jCardSim. Project phase 2 `card/ReleasePass.jcproj` đã F7/Run thành công trên JCIDE. Đường PC/SC đã kiểm chứng AES/ECDSA/Extended APDU và HMAC/PBKDF2 tính trong applet bằng SHA-256; luồng cấp/PIN/xác thực/thu hồi cũng đạt. Kết quả harness và native được ghi riêng.

Nếu Build báo `javacard cannot be resolved`, đóng hẳn JCIDE trước, chạy `.venv\Scripts\python.exe scripts\configure_jcide.py` từ thư mục dự án rồi mở lại `D:\JavaCard\ReleasePass.jcsln`. Script cấu hình API 305u3, converter 3.0.5 Classic, Java 1.5, UTF-8 và đường dẫn nguồn phụ trợ trong cả project lẫn các bản cấu hình build riêng của solution ở `.jcideslndata/*/BuildAndDebugConfigItem/`. Chỉ sửa `.jcproj` là chưa đủ nếu solution đã lưu một bản cấu hình Debug cũ. Không chỉnh file cấu hình khi JCIDE đang mở vì IDE có thể ghi đè bằng dữ liệu cũ. Bấm Build All Packages (F7) và xem Output → Build; cần xác nhận thành công trước khi Run.

Script cũng đặt thư mục export `305u3/export_files/api_export_files` vào ExportPaths để converter tìm được `framework.exp`, đồng thời đặt thư mục xuất CAP là `card/bin/Debug`. API JAR dùng cho biên dịch không thay thế các file `.exp`. Bản IDE hiện vẫn có thể dùng source/target 1.7; converter đã được kiểm tra thành công với chính class Java 7 mà IDE sinh ra.

Đặc tả tích hợp dùng JCIDE + PC/SC ở [ReleasePass_SPEC.md](ReleasePass_SPEC.md), đặc biệt mục 2.1–2.3 và phase 1. Đã có project applet/build CAP cùng backend/bridge cho phase 0–2; trạng thái kiểm chứng thực tế nằm trong [PHASE_STATUS.md](docs/PHASE_STATUS.md). Chưa được coi là đạt gate JCIDE chỉ vì build CAP hoặc test jCardSim thành công.

Đã kiểm tra riêng reset và Terminate/Run: reset giữ identity/khóa PIN/counter; Terminate/Run mặc định làm mất state dù nội dung CAP giữ nguyên. Hành vi này phù hợp với hướng dẫn: https://javacardos.com/javacardforum/viewtopic.php?t=551. Gate persistence chưa đạt; không nghiệm thu đầy đủ phase 1/2 hoặc giả vờ khôi phục cùng thẻ bằng registry backend. Cần giải pháp lưu/khôi phục được kiểm chứng hoặc runtime đáp ứng. Thẻ demo hiện tại chỉ dùng khi giữ nguyên phiên Run; xem `docs/DEMO.md`.

## Gỡ cài đặt

Dùng trình gỡ của bộ kit: `D:\JavaCard\tools\JCIDE\uninst.exe` hoặc mục ứng dụng được đăng ký bởi bộ cài. Nếu cần gỡ cả đầu đọc ảo, kiểm tra hai thiết bị JAVACOS trong Device Manager; không chỉ xóa thư mục ứng dụng.
