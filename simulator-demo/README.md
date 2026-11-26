# Java Card Simulator — bản xem thử

Demo nhỏ để quan sát thẻ Java Card giả lập, tách khỏi app ReleasePass đầy đủ.

Môi trường tích hợp mục tiêu của ReleasePass hiện là **JCIDE + đầu đọc ảo JAVACOS qua PC/SC**, xem [spec](../ReleasePass_SPEC.md) mục 2. Demo trong thư mục này vẫn chạy jCardSim trực tiếp, dùng để tham khảo/kiểm tra nhanh; chưa phải bản đã chuyển sang JCIDE.

Chạy `./start-demo.ps1` trong PowerShell. Cần JDK trên PATH; thư viện đã nằm trong `lib`.

- PIN demo công khai: **123456**. Dùng dữ liệu giả, không nhập PIN thật vào demo.
- Thử đọc hồ sơ trước/sau khi xác thực; xem APDU/status word bên phải.
- Nhập sai 3 lần sẽ khóa thẻ; Reset thẻ không mở khóa.
- “Tạo thẻ demo mới” tạo runtime/app applet khác, không phải mở khóa thẻ cũ.
- Đóng cửa sổ kết thúc phiên; demo chưa lưu trạng thái qua process restart.
- Chưa có AES, đổi PIN, ECDSA, backend, APK hoặc các chức năng ReleasePass còn lại.

Thư viện: [jCardSim](https://github.com/licel/jcardsim), bản phân phối `com.klinec:jcardsim:3.0.5.9` từ Maven Central (Apache-2.0).

SHA-256 JAR: `fc89c2bfdd4d25559f0e5f687a9bd87d53b769569424655dfc76b48ce323b90b`.

Kiểm tra không mở UI sau khi build:

```powershell
java -cp 'classes;lib/jcardsim-3.0.5.9.jar' CardPreview --self-test
```
