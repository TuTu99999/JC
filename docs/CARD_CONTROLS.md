# Applet V2: cấp phép tại thẻ và lưu lịch sử dài hạn

## Không dừng ở lần ký 33

Thẻ giữ 32 ô vật lý cho một lô biên nhận. Trước chữ ký tiếp theo khi đầy, bridge lưu trọn lô vào PostgreSQL, backend kiểm tra ECDSA với public key lịch sử rồi commit. Sau đó backend mới ký ACK chứa cardId/keyVersion/count/counter/hash toàn bộ lô. Applet tự kiểm tra ACK và chỉ giải phóng khi khớp chính xác. Bộ đếm ký 64 bit, PIN, khóa, hồ sơ và danh tính không bị đặt lại.

Bảng `card_receipt_archive` lưu raw receipt đã mã hóa AES-256-GCM, AAD gồm cardId và counter. Trùng counter khác nội dung hoặc chữ ký sai bị từ chối. Retry cùng dữ liệu không tạo bản trùng. Lưu một biên nhận có chữ ký không đồng nghĩa cấp quyền cài; approval vẫn cần backend chấp nhận theo trạng thái nghiệp vụ.

```text
ACK = RP/ARCHIVE/v1\0 || cardId[16] || keyVersion[2]
      || count[2] || lastSignCounter[8] || batchSHA256[32]
batchSHA256 = SHA256(u16(len(receipt1)) || receipt1 || ...)
```

Không nhận ACK hợp lệ thì giữ nguyên biên nhận. Mất phản hồi sau DB commit có thể xin lại ACK. Applet commit count=0 trước khi xóa ciphertext, nên mất nguồn lúc xóa không làm lộ slot cũ hoặc đặt lại counter. Sau archive, thẻ giữ lô hiện tại; các lô trước nằm ở backend. Đây là giải phóng có chứng thực, không phải bộ nhớ thẻ vô hạn hoặc vòng ghi đè âm thầm.

Web có **Lưu lịch sử và giải phóng bộ nhớ thẻ** và **Xem lịch sử đã lưu từ tất cả thẻ của tôi**. Nhập vị trí 0, 100, 200... để xem từng trang tối đa 100 bản, kể cả thẻ cũ đã cấp lại.

## Applet tự kiểm tra giấy phép từng thao tác

PIN đúng đơn lẻ chưa đủ để đọc/sửa hồ sơ, ký hoặc đọc/xóa biên nhận. Mỗi lệnh cần grant do backend ký, gắn nonce 32 byte mới do thẻ sinh, INS và SHA-256 payload:

```text
RP/CARD-GRANT/v1\0 || cardId[16] || userId[16] || keyVersion[2]
|| cardNonce[32] || instruction[1] || flags[1] || payloadSHA256[32]
|| serverTime[8] || keyExpiresAt[8] || pinExpiresAt[8]
```

Flags: bit 0 thẻ ACTIVE, bit 1 chủ thẻ active và có APPROVER, bit 2 PIN còn hiệu lực. Applet kiểm tra ECDSA, ID/keyVersion, nonce, quyền, hạn khóa/PIN so với thời gian backend đã ký và hash dữ liệu. Grant dùng một lần, sai thao tác/hash cũng tiêu thụ grant; reset/deselect xóa nonce và grant. Mốc thời gian đã nhận được giữ bền để từ chối thời gian lùi.

Grant có bit ACTIVE=0 làm applet ghi cờ thu hồi bền; từ đó các lệnh PIN/thao tác bảo vệ bị từ chối kể cả sau restart. Không có lệnh mở lại cờ này. Backend thu hồi quyền online ngay; thẻ ghi nhận khi nhận thông báo có chữ ký. Admin kết nối thẻ bằng phiên Admin rồi gọi bridge `POST /control/sync`; `persisted_on_card=true` xác nhận đã ghi. Không thể đẩy trạng thái vào thẻ khi thẻ tắt/ngắt kết nối.

Backend vẫn giữ membership hiện hành, trạng thái approval và kết quả triển khai. Applet không có đồng hồ tin cậy độc lập hoặc khả năng biết ADB đã cài APK. Vì vậy applet kiểm tra thời gian trong grant, còn backend kiểm tra hạn thực tế và kiểm tra lại tại completion/prepare/commit. Không coi grant bị cố tình trì hoãn là quyền cài sau hạn. Tiêu thụ approval một lần tại backend vẫn được giữ. Đây là kiểm tra phối hợp hai lớp, không phải thẻ tự cập nhật trạng thái offline.

## Giao thức bổ sung

| APDU INS | Chức năng |
| --- | --- |
| `15` | Capability: trả `02` cho V2 |
| `75` | Sinh nonce mới, hủy grant đang có |
| `76` | Nhận envelope grant, kiểm tra chữ ký/quyền/hạn |
| `43` | Kiểm tra ACK lưu trữ và giải phóng lô |

INS `30`, `31`, `40`, `41`, `42`, `43` cần grant trước lệnh. INS `43` đồng thời cần PIN đúng và ACK. Thu hồi tại thẻ trả SW `6984`, bridge ánh xạ `CARD_REVOKED_ON_CARD`. Xác thực, đổi PIN quá hạn và rollover tiếp tục dùng giao thức chứng thực riêng.

Backend: `POST /cards/{id}/operation-grants`, `POST/GET /cards/{id}/receipt-archives`, `GET /me/receipt-archives`. Bridge: `POST /receipts/archive`, `POST /control/sync`. Grant chỉ gửi hash payload đến backend; không gửi PIN qua endpoint cấp phép.

## Nâng cấp và bằng chứng

V2 thay layout applet nên đã cấp ảnh mới theo quy trình quản trị sau full backup mã hóa trên D/E. Đã lưu 13 biên nhận của thẻ cũ vào DB, giữ hồ sơ và PIN demo khi cấp ảnh mới. Giữ ảnh cũ tại `data/oracle-card-pre-controls-20261126-210723`, CAP cũ và bản xuất mã hóa tại `data/card-controls-recovery`. Public key lịch sử vẫn kiểm tra chữ ký cũ; quyền chưa dùng của thẻ cũ bị vô hiệu khi cấp lại. Thẻ mới có cardId/khóa mới; archive các lần sau giữ nguyên cùng thẻ. Không chuyển fingerprint PIN bí mật giữa hai thẻ.

- `card-controls-upgrade.json`: cấp V2, giữ hồ sơ/PIN và 13 biên nhận.
- `test_card_controls.py`: PIN không đủ, nonce/chữ ký/hash/quyền/hạn, revocation qua reset, ACK sai không xóa, ký 33, archive chống giả/trùng.
- `test_card_controls_native.py`: Oracle native archive/ký 33, restart giữ profile/counter/receipt; thu hồi bền qua restart. Dùng NVM/cổng riêng, không khóa thẻ demo.
- `test_bridge_phase34.py`: bridge tự archive đủ 32 trước ký 33, backend giữ đủ lô; kiểm tra đổi PIN và mất phản hồi.
- `card-controls-live.json`: Oracle/PCSC/HTTP thật đọc hồ sơ qua grant, ký/hủy, archive hai bản mới, đọc đủ 15 bản lịch sử và xác nhận PIN đúng đơn lẻ không đọc được hồ sơ.

Các helper cấp grant trong `tests/card_harness.py` là test authority cho bài crypto/fault cũ. Test bảo mật dùng `raw_transmit`; test bridge tắt helper để đi đúng đường sản phẩm. Helper không có trong CAP, bridge hoặc runner vận hành.
