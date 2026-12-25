# Chuyển thẻ cũ sang applet hiện tại

Chuyển hồ sơ và ảnh sang **thẻ mới có Card ID và cặp khóa mới**. Không nạp CAP lên
NVM cũ, không xuất khóa riêng và không chuyển hạn mức. Biên nhận, khóa công khai
và lịch sử phát hành cũ tiếp tục gắn với Card ID cũ. Các lượt duyệt chưa dùng của
thẻ đã thu hồi cần ký lại; không chuyển chữ ký sang danh tính mới.

## Luồng

1. Có bản backup toàn hệ thống đã thử phục hồi, gồm DB, NVM, CAP được ghim và cấu
   hình khóa. Dừng việc chuyển nếu còn triển khai STARTED/UNKNOWN.
2. Chủ thẻ đăng nhập, tự nhập PIN cũ cục bộ. Nếu quên PIN hoặc bị khóa: chủ thẻ
   tạo yêu cầu khôi phục, Admin chỉ duyệt, chủ thẻ tự chọn PIN khôi phục. Chỉ dùng
   đường khôi phục chủ thẻ đã được thiết lập sẵn; không gọi API Admin đặt PIN cũ.
3. Đọc hồ sơ/ảnh thực từ thẻ; kiểm tra và lưu trữ các biên nhận có chữ ký. Ghi bản
   xuất vào journal AES-256-GCM, đọc lại để kiểm chứng trước khi thu hồi thẻ.
4. Admin cho phép thay thẻ bằng `/cards/{id}/replacement`: kiểm tra version và
   counter nguồn, thu hồi thẻ nguồn và mở lại bước tự cấp thẻ cho đúng chủ.
5. Ghi trạng thái thu hồi vào thẻ nguồn. Chủ thẻ tự tạo thẻ mới, chọn PIN mới,
   ghi hồ sơ/ảnh từ bản xuất; hệ thống thiết lập lại đường khôi phục riêng thẻ mới.
6. Đọc lại để so sánh toàn bộ hồ sơ, byte ảnh, chủ thẻ và mô hình khóa. Chỉ đánh
   dấu hoàn tất khi đúng dữ liệu và đường khôi phục đã sẵn sàng.

Hệ thống giữ ràng buộc một thẻ hoạt động/tài khoản. Vì vậy phải lưu chắc bản xuất
trước bước 4; không thể giữ cả hai thẻ hoạt động trong lúc ghi ảnh. Nếu cấp thẻ
mới thất bại, giữ nguyên NVM/CAP nguồn và journal để tiếp tục, không xóa dữ liệu.

## Công cụ cục bộ

Chạy từ thư mục repo, dùng Python của backend. Lần đầu bỏ `--apply` để xem nguồn;
khi thực hiện phải chỉ rõ manifest backup vừa kiểm tra trong 24 giờ qua:

```powershell
.\backend\.venv\Scripts\python.exe scripts\replace_pin_salt_cards.py `
  --card-id RP-2026A-0001 --owner approver --apply `
  --backup-manifest .runtime\pre-pin-salt-replacement-backup.log
```

Thêm `--recover-source` nếu cần luồng chủ thẻ khôi phục PIN. Mật khẩu/PIN nhập qua
ô nhập ẩn trên máy, không truyền bằng tham số, không lưu trong journal và không
in PIN mới. Admin không nhập PIN thay chủ thẻ.

Manifest là dòng JSON cuối của báo cáo backup: `restore_verified: true`,
`includes_original_nvm: true`, `files` chứa các đường dẫn backup còn tồn tại.
Journal ở `.runtime/card-replacements-v2/{CardID}.enc`, dùng khóa lưu trữ cấu hình
qua `AUDIT_KEY`/`AUDIT_KEY_FILE`, không phụ thuộc Windows DPAPI. Context mã hóa
gắn với Card ID để phát hiện đổi tên/tráo journal. PIN và cả hash của body chứa
PIN đều không được ghi vào checkpoint. Giữ journal cùng bản backup sau khi xong.

Chạy lại cùng lệnh để tiếp tục đúng journal. Khi mất phản hồi sau khi cá nhân hóa,
chủ thẻ có thể đăng nhập lại và đối soát trong cửa sổ cấp thẻ 15 phút. Ngoài cửa
sổ này công cụ dừng để kiểm tra thủ công, không tự cấp thêm thẻ. Journal đời cũ
chứa PIN do Admin sinh bị từ chối, không tự phát lại.

## Giới hạn cần giữ đúng

- Thẻ đã quên PIN mà chưa có đường khôi phục chủ thẻ: không đọc được dữ liệu chưa
  đồng bộ. Công cụ dừng trước thu hồi; không thay bằng dữ liệu DB rồi báo đã giữ
  đủ dữ liệu trên thẻ.
- Bản xuất giữ dữ liệu, không giữ khóa riêng của thẻ trong file khác. Khóa riêng
  nguồn vẫn chỉ nằm trong NVM nguồn; thẻ mới sinh khóa riêng mới.
- Định danh slot của mỗi lần thay thẻ gắn với thẻ nguồn vừa thu hồi. Retry dùng
  cùng slot/cổng, lần thay tiếp theo dùng slot mới và cổng tăng dần.
- Kiểm thử dùng NVM và schema Postgres riêng. Sửa/chạy test không tự chuyển các
  thẻ demo đang dùng.


## Kết quả kiểm chứng 22/12/2026

Ba ca chuyển thẻ native đều đạt. Lượt tổng kiểm tra 347 ca backend/Oracle đạt sau
khi chạy lại hai bài frame cần web 5173; 3 bài được bỏ qua có chủ đích (Admin reset
legacy và POSIX permissions). Web đạt 185 unit + 108 E2E; Android ép chạy lại 204
unit và build đạt. Chưa thực hiện chuyển trên các NVM demo thật.
