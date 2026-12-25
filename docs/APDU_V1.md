# APDU v1 — identity baseline và mở rộng phase 3–6

## Bổ sung: mở khóa lượt thử, giữ nguyên PIN (2026-12-22)

Khác với quên PIN (chủ thẻ đặt PIN mới qua đường khôi phục K), luồng này chỉ đặt lại số lượt thử OwnerPIN sau khi Admin duyệt; không đọc hoặc đổi PIN, không thay K, salt, hồ sơ, ảnh hay khóa ECDSA.

| INS | Nội dung | Kết quả |
| --- | --- | --- |
| 7B | Bắt đầu khi thẻ đã hết lượt thử | Nonce 32 byte, PIN generation 4 byte, unlock counter 4 byte, độ dài/chữ ký ECDSA của thẻ |
| 7C | Backend envelope có domain `RP/PIN-UNLOCK/v1\0`, đúng thẻ/chủ thẻ/khóa/generation/counter/nonce | Mở lại 3 lượt bằng PIN cũ; trả counter mới và chữ ký xác nhận |
| 7D | Nonce enrollment 32 byte | Chữ ký `RP/PIN-UNLOCK-SUPPORT/v1\0` xác nhận khả năng khi cấp thẻ |

Ba lệnh dùng Extended APDU. GET_CAPABILITIES giữ 14 byte cũ, thêm byte thứ 15 bằng 1 cho applet hỗ trợ. Backend chỉ ghi nhận khả năng khi đã xác minh bằng chứng ký. Thẻ cũ không có lệnh này trả không hỗ trợ; không nạp CAP mới lên NVM đã cấp.

7C lưu journal STAGED/counter/hash vé bền trước reset lượt thử. Sau ngắt nguồn, cùng vé hoàn tất đối soát trước thao tác PIN; vé đã hoàn tất chỉ trả lại biên nhận, không mở khóa lần nữa. Backend yêu cầu chủ thẻ + Admin duyệt riêng, xác minh biên nhận trước ghi hoàn tất; không làm mới hạn PIN hoặc hủy approval.

Applet V2 giữ byte format identity v1, bổ sung capability INS 15, nonce/grant INS 75/76 và archive ACK INS 43. Các lệnh dữ liệu/ký cần grant riêng. Xem [CARD_CONTROLS.md](CARD_CONTROLS.md).

Package AID `F052454C50415353`; ReleasePass applet `F052454C5041535301`; applet chẩn đoán riêng `F052454C5041535302`.

Các lệnh identity dùng CLA 80, P1=P2=00. Bộ lệnh bổ sung và codec P1=01 nằm trong [PHASE34.md](PHASE34.md). SELECT dùng `00 A4 04 00 Lc AID`. APDU nhận theo receive loop, kiểm tra độ dài. Endpoint bridge không mở chức năng gửi APDU tùy ý.

| INS | Lệnh | Điều kiện / kết quả |
|---|---|---|
| 10 | GET_INFO | 38 byte: protocol 1, personalized 1, retries 1, PIN validated 1, keyVersion 2, cardId 16, userId 16 |
| 11 | GET_PUBLIC_KEY | Sau cá nhân hóa, điểm P-256 uncompressed 65 byte |
| 12 | READ_ENROLLMENT_PROOF | Cần PIN hợp lệ; public key 65 + signature length u16 + DER signature |
| 20 | VERIFY_PIN | 6–12 chữ số, trả 9000 hoặc 63Cx; hết lượt trả 6983 |
| 21 | LOGOUT | Xóa xác thực và quyền ký auth-proof trong phiên |
| 13 | GET_STORAGE | Crypto profile, salt, iterations, receipt count/capacity và signCounter |
| 22 | CHANGE_PIN | Xác thực PIN cũ, mã hóa lại toàn bộ hồ sơ/biên nhận, commit OwnerPIN cùng active pointers |
| 30 / 31 | READ / UPDATE_PROFILE | Hồ sơ TLV UTF-8, cần PIN, identity/employee_code bất biến |
| 40 | SIGN_DECISION | Descriptor + backend ticket qua Extended APDU, nhận receipt/counter/signature DER |
| 41 / 42 | LIST / READ_RECEIPTS | Đọc biên nhận mã hóa sau PIN |
| 23 | AUTH_PROOF | Cần PIN vừa xác thực, backend envelope hợp lệ và card/user khớp; ký một lần rồi tiêu thụ quyền auth-proof |
| 70 | PERSONALIZE | Chỉ applet chưa cá nhân hóa; ticket backend + PIN, sinh khóa trên thẻ, ghi identity/PIN atomically, trả enrollment proof |

`GET_INFO` chưa cá nhân hóa trả cardId/userId bằng 0 và keyVersion 0. Backend không nhận một public key chỉ vì host gửi lên; phải kiểm tra proof gắn đúng ticket và trust anchor.

## Byte encoding

Card ID mới là serial hệ thống `RP-2026A-0001`: 13 byte ASCII nối 3 byte NUL trong vùng `cardId[16]`. UUID của thẻ cũ vẫn dùng 16 byte UUID như trước; không viết lại thẻ đã cấp. `GET_INFO`, ticket, descriptor và chữ ký đều dùng cùng vùng identity 16 byte. Các ID khác vẫn là UUID. Xem [quy tắc cấp serial](../management-web-ReleasePass/docs/CARD_SERIALS.md).

Chuỗi domain sau đây có byte NUL cuối như biểu diễn `\0`; không thêm NUL khác, không hash trước khi gọi ALG_ECDSA_SHA_256.

- Enrollment ticket (95 byte): `ASCII("RP/ENROLL/v1\0") || enrollmentId[16] || cardId[16] || userId[16] || keyVersion[2] || nonce[32]`.
- Backend envelope: `ticketLength[2] || ticket || signatureLength[1] || signatureDER`.
- PERSONALIZE thêm `pinLength[1] || pinASCII` vào sau envelope. PIN chỉ nằm trên kênh app/bridge → thẻ, không gửi backend.
- Enrollment proof: ECDSA P-256/SHA-256 trên `ASCII("RP/ENROLL-PROOF/v1\0") || ticket`.
- Auth ticket (131 byte): `ASCII("RP/AUTH/v1\0") || challengeId[16] || cardId[16] || userId[16] || expiresAt[8] || nonce[32] || loginTokenSHA256[32]`.
- AUTH_PROOF input là backend envelope, output là DER signature trên `ASCII("RP/AUTH-PROOF/v1\0") || authTicket`.

Backend trust public key được tạo trong `TrustAnchor.java` khi build từ `data/backend-key.pem`. Private key backend không được nhúng vào applet. Thay backend key đòi hỏi build/cấp thẻ mới; không âm thầm đổi anchor cho thẻ đang ACTIVE.

Applet không có clock tin cậy; backend kiểm tra hạn challenge, trạng thái thẻ/user/quyền và login binding trong transaction. Khóa ECDSA được sinh trên applet và không có APDU export private key. Proof xác thực thẻ không phải proof đã duyệt APK.

## Status words

9000 thành công; 63Cx sai PIN còn x lượt; 6983 khóa PIN; 6982 thiếu PIN/chữ ký/backend identity không hợp lệ; 6985 sai trạng thái; 6700 sai độ dài; 6A80 sai dữ liệu; 6A82 sai AID/đối tượng; 6D00/6E00 INS/CLA không hỗ trợ.

## CapabilityApplet — chỉ dành cho bài kiểm chứng

60 runtime/memory/transaction capacity; 61 SHA-256 streaming payload đến 4.096 byte; 62 AES-CBC test vector; 63 AES-CMAC test vector; 64 HMAC-SHA256 qua Signature API của simulator; 65 sinh P-256 diagnostic key; 66 ký diagnostic message; 67 RNG smoke check; 68 PBKDF2-HMAC-SHA256 32 byte với 1–10.000 vòng; 69 tăng counter persistent để so reset/restart; 6A HMAC-SHA256 tính bằng SHA-256 engine trên thẻ (RFC 2104).

INS 6A nhận `keyLength_u16_be || key || message`, trả MAC 32 byte. Key rỗng và key dài hơn block 64 byte được hỗ trợ; key dài được hash theo RFC 2104. Giới hạn tổng data diagnostic vẫn là 1.024 byte. INS 68 nhận `rounds_u16_be || passwordLength_u8 || saltLength_u8 || password || salt`, password 1–64 byte, salt 1–32 byte; từ bản sửa mới dùng CardHmac tính trên thẻ thay cho Signature HMAC không khớp vector trên runtime JCIDE hiện tại. INS 64 vẫn giữ nguyên để ghi nhận khả năng của HMAC native, không che kết quả sai. Không gửi PIN thật vào các lệnh diagnostic này.

Applet chẩn đoán dùng test keys do host cung cấp, không chia sẻ identity/private key với ReleasePassApplet, không cấp quyền backend. Trước triển khai sản phẩm phải bỏ applet chẩn đoán khỏi gói CAP.
