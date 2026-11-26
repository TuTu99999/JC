# APDU v1 — identity baseline và mở rộng phase 3–6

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
