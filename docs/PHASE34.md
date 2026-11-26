# Hợp đồng tích hợp phase 3–4

Applet V2 bổ sung grant từng thao tác do thẻ kiểm tra và archive có ACK để tiếp tục sau 32 biên nhận. Xem [CARD_CONTROLS.md](CARD_CONTROLS.md); các mô tả giới hạn đầy thẻ trước đây chỉ áp dụng khi chưa nhận ACK lưu trữ hợp lệ.

Tài liệu này chốt byte encoding và các API cho nhóm web/app. Backend và bridge dùng schema OpenAPI tại `/openapi.json`. PIN được gửi tới bridge trên localhost và applet. Các API backend xử lý hồ sơ liên hệ, artifact, yêu cầu, challenge và chữ ký.

## Hồ sơ và PIN

Hồ sơ dùng TLV có tag u16, length u16, cả hai big-endian. Phải có đúng các tag tăng dần sau, kể cả trường chuỗi rỗng.

| Tag | Trường | Encoding / giới hạn byte |
|---|---|---|
| 1 | schemaVersion | `01` |
| 2 | display_name | UTF-8, 128 |
| 3 | employee_code | UTF-8, 64, bất biến sau cấp thẻ |
| 4 | email | UTF-8, 128 |
| 5 | department | UTF-8, 128 |

Tổng tối đa 512 byte. UTF-8 phải hợp lệ, gồm kiểm tra overlong, surrogate và giới hạn Unicode. Chuỗi chứa ASCII control hoặc DEL bị từ chối. cardId/userId/keyVersion nằm ngoài hồ sơ và giữ nguyên khi cập nhật. Quyền được lấy từ membership của backend.

| API bridge | Thao tác |
|---|---|
| `GET /storage` | Salt/tham số KDF, số biên nhận, capacity, signCounter công khai |
| `GET /profile` | Đọc hồ sơ đã giải mã sau PIN và backend card-session hợp lệ |
| `POST /profile` | Body gồm display_name, email, department. Bridge giữ employee_code từ thẻ |
| `POST /profile/sync` | Đọc lại thẻ và gửi bản liên hệ tới backend, trả synced=true khi thành công |
| `POST /change-pin` | Body old_pin/new_pin. Thành công sẽ đóng phiên và yêu cầu kết nối, xác thực lại |
| `GET /receipts?offset=0&limit=8` | Đọc biên nhận phân trang sau xác thực |
| `GET /receipts/{index}` | Đọc biên nhận theo vị trí từ 0 tới 31 |

Backend có `GET/PUT /me/profile`. Đây là dữ liệu liên hệ do người dùng cung cấp. Việc đồng bộ độc lập với cập nhật trên thẻ, lỗi đồng bộ được trả về để app thử lại. Dữ liệu này không thay đổi membership hoặc identity. `POST /cards/{id}/sessions/end` kết thúc các phiên thẻ sau đổi PIN.

APDU bổ sung giữ GET_INFO v1 dài 38 byte để tương thích caller cũ.

| INS | Dữ liệu / kết quả |
|---|---|
| 13 | GET_STORAGE, kết quả 35 byte dưới đây |
| 22 | `oldLength_u8 || oldPIN || newLength_u8 || newPIN` |
| 30 | READ_PROFILE, trả đúng TLV hồ sơ |
| 31 | UPDATE_PROFILE, nhận TLV hồ sơ, employee_code phải khớp dữ liệu đang lưu |
| 41 | LIST_RECEIPTS, nhận `offset_u16 || limit_u8`, trả `total_u16 || offset_u16 || count_u8 || indexes_u16[]` |
| 42 | READ_RECEIPT, nhận index u16, trả receipt schema bên dưới |

GET_STORAGE trả `cryptoProfile_u8 || iterations_u16 || activeSalt[16] || receiptCount_u16 || capacity_u16 || maxProfile_u16 || maxReceipt_u16 || signCounter_u64`. Giá trị được chốt là cryptoProfile=1, iterations=10.000, capacity=32, maxProfile=512, maxReceipt=1.024.

Lệnh đọc có thể trả trên 255 byte dùng extended APDU. Host gửi Le=4.096 trong case 2E hoặc 4E. Sau block đầu, receive loop dùng offset 5 cho các block T=1 tiếp theo. Descriptor RELEASE tối đa 754 byte. Descriptor ROLLBACK/HỦY được bổ sung trong PHASE56.md, tổng descriptor tối đa 900 byte để nằm trong receipt 1.024 byte.

Oracle 26.0 trên máy thử gặp lỗi ngắt kết nối phụ thuộc nội dung khi truyền raw binary qua nhiều block T=1, tái hiện bằng payload toàn byte 0. Lớp truyền dùng P1=01 cho PERSONALIZE/UPDATE_PROFILE/SIGN_DECISION có dữ liệu trên 245 byte. CData là Base64 chuẩn của toàn bộ payload nhị phân. Applet kiểm tra padding/canonical encoding rồi giải mã trong RAM. Hash, chữ ký và biên nhận dùng bytes nhị phân gốc. P1=00 giữ hỗ trợ raw, P2 luôn 00. Helper protocol.command tự chọn encoding. Diagnostic Extended APDU 4.096 byte dùng vector pattern đã ghi trong báo cáo.

## Crypto và lưu trữ

```text
B    = PBKDF2-HMAC-SHA256(PIN_ASCII, salt[16], 10000, 32)
Kenc = HMAC-SHA256(S_card[32], ASCII("ReleasePass/enc/v1") || B)[0:16]
Kmac = HMAC-SHA256(S_card[32], ASCII("ReleasePass/mac/v1") || B)[0:16]
```

S_card được tạo trong thẻ. Khóa AES là transient CLEAR_ON_DESELECT. HMAC dùng CardHmac trên SHA-256 của thẻ. KDF có vector đối chiếu độc lập bằng Python. Mỗi lần ghi dùng IV ngẫu nhiên mới, AES-128-CBC, padding `80 00 ...` tới block kế tiếp và CMAC trên header cùng ciphertext.

```text
schema_u8 || type_u8 || index_u16 || generation_u32
|| IV[16] || ciphertextLength_u16 || ciphertext || CMAC[16]
```

Type 1 là hồ sơ ở index 0, type 2 là biên nhận ở index 1–32. Applet kiểm tra tag/header và MAC trước giải mã. Hai vùng dữ liệu cho phép chuẩn bị toàn bộ thế hệ mới, xác minh MAC, rồi commit OwnerPIN cùng salt-slot và các con trỏ bản ghi. Ciphertext được ghi ở vùng dự phòng bằng thao tác non-atomic, phần transaction chỉ chứa metadata và OwnerPIN. Vùng cũ được dọn sau commit hoặc lần xác thực tiếp theo.

Plaintext/scratch và khóa dẫn xuất nằm trong RAM tạm. Dữ liệu trả APDU được giữ tới lúc runtime hoàn tất truyền và được xóa ở APDU tiếp theo, logout, deselect hoặc reset. Các lệnh PIN không giữ dữ liệu đầu ra. Quy tắc truyền APDU và tính transaction của OwnerPIN được đối chiếu tài liệu Oracle. [APDU](https://docs.oracle.com/en/java/javacard/3.2/jcapi/api_classic/javacard/framework/APDU.html), [OwnerPIN](https://docs.oracle.com/en/java/javacard/3.2/jcapi/api_classic/javacard/framework/OwnerPIN.html)

## APK và yêu cầu phát hành

Admin cấu hình `PUT /projects/{id}/apk-policy` bằng package_name và certificate_sha256 được phép. Admin tạo môi trường qua `/projects/{id}/environments` và thiết bị lab qua `/environments/{id}/devices`. Serial được giới hạn dạng `emulator-N`. Đây là registry đích cho nội dung ký.

Developer upload tới `POST /artifacts?project_id=UUID`. Body là byte APK, Content-Type `application/octet-stream` hoặc `application/vnd.android.package-archive`. Giới hạn 100 MiB. Backend tính SHA-256, xác minh bằng thư viện apksig trong Android Build Tools 35.0.0 và đọc binary manifest bằng parser của cùng SDK. Kho dùng file theo digest, API cung cấp metadata và tải có phân quyền. Backend đối chiếu lại file ở các bước gửi/ký/hoàn tất.

Phạm vi APK hiện tại là single APK, một signer và versionName literal trong manifest. APK unsigned, chữ ký hỏng, certificate/package khác policy, metadata vượt giới hạn hoặc versionName dạng resource reference bị từ chối. versionCode dài được xử lý bằng long của Android và trả JSON dạng chuỗi thập phân để web giữ nguyên độ chính xác. [AOSP ApkUtils](https://android.googlesource.com/platform/tools/apksig/+/refs/heads/master/src/main/java/com/android/apksig/apk/ApkUtils.java), [apksigner](https://developer.android.com/tools/apksigner)

Các mutation phase 4 yêu cầu `Idempotency-Key`, 8–128 ký tự. Cùng user/operation/key và nội dung khác trả IDEMPOTENCY_CONFLICT.

| API backend | Điều kiện / kết quả |
|---|---|
| `POST /release-requests` | Developer tạo DRAFT, revision 1, chỉ định artifact, environment, device và approver |
| `PUT /release-requests/{id}` | Chính requester sửa DRAFT, revision phải khớp, tăng revision |
| `POST /release-requests/{id}/submit` | Đóng băng revision và chuyển PENDING_APPROVAL |
| `POST /release-requests/{id}/withdraw` | Requester rút DRAFT/PENDING, vô hiệu challenge còn chờ |
| `POST /release-requests/{id}/reject` | Approver được phân công từ chối yêu cầu PENDING, có lý do |
| `POST /release-requests/{id}/resubmit` | Xin duyệt lại khi approval cũ hết hiệu lực, tăng revision và tạo lịch sử ký mới |
| `POST /release-requests/{id}/signing-challenges` | Body revision/card_id, đúng approver, thẻ ACTIVE và đúng dự án |
| `GET /signing-challenges/{id}` | Cùng login đã tạo challenge, trả bytes và bản mô tả để hiển thị |
| `POST /signing-challenges/{id}/complete` | sign_counter dạng chuỗi + signature_hex DER, kiểm tra registry/revision/counter/file/thời hạn |
| `GET /approvals/{id}` | Trạng thái hiệu lực và toàn bộ chứng cứ đã ký |
| `GET /release-requests/{id}/approvals` | Lịch sử approval của yêu cầu |

Đích và artifact phải cùng project. Approver có membership đúng project và khác requester. Backend recheck quyền/thẻ/trạng thái trong write transaction. SigningChallenge gắn với login, hạn 5 phút. Approval có hạn 30 phút tính từ issuedAt đã ký. Backend lưu descriptorBytes, signingInputBytes, signatureDER và counter 8 byte. Một challenge hoàn tất đúng kết quả cũ trả lại cùng approval, counter đã chấp nhận phải tăng cho quyết định mới.

## Descriptor TLV v1

Encoding `tag_u16_be || length_u16_be || value`, đúng thứ tự sau, đủ trường, không trùng hoặc thêm trường. UUID là 16 byte, số là unsigned big-endian, chuỗi là UTF-8. Action RELEASE=1, ROLLBACK=2 và REVOKE_APPROVAL=3.

| Tag | Trường | Kích thước |
|---|---|---|
| 1 | domain `ReleasePass/Decision/v1` | 23 |
| 2 | schemaVersion=1 | 1 |
| 3 | action=1 | 1 |
| 4 | challengeId | 16 |
| 5 | approvalId | 16 |
| 6 | nonce | 32 |
| 7 | requestId | 16 |
| 8 | releaseId | 16 |
| 9 | revision | 4 |
| 10 | projectId | 16 |
| 11 | artifactId | 16 |
| 12 | packageName | 1–255 |
| 13 | versionName | 1–64 |
| 14 | versionCode | 8 |
| 15 | apkSha256 | 32 |
| 16 | apkSize | 8 |
| 17 | apkCertificateSha256 | 32 |
| 18 | environmentId | 16 |
| 19 | targetDeviceId | 16 |
| 20 | requesterId | 16 |
| 21 | approverId | 16 |
| 22 | cardId | 16 |
| 23 | keyVersion | 2 |
| 24 | issuedAt | 8 |
| 25 | expiresAt | 8 |

Backend ticket được ký ECDSA P-256/SHA-256 trên chính bytes sau.

```text
ASCII("ReleasePass/Challenge/v1\0") || SHA256(descriptor)
|| challengeId[16] || cardId[16] || keyVersion_u16 || challengeExpiresAt_u64
```

SIGN_DECISION INS 40 nhận `descriptorLength_u16 || descriptor || backendEnvelope`. BackendEnvelope giữ encoding `ticketLength_u16 || ticket || signatureLength_u8 || signatureDER`.

Applet kiểm tra chữ ký ticket, digest, schema, action, identities và keyVersion. Một VERIFY_PIN cấp riêng quyền auth-proof và quyền ký một quyết định. Ký mới tiêu thụ quyền quyết định. Retry cùng challenge và descriptor trả receipt/chữ ký cũ. Cùng challenge với descriptor khác bị từ chối.

Khóa ký có hạn theo chính sách backend. APDU bổ sung 0x71 ROTATE_KEY và 0x72 GET_ROTATION_PROOF cho phép tự thay khóa sau hạn ở lần xác thực PIN tiếp theo, giữ cardId/PIN/AES/profile/receipts/counter. Chi tiết ticket, hai chữ ký proof, chuyển slot atomic và khôi phục mất phản hồi ở [KEY_LIFECYCLE.md](KEY_LIFECYCLE.md).

```text
signingInput = ASCII("ReleasePass/CardSignature/v1")
             || signCounter_u64 || descriptorLength_u32 || descriptor
receipt = schema_u8(1) || descriptorLength_u16 || descriptor
          || signCounter_u64 || signatureLength_u8 || signatureDER
```

Biên nhận được mã hóa và commit cùng counter, receiptCount và con trỏ bản ghi trước khi trả response. Khi đầy 32 biên nhận trả 6A84. Counter không wrap. Applet dùng thời gian do backend ký, backend kiểm tra thời hạn theo đồng hồ máy chủ.

## Luồng app ký và khôi phục

1. Web/backend tạo yêu cầu, approver lấy signing challenge bằng login hiện tại.
2. App hiển thị metadata từ descriptor_hex, giữ bytes gốc để kiểm tra.
3. App gọi bridge `POST /decisions/sign` bằng challenge_id và PIN mới nhập. Bridge thực hiện auth-proof, gửi extended SIGN_DECISION và nộp chữ ký về backend.
4. Chỉ dùng approval có backend_accepted=true và effective=true từ backend cho bước nghiệp vụ tiếp theo.
5. Nếu bridge trả CARD_SIGNED_BACKEND_REJECTED, response có card_signed=true, receipt và backend_error. Thẻ đã lưu sự kiện ký. App đối chiếu trạng thái backend và thử `POST /decisions/complete` với receipt_index bằng cùng login.

Ký hủy duyệt, ROLLBACK và deployment đã có trong [PHASE56.md](PHASE56.md). Backend health trả deployment_enabled=true, bridge giữ false vì việc cài thuộc runner. Applet không có màn hình tin cậy, người dùng dựa vào nội dung app/bridge hiển thị.
