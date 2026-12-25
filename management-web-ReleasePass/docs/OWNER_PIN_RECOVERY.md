# Khôi phục PIN — Admin duyệt, chủ thẻ tự đặt PIN

## Phạm vi

Thẻ **cấp mới** dùng CAP `build/card-unlock/releasepass/card/javacard/card.cap`, có cả recovery và mở khóa lượt thử riêng. Ảnh thẻ đã cấp luôn giữ CAP riêng; không nâng cấp hoặc thay thế NVM cũ. Khả năng recovery đọc từ đăng ký custody, khả năng mở khóa đọc từ bằng chứng ký khi cấp thẻ; không suy đoán từ role hay tên thẻ. Thẻ có recovery nhưng chưa hỗ trợ mở khóa riêng vẫn có thể đặt PIN mới qua luồng Quên PIN.

Developer và Approver đều khôi phục thẻ của chính mình. Admin không được duyệt thẻ của chính mình, không được thực thi bước đặt PIN thay chủ thẻ.

## Thao tác trên web

1. Chủ thẻ: **Thẻ của tôi → PIN & bảo mật → Quên PIN**, nhập lý do, gửi yêu cầu. Nếu đang ở màn hình kích hoạt lần đầu, chọn thẻ lựa chọn Quên PIN.
2. Admin: mở thông báo hoặc **Quản lý thẻ → Xem chi tiết đúng chủ thẻ → Quên PIN**, chọn Duyệt hoặc Từ chối. Màn hình Admin không nhúng form PIN.
3. Chủ thẻ mở lại mục khôi phục, chọn **Tự đặt PIN mới**, nhập hai lần trong frame cục bộ. Không nhập PIN cũ hoặc PIN tạm.
4. Chỉ hiển thị thành công sau khi backend xác minh xác nhận có chữ ký từ thẻ. Lượt sai trở về 3, dữ liệu được giữ nguyên.

Cấp mới vẫn dùng PIN ban đầu 111111 và bắt buộc chủ thẻ đổi; khôi phục là luồng riêng, không sử dụng PIN tạm. Khôi phục do chính chủ hoàn tất cũng đáp ứng điều kiện kích hoạt lần đầu.

## Mở khóa khi vẫn nhớ PIN cũ

1. Nhập sai 3 lần khiến thẻ hết lượt thử. Chọn **PIN & bảo mật → Mở khóa thẻ**; đây là trang riêng, không dùng form Quên PIN.
2. Gửi lý do. Admin xác minh chủ thẻ và duyệt ở tab **Mở khóa thẻ** của đúng thẻ; có thể từ chối. Admin không nhập PIN.
3. Chủ thẻ chọn **Tiếp tục mở khóa thẻ** → **Mở khóa và giữ PIN cũ**. Không có ô PIN mới. Chỉ báo hoàn tất khi thẻ và backend đã đối soát.
4. Dùng lại đúng PIN cũ với 3 lượt thử. PIN hết hạn vẫn hết hạn; mở khóa không gia hạn PIN. Nếu không nhớ PIN, dùng luồng Quên PIN và đặt PIN mới sau khi yêu cầu hiện tại được giải quyết.

Hồ sơ/ảnh, K/KEK, hạn PIN, thế hệ PIN và khóa ký giữ nguyên. Vé đã dùng không thể dùng để mở thêm lần nữa; journal NVM cho phép tiếp tục an toàn khi bị ngắt giữa chừng. Thẻ cũ không có lệnh mở khóa riêng báo rõ chưa hỗ trợ, không tự đổi PIN hoặc sửa file thẻ.

## Khóa và lưu trữ

- K là bộ khóa dữ liệu ngẫu nhiên trên thẻ: AES-128 mã hóa và AES-128 CMAC kiểm tra bản ghi. Không đổi K khi đổi/khôi phục PIN.
- KEK là 32 byte PBKDF2-HMAC-SHA256(PIN, salt16, 10000), tách hai khóa bọc AES/CMAC. Không trộn bí mật thẻ vào KEK.
- PIN envelope và recovery envelope là các gói CBC + encrypt-then-CMAC. Khóa dạng rõ chỉ nằm trong vùng RAM tạm/khóa transient.
- Backend sinh S 32 byte riêng mỗi thẻ. `recovery_secrets.payload` được AES-GCM mã hóa bằng master key hiện có, cấp qua `AUDIT_KEY` hoặc file bí mật `AUDIT_KEY_FILE` với quyền đọc riêng; backend không dùng DPAPI. Không trả S dạng rõ qua API. Chi tiết giữ/chuyển khóa: [PERSISTENCE_KEY.md](PERSISTENCE_KEY.md).
- R được HKDF-SHA256(S, salt=CardUID||version, info=RP/RECOVERY-WRAP/v1) tạo trên thẻ để bọc K. S/R không lưu rõ trong NVM.
- Thẻ có cặp RSA-2048 CRT **riêng** cho vận chuyển S bằng OAEP-SHA256/MGF1-SHA256. Public key này có bằng chứng ECDSA gắn với danh tính thẻ; không dùng ECDSA để mã hóa. Khóa RSA riêng không xuất qua APDU.
- ECDSA P-256/SHA-256 vẫn ký các bằng chứng và quyết định. Card ID và các khóa ECDSA không thay sau khôi phục.
- Bí mật PIN-history/request-commitment trên thẻ chỉ bảo vệ lịch sử PIN và ràng buộc PIN mới với nonce; không mở được recovery envelope và không tham gia KEK.

## Giao thức

Cấp thẻ xong, bridge đọc khóa vận chuyển có bằng chứng qua INS79, backend xác minh rồi cấp S đã mã hóa cho khóa này; INS7A thiết lập recovery envelope khi thẻ đã xác thực PIN. Backend chỉ đánh dấu custody sẵn sàng sau xác nhận ký của thẻ.

Khi khôi phục, INS77 nhận PIN mới cục bộ, kiểm tra định dạng/lịch sử PIN và tạo nonce/commitment cùng bằng chứng có chữ ký. Backend yêu cầu đúng chủ, đúng quyết định Admin, đúng thế hệ PIN, rồi ký vé RESET/v2 gắn card/owner/key/nonce/counter/hash gói mã hóa. Gói RSA chứa S hiện tại, S mới, CardUID và phiên bản.

INS78 xác minh vé, mở S trong RAM, dùng R mở cùng K, bọc K theo PIN/salt mới và theo S mới. OwnerPIN, thế hệ PIN, con trỏ hai envelope, phiên bản recovery và biên nhận reset được công bố trong cùng giao dịch Java Card. Không ghi lại ciphertext hồ sơ/ảnh/hạn mức/biên nhận.

INS78/7A sử dụng lớp truyền base64 APDU có sẵn để tương thích việc chia chunk trên Oracle; đây chỉ là biểu diễn vận chuyển, không thay mã hóa hay xác minh chữ ký. PIN/ảnh/hồ sơ tiếp tục được che trong log.

## Gián đoạn và đồng thời

Backend giữ S hiện tại và S đang chuyển tới khi nhận xác nhận hợp lệ. Không xóa S cũ khi chỉ mới gửi vé. Thẻ dùng vùng staging và giao dịch nguyên tử để không công bố dở một nửa PIN/envelope.

Nếu đã đổi PIN nhưng mất phản hồi: bridge không lưu PIN, chỉ có thể giữ bằng chứng công khai. Sau restart thẻ/bridge, gửi lại vé để thẻ dựng xác nhận từ biên nhận reset bền; backend đối soát, chốt S mới đúng một lần. Xác thực PIN đã đồng bộ thế hệ trước đó không cản đối soát đúng bằng chứng reset.

Một thẻ chỉ có một yêu cầu đang mở; khóa dòng Card trước các dòng yêu cầu/operation. Quyết định dùng expected_version và Idempotency-Key. Không cho xoay khóa ký khi thao tác recovery đang mở để tránh đổi khóa giữa lúc đối soát.

Yêu cầu chờ duyệt có hạn 24 giờ; quyết định duyệt có hạn 15 phút; backend chỉ cấp vé ngắn hạn khi quyết định còn hiệu lực. Thẻ kiểm tra nonce/counter/chữ ký và cửa sổ cấp quyền hiện có, không giả định có đồng hồ thời gian thực đáng tin cậy.

Yêu cầu ISSUED không bị xóa khi hết hạn vì có thể thẻ đã đổi PIN. Chủ thẻ thử đối soát trước; nếu cần thực hiện lại sau hết hạn, Admin gia hạn cùng yêu cầu. Giữ nguyên S đang chuyển cho tới khi xác minh kết quả.

Tối đa 3 yêu cầu đã cấp vé/hoàn tất mỗi ngày UTC; vượt mức chỉ chặn khôi phục, không thu hồi thẻ. Lịch sử và thông báo không chứa PIN/K/S dạng rõ.

## API và dữ liệu

- GET `/oracle/cards/{card_id}/recovery-capability`
- GET `/oracle/pin-recovery-requests` — theo quyền, 10 mục/trang.
- POST `/oracle/cards/{card_id}/pin-recovery-requests` — chủ thẻ.
- POST `/oracle/pin-recovery-requests/{id}/decision` — Admin khác chủ thẻ.
- POST `/oracle/pin-recovery-requests/{id}/open` — chủ thẻ.
- `/oracle/pin-resets/{operation_id}` và ticket/complete/replay-ticket — chỉ chủ của yêu cầu mới; các API Admin legacy vẫn tách riêng cho CAP legacy, không dùng cho custody mới.
- `recovery_secrets` lưu S được mã hóa, public transport key, phiên bản và trạng thái provisioning.
- `pin_recovery_requests` lưu chủ/Admin, lý do mã hóa, trạng thái, thời hạn, revision và operation.

Backup toàn hệ thống tiếp tục gồm DB, tất cả NVM/CAP được ghim, catalog và cấu hình khóa bảo vệ. Kiểm tra phục hồi có thêm số lượng bản ghi của các bảng custody, yêu cầu và thông báo.

## Bằng chứng kiểm tra

- Khóa sau 3 PIN sai, Admin không được đặt PIN, chủ thẻ tự đặt PIN: hồ sơ/ảnh/hạn mức/biên nhận/CardID còn nguyên sau restart.
- Mất phản hồi sau commit thẻ, bỏ cache bridge, restart VM rồi đối soát; tiếp tục khôi phục lần hai bằng S mới.
- Đổi PIN thường, ký/nhận hạn mức/lưu trữ biên nhận/xoay khóa, hai tài khoản/cổng riêng và cổng bị chiếm.
- Chặn khác chủ, tự duyệt, chưa duyệt; tạo/duyệt đồng thời chỉ một bên thành công; giới hạn ngày; gia hạn không nhận PIN.
- Web phân biệt Admin chỉ duyệt và chủ thẻ nhập PIN trong frame; kiểm tra desktop/mobile không có PIN trong postMessage về React.

Các bài native dùng ảnh NVM và schema Postgres thử nghiệm, không dùng ảnh thẻ thật của dự án.
