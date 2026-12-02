# Applet V3 hồ sơ ảnh và hạn mức ký duyệt

Ngày cập nhật: 26/11/2026. Applet V3 đã được nạp vào thẻ demo Oracle, backend/bridge/runner đã hỗ trợ luồng demo một người duyệt và hạn mức. Giao diện web/Android giữ nguyên. Các phần nghiệp vụ mở rộng chưa triển khai được nêu tại mục 10.

## 1 Bản đã xây và cách kiểm tra

Source hiện hành ở `card/src/releasepass/card`. CAP V3 candidate ở `build/card-v3/releasepass/card/javacard/card.cap`, CAP V3 vận hành ở `build/card/releasepass/card/javacard/card.cap`; ảnh hiện hành là `data/oracle-card/card.nvm`. V2 được giữ ở `data/oracle-card-pre-v3-20261126-224950`, CAP cũ trong thư mục recovery và `build/card-v2`. Source V2 ở `card/legacy-v2/src` chỉ phục vụ kiểm thử tương thích, không phải applet đang chạy. Không xóa NVM hoặc đổi CAP mà không migration có backup.

Build V3 trong PowerShell, tại `D:\JavaCard`:

```powershell
& '.\.venv\Scripts\python.exe' -E scripts/build_card.py --output-dir build/card-v3
```

Chạy test chức năng trên jCardSim, và CAP thực trên native Oracle Simulator qua SDK socket riêng:

```powershell
$env:RELEASEPASS_TEST_CARD_BUILD = 'D:\JavaCard\build\card-v3'
& '.\.venv\Scripts\python.exe' -E -m pytest tests/test_card_v3.py tests/test_card_v3_native.py tests/test_card_v3_powercut.py tests/test_card_v3_audit.py tests/test_card_v3_audit_native.py -q --basetemp=build/test-tmp/card-v3-check --junitxml=build/reports/card-v3-check.xml
```

Test tạo ảnh thẻ riêng trong thư mục test; không kết nối reader PCSC của thẻ demo đang chạy. Bộ test đóng vai trò authority để ký enrollment, grant và ACK; không có endpoint production cho phép client tự cấp lượt. Các key/PIN dùng trong test không phải API quản trị thẻ của sản phẩm. Không dùng NVM test như thẻ vận hành.

## 2 Chức năng trên thẻ

| Phần | Hành vi V3 |
| --- | --- |
| Hồ sơ | Thêm chức vụ; họ tên, mã nhân viên, email, đơn vị vẫn có; mã nhân viên bất biến sau cấp |
| Ảnh | Lưu bytes ảnh mã hóa trên thẻ, tối đa 32.000 byte, chia khối tối đa 1.000 byte; kiểm hash và commit nguyên tử |
| Nhận hạn mức | PIN mới xác thực cho thao tác, ticket ký của backend, nonce thẻ, grant sequence, số dư trước và proof ECC của thẻ |
| Sử dụng lượt | RELEASE/ROLLBACK mới trừ 1; số dư/receipt/counter commit cùng transaction, không cho số dư âm |
| Hủy duyệt | REVOKE_APPROVAL không trừ lượt, vẫn yêu cầu PIN/ticket/grant hợp lệ |
| Biên nhận | Có counter, số dư trước/sau và chữ ký; cấp lượt có owner/Admin/grant/operation, quyết định có request/revision/project/đích |
| Đổi PIN | Mã hóa lại text, ảnh, hạn mức, cached receipt và biên nhận bằng khóa mới; không thay số dư/counter/public key |
| Archive | Lô 32 receipt; ACK ký gắn count/counter/hash mới giải phóng. Hạn mức và counter được giữ nguyên |
| Chống replay | Nonce/online grant, sequence tăng cho nhận lượt, ticket quyết định gắn expected counter; retry receipt còn lưu trả kết quả cũ |
| Ràng buộc phát hành | Ký groupId, policyHash, comparisonHash, requiredApprovals cùng descriptor; grant có cờ cho phép phát hành |

Hạn mức ban đầu là **0**, không có lệnh đặt số dư tùy ý. Nhận lượt tăng counter nghiệp vụ giống ký quyết định; xác thực thông thường/đổi PIN/ảnh/archive không tăng counter đó. Mọi số nguyên nhiều byte dùng unsigned big-endian; counter/balance/grant sequence là u64, cấm tràn số.

Thẻ không phân tích APK hoặc tự so sánh hai file, không đếm hai con người trên hai thẻ, không đọc membership hay biết dự án vừa bị khóa qua Internet. Backend mới phải kiểm tra quyền, policy, grant/cancel, đủ nhóm duyệt, freeze và trạng thái dùng một lần; runner phải kiểm chứng bundle/file. Thẻ ký các mã ràng buộc do authority cấp và từ chối quyết định mới nếu cờ phát hành không bật. Một grant đã đến thẻ không trở thành thông báo thu hồi tức thời từ mạng; backend vẫn phải kiểm tra tại complete/commit.

## 3 Capability và bảng APDU

CLA `80`, P2 `00`. APDU gửi raw payload có P1 `00`; với UPDATE_PROFILE, SIGN_DECISION, PERSONALIZE và PHOTO_CHUNK dài, helper dùng Base64 P1 `01` như transport Oracle hiện có. QUOTA_CLAIM cũng dùng codec này khi envelope dài hơn 200 byte để tránh lỗi độ dài phụ thuộc transport Oracle. Backend ký bytes nhị phân sau giải mã, không ký chuỗi Base64. Payload nghiệp vụ sau giải mã tối đa 1.104 byte.

Các lệnh 30–43, 50–53, 60–65 cần PIN đã xác thực và grant online một lần INS 75/76 gắn hash đúng payload. Nhận lượt và quyết định mới còn cần lần xác thực PIN riêng. Lệnh đọc public identity/key/capability vẫn chỉ đọc như trước.

| INS | Tên | Input nhị phân | Output |
| --- | --- | --- | --- |
| `15` | Phiên bản applet | Rỗng | `03` |
| `16` | Capability V3 | Rỗng | applet=3, profileSchema=2, quota=1, photo=1; u16 photoMax=32000, u16 chunkMax=1000, u16 profileMax=640, u8 receiptCapacity=32 |
| `30` / `31` | Đọc/sửa hồ sơ | Rỗng / TLV hồ sơ | TLV / SW |
| `50` | Đọc hạn mức | Rỗng | balance8, grantSequence8, businessCounter8 |
| `51` | Challenge nhận lượt | Rỗng | nonce32, balance8, grantSequence8, businessCounter8 |
| `52` | Nhận lượt | Envelope quota ticket ký bởi authority | Receipt loại 2 |
| `53` | Đọc lại lần nhận gần nhất | SHA256 quota ticket32 | Cached receipt loại 2, kể cả sau archive |
| `60` | Metadata ảnh | Rỗng | size2, mime1, sha256=32, photoVersion4 |
| `61` | Bắt đầu upload ảnh | size2, mime1, sha256=32 | UploadId16 ngẫu nhiên |
| `62` | Ghi khối ảnh | UploadId16, index2, bytes tối đa 1000 | SW; chỉ chấp nhận tuần tự, retry khối giống hệt được |
| `63` | Commit ảnh | UploadId16 | SW; thiếu khối/sai hash giữ ảnh cũ |
| `64` | Đọc khối ảnh | index2 từ 0 | Bytes khối ảnh đã commit |
| `65` | Hủy upload | Rỗng | SW; giữ ảnh đã commit |
| `40` | Ký quyết định V3 | u16 descriptorLength, descriptor, envelope ticket V3 | Receipt loại 3 |
| `41` / `42` | Danh sách/đọc receipt | Như V2 | Một lô có thể gồm cả loại 2 và 3 |
| `43` | Archive | ACK như V2 gắn đủ bytes receipt mới | SW, không đổi balance/counter |

GET_INFO INS 10 vẫn giữ byte layout cũ và `protocol_version=1` của identity; phải đọc INS 15/16 để nhận diện applet V3. Không nhìn riêng protocol_version để kết luận applet cũ.

## 4 Hồ sơ và ảnh mã hóa

Hồ sơ TLV u16 tag/u16 length tuần tự: tag 1 schema=2, tag 2 display_name tối đa 128 byte UTF-8, tag 3 employee_code 64, tag 4 email 128, tag 5 department 128, tag 6 job_title 128; toàn bộ tối đa 640 byte. Text không chứa control character. Applet vẫn đọc/nhận profile schema 1 để cấp hồ sơ text cũ; hạn mức V3 luôn có hiệu lực và không bị bỏ qua do dùng schema hồ sơ cũ. Schema 1 không có chức vụ.

Ảnh và hạn mức dùng cùng cơ chế AES-128-CBC + AES-CMAC có IV ngẫu nhiên, khóa dẫn xuất từ PIN/salt/card secret của CardRecords. Header MAC ràng buộc type/index/generation/IV/length; không tráo khối hoặc sửa ciphertext mà vẫn đọc được. Khóa ký P-256 và khóa AES không được xuất bằng APDU.

Ảnh mime=1 JPEG hoặc 2 PNG; thẻ kiểm tra magic và hash đủ dữ liệu. Decode ảnh, kiểm tra kích thước pixel, loại metadata và chuẩn hóa ảnh phải làm ở bridge/backend mới trước khi cấp grant; thẻ không chứa bộ giải mã ảnh. Giới hạn thực tế là 32.000 byte theo capability, thấp hơn 32 KiB mục tiêu của tài liệu frontend.

Upload chưa commit dùng vùng shadow, không thay ảnh hiện hành. Reset/deselect/đổi PIN hủy phiên upload; người dùng gửi lại từ đầu, ảnh cũ vẫn hợp lệ. Các mutation khác có thể dọn vùng shadow; bridge cần khóa luồng upload, không xen ký/archive/cập nhật hồ sơ. Ảnh mới chỉ nhìn thấy sau khi hash đúng và pointer metadata/pages được commit cùng transaction. Đổi PIN mã hóa lại toàn bộ các page đã commit, kể cả khi đang có receipt/hạn mức.

## 5 Ticket nhận hạn mức và receipt

Envelope dùng format hiện có: u16 ticketLength, ticket, u8 signatureLength, chữ ký ECDSA-SHA256 của authority. Ticket là domain `RP/QUOTA-GRANT/v1\0` nối các trường sau:

| Offset sau domain | Trường | Byte |
| --- | --- | --- |
| 0 | grantId | 16 |
| 16 | cardId | 16 |
| 32 | ownerId | 16 |
| 48 | keyVersion | 2 |
| 50 | grantSequence | 8 |
| 58 | amount | 8 |
| 66 | expectedBalance | 8 |
| 74 | nonce thẻ từ INS 51 | 32 |
| 106 | issuedAt | 8 |
| 114 | expiresAt | 8 |
| 122 | adminId | 16 |
| 138 | operationId | 16 |

Thẻ đối chiếu chủ/thẻ/key, nonce, số dư và sequence đúng kế tiếp; amount phải dương, cộng không tràn u64. Thời gian đối chiếu với mốc server ký mới nhất nhận ở grant 76, không có đồng hồ thời gian thực độc lập. ID Admin là khẳng định được authority ký; backend phải xác thực Admin trước khi phát ticket, không để client tự khai quyền.

Receipt loại 2: byte `02`, u16 ticketLength, ticket, counter8, balanceBefore8, balanceAfter8, u8 signatureLength, signature. Thẻ ký:

```text
RP/QUOTA-RECEIPT/v1\0 || ticket || counter8 || balanceBefore8 || balanceAfter8
```

Thẻ lưu bản receipt nhận gần nhất trong record quota mã hóa, nên mất HTTP/response hoặc archive vẫn có thể lấy lại bằng hash ticket. Replay ticket cũ sau lần nhận khác bị chặn bởi nonce/sequence; backend phải duy trì grantId/operationId duy nhất và không phát lại một grant đã nhận với sequence mới. Thẻ không giữ một danh sách grantId vô hạn.

## 6 Quyết định V3 và hạn mức

Descriptor có các field hiện hành của release/rollback/revoke, domain `ReleasePass/Decision/v2`, schema=2; cuối các tag theo action thêm groupId16, policyHash32, comparisonHash32, requiredApprovals1 (1 hoặc 2). Cả bốn trường đều bắt buộc; group/hash không được toàn zero. Tổng descriptor tối đa 900 byte. Mỗi thẻ chỉ ký phần quyết định của chính owner; backend phải kiểm tra hai owner khác nhau và cùng commitment để đủ quorum.

Ticket ký authority dùng domain `RP/DECISION-TICKET/v3\0` rồi descriptorHash32, challengeId16, cardId16, keyVersion2, expectedCounter8, issuedAt8, expiresAt8. Counter phải đúng trạng thái trước thao tác; không phát ticket song song cho nhiều quyết định trên cùng counter rồi tự retry bằng ticket khác. Grant INS 76 có flags bit 0 active thẻ, bit 1 active owner/Approver, bit 2 PIN policy hợp lệ; V3 thêm bit 3 cho phép RELEASE/ROLLBACK. REVOKE không yêu cầu bit 3 nhưng vẫn cần ba bit đầu.

Receipt loại 3: byte `03`, u16 descriptorLength, descriptor, counter8, balanceBefore8, balanceAfter8, u8 signatureLength, signature. Thẻ ký:

```text
RP/DECISION-QUOTA/v3\0 || counter8 || balanceBefore8 || balanceAfter8 || u32 descriptorLength || descriptor
```

RELEASE/ROLLBACK trừ 1; REVOKE giữ số dư. Cùng challenge/descriptor còn trong lô trả receipt gốc, không ký/trừ lại. Nếu đã archive thì ticket expectedCounter cũ không còn dùng được; khôi phục bằng receipt đã lưu bên authority, không tạo ticket counter mới để ký lại một ý định đã có kết quả. Signature/counter/quota cùng commit; lỗi trước commit giữ trạng thái cũ, lỗi sau commit lấy lại receipt để đối soát, không tự hoàn lượt.

## 7 Mã lỗi và tích hợp tiếp theo

| SW | Ý nghĩa chính |
| --- | --- |
| `9000` | Thành công |
| `63Cx` | PIN sai, x lượt còn lại |
| `6983` | Thẻ khóa PIN |
| `6984` | Thẻ đã latch thu hồi |
| `6982` | Thiếu PIN/grant, ticket/chữ ký/nonce/quyền không hợp lệ |
| `6985` | Counter/sequence/số dư kỳ vọng không khớp, ciphertext lỗi hoặc trạng thái upload không phù hợp |
| `6A85` | Không đủ hạn mức cho quyết định mới |
| `6A84` | Lô receipt đầy, cần archive hợp lệ |
| `6A80` / `6700` | Schema/dữ liệu hoặc độ dài sai |
| `6A82` | Không có record/ảnh/cached receipt được yêu cầu |

Python `releasepass/card_v3.py` cung cấp codec và bytes ký; `receipt()` chỉ parse, **phải gọi verify với public key lịch sử đúng keyVersion** trước khi tin dữ liệu. `sign_counter`, amount/balance/sequence đưa lên JSON bằng chuỗi số nguyên để tránh mất chính xác trong web.

Backend ledger/grant/claim/reconcile, bridge capability/photo/quota và runner kiểm chữ ký V3 đã được tích hợp theo mục 10. Quorum hai người, compare permission APK và freeze project chưa triển khai trong đợt nâng demo này. Mọi lần migration tiếp theo vẫn cần backup nhất quán DB + NVM + CAP + khóa/config; không tự copy số dư hoặc ghép NVM khác phiên bản.

Counter và MAC không ngăn được người có quyền máy chủ khôi phục nguyên snapshot NVM cũ còn hợp lệ. Backend mới phải đối soát với ledger/counter đã ghi và chặn thẻ lệch mốc khi restore; không coi simulator trên máy cá nhân là phần cứng chống sao chép/rollback.

## 8 Bằng chứng kiểm thử

Kết quả sau rà soát ngày 26/11/2026: **51 test qua, không có test bị bỏ qua**. Gồm 38 test trên jCardSim và 13 test native Oracle. Có 10 ca cắt tiến trình trước/sau commit nhận lượt, dùng lượt, ảnh, PIN và lần đổi khóa thứ hai; một test gửi 200 APDU đã có grant nhưng cố ý sai cấu trúc. Kiểm tra cả hồ sơ/descriptor lớn, ảnh 32.000 byte, đầy 32 receipt cùng 32 page ảnh khi đổi PIN, archive và ký tiếp lần 33.

Báo cáo tổng hợp và fingerprint CAP/source: [card-v3-summary.json](../build/reports/card-v3-summary.json). Các kết quả sau rà soát: [hồi quy logic](../build/reports/card-v3-audit.xml), [APDU sai cấu trúc](../build/reports/card-v3-fuzz.xml), [native và mất điện](../build/reports/card-v3-reviewed-native.xml), [đổi khóa lần hai và phản hồi ngắn](../build/reports/card-v3-audit-native.xml), [đầy cả hai vùng dữ liệu](../build/reports/card-v3-full-banks.xml). Các bộ này kiểm tra phần thẻ; không chứng minh E2E web/app V3 hoặc tích hợp PCSC V3 đã hoàn thành.

## 9 Luồng logic đã rà soát và các lỗi đã sửa

Luồng nghiệp vụ trên thẻ:

1. SELECT, đọc capability/identity, xác thực PIN; sai PIN giảm lượt và khóa sau 3 lần. Deselect/reset/đổi PIN kết thúc phiên và xóa khóa dẫn xuất trong RAM.
2. Trước thao tác được bảo vệ, authority ký grant gắn nonce mới của thẻ, owner/CardId/keyVersion, INS và hash đúng payload. Thẻ kiểm chữ ký, trạng thái và policy flags; grant chỉ dùng một lần.
3. Nhận lượt: lấy challenge 51, authority ký quota ticket, thẻ đối chiếu nonce/sequence/số dư/định danh/hạn, tạo receipt ECC. Ký quyết định: kiểm descriptor/context/ticket/counter và PIN riêng, xác định trừ 1 hay hủy miễn phí.
4. Chuẩn bị dữ liệu vào vùng shadow, kiểm tra đủ độ dài phản hồi APDU trước commit. Số dư, counter và receipt chỉ đổi cùng transaction; nhận lại một kết quả đã có không cộng/trừ thêm.
5. Trả receipt để authority xác minh/đối soát. Khi đầy lô, ACK ký gắn đủ bằng chứng mới cho archive; counter và hạn mức không reset. Đổi PIN rekey tất cả vùng hiện hành; đổi khóa ký không thay PIN/AES/số dư/ảnh.

Các lỗi phát hiện và sửa:

| Lỗi | Hành vi cũ và bản sửa |
| --- | --- |
| Proof đổi khóa bị ghi đè sớm | Lần đổi khóa thứ hai bị cắt trước commit có thể để proof mới đi cùng khóa cũ. Đã dùng hai vùng proof và commit cùng key/version/pointer/length; retry chỉ trả proof ứng với khóa đã commit |
| Kiểm tra Le sau khi đổi trạng thái | Lệnh nhận/ký có thể trả lỗi 6700 nhưng đã cộng/trừ lượt; enrollment/rotation/upload cũng thiếu kiểm tra sớm. Đã chuẩn bị và kiểm tra kích thước phản hồi thực tế trước khi công bố thay đổi |
| Lệnh không nhận body bỏ qua dữ liệu thừa | Đã đọc/kiểm tra input thống nhất, từ chối payload trên lệnh chỉ đọc không nhận body và đưa khâu nhận dữ liệu vào vùng cleanup khi lỗi |

Đã bổ sung kiểm tra giới hạn bộ đệm trước giải mã record và độ dài envelope trước khi đọc signature. Kết quả test trước sửa được giữ trong báo cáo audit để đối chiếu; chúng là bằng chứng tái hiện lỗi, không phải kết quả nghiệm thu cuối.

Phần applet đã đủ các nghiệp vụ thẻ ở mục 2 trong phạm vi đã kiểm thử. Bản vá đã được nạp thay thẻ demo V2 theo migration có backup. Quyền theo project, trạng thái online và quyền cài một lần tiếp tục được backend/runner kiểm tra. Quorum hai người, so sánh permission APK và freeze còn là yêu cầu cần phát triển.

## 10 Tích hợp demo V3 đang chạy

`scripts/upgrade_card_v3.py` đã sao lưu D/E, giữ nguyên ảnh/CAP V2, archive biên nhận cũ, cấp CardId/key mới và giữ PIN/hồ sơ. Public key và lịch sử thẻ cũ vẫn ở registry. Số dư V3 ban đầu bằng 0; Admin tạo khoản cấp 100 lượt, owner nhận bằng PIN/ECC; không có bước ghi thẳng số dư vào thẻ. Sau nghiệm thu 4 quyết định mới, số dư còn 96; ký hủy không mất thêm lượt.

Ba bảng PostgreSQL mới `card_quota_states`, `card_quota_grants`, `card_quota_transactions` có state/details/receipt mã hóa AES-256-GCM trước khi ghi. Backend duy trì chuỗi counter/số dư, verify bằng public key lịch sử và từ chối thiếu mốc thay vì tin số dư client gửi. Receipt được đối soát độc lập trước khi hoàn tất approval, nên backend từ chối quyền cài vẫn có thể giữ bằng chứng lượt đã dùng.

API backend đã có:

- `GET /cards/{card_id}/quota`, `POST /cards/{card_id}/quota-grants` có Idempotency-Key, `GET /cards/{card_id}/quota-grants`.
- `POST /quota-grants/{grant_id}/claim-challenges`, `POST /cards/{card_id}/quota-receipts`, `GET /cards/{card_id}/quota-transactions` với offset/limit.
- `POST /signing-challenges/{challenge_id}/card-ticket` làm mới ticket theo checkpoint đã đối soát; trả receipt đã có nếu operation từng được ghi, không ký/trừ lại.
- `/signing-challenges/{id}/complete` nhận thêm `receipt_hex` bắt buộc với V3; kiểm descriptor/counter/chữ ký trùng receipt. V2 vẫn dùng payload cũ.

API bridge đã có:

- `GET /capabilities`, `GET /quota`, `POST /quota/reconcile`, `POST /quota/claim` body `{grant_id,pin}`.
- `POST /profile/photo` body `{mime_type,image_base64}` tối đa 32.000 byte sau giải mã; bridge tự chia khối/commit. `GET /profile/photo` trả ảnh base64 sau PIN. API này khác proposal upload-session trong tài liệu frontend; frontend phải dùng OpenAPI hiện hành khi tích hợp demo.
- `/profile` và `/profile/sync` hỗ trợ job_title. Ảnh hiện lưu trên thẻ; chưa đồng bộ ảnh vào backend. Bridge chỉ kiểm magic/size/hash; bước chuẩn hóa pixel/metadata của sản phẩm vẫn cần bổ sung.
- `/receipts` giữ mảng `receipts` cho quyết định có descriptor để tương thích UI cũ, thêm mảng `grant_receipts` cho khoản cấp; `total`/storage_count là tổng số ô vật lý. Index vẫn là vị trí thật, không đánh lại số sau lọc.

Backend hiện ràng buộc group/policy/context vào chữ ký V3 với `required_approvals=1`; hash context không phải kết quả phân tích quyền APK. Runner xác minh signing input V3, quan hệ số dư trước/sau và chặn bundle cần hai người khi chưa có triển khai quorum. Không thể coi bản demo này đã hoàn tất bốn tính năng mở rộng trong tài liệu web/app.

Khởi chạy giao diện bằng các launcher hiện có. Với máy khác, SDK/JDK/driver/PostgreSQL và các secret dev cần khởi tạo riêng theo tài liệu setup; repo không chứa NVM, database, PIN, private key hoặc bộ Oracle tải sẵn. Kiểm thử V2 cần build riêng:

```powershell
& '.\.venv\Scripts\python.exe' -E scripts/build_card.py --source-dir card/legacy-v2/src --output-dir build/card-v2
```

Nghiệm thu native giữ nguyên PIN/hồ sơ:

```powershell
& '.\.venv\Scripts\python.exe' -E scripts/phase36_acceptance.py --serial emulator-5554 --keep-card-settings
```

Lệnh nghiệm thu có cài fixture v1/v2, rollback và ký hủy, nên tiêu thụ 4 lượt và tạo lịch sử thật. Báo cáo local: `build/reports/card-v3-upgrade.json`, `phase36-live.json`, `v3-integration.xml`, `v3-integration-postgres.xml`, `v3-backup-postgres.xml`. Xem [tóm tắt nghiệm thu bàn giao](validation/V3_VALIDATION.md).

## 11 Bộ nhớ bền và kiểm tra kết nối lại

Java Card mặc định tạo object/array thường trong bộ nhớ persistent. Trên thẻ vật lý đây là bộ nhớ không mất dữ liệu khi mất điện (EEPROM/Flash tùy phần cứng); trên Oracle Simulator là bộ nhớ được lưu trong `D:\JavaCard\data\oracle-card\card.nvm`. Không cần API ghi EEPROM riêng cho từng mảng `new byte[]`. Đây là mô phỏng NVM, không phải chip EEPROM vật lý trên laptop. Xem [quy định của Oracle về persistent và transient memory](https://docs.oracle.com/en/java/javacard/3.1/jc_api_srvc/api_classic/javacard/framework/JCSystem.html).

| Dữ liệu | Nơi lưu | Khi ngắt kết nối/reset |
| --- | --- | --- |
| Hồ sơ, ảnh đã commit, hạn mức, biên nhận | Các bank persistent mã hóa trong `CardRecords` | Giữ nguyên |
| CardId/owner/keyVersion, khóa ECC, PIN và số lượt thử, counter, trạng thái thu hồi đã nhận | Object/field persistent | Giữ nguyên |
| Khóa AES dẫn xuất đang dùng, PIN session, nonce/grant tạm, scratch và bản giải mã tạm `state` | Transient RAM, xóa khi deselect/reset | Xóa; cần xác thực PIN lại |
| Tiến độ upload ảnh chưa commit | Transient RAM; dữ liệu shadow chưa được công bố | Hủy phiên; ảnh cũ đã commit vẫn còn |

`state` trong `CardRecords` chỉ là bản làm việc đã giải mã. Số dư và sequence gốc nằm trong record quota được mã hóa ở `aux0`/`aux1`, không phụ thuộc việc giữ `state` trong RAM. Khi thay dữ liệu, applet ghi bank shadow rồi commit con trỏ/counter/trạng thái cùng transaction; không giữ transaction lớn cho toàn bộ ảnh.

Kiểm tra ngày 27/11/2026: chạy lại 13 test native Oracle, tất cả qua, gồm 10 ca dừng tiến trình trước/sau commit và các ca đổi PIN với đầy receipt/ảnh. Ảnh 32.000 byte được kiểm trên NVM test riêng. Trên thẻ demo thật, `scripts/check_demo_restart.py` đọc trực tiếp qua PCSC/bridge trước và sau khi thay tiến trình Oracle: hồ sơ, public key, 6 receipt, counter 6, số dư 96 và sequence 1 đều khớp; chứng minh sở hữu private key sau restart cũng hợp lệ. Thẻ demo chưa có ảnh, nên bằng chứng lưu ảnh nằm trong các test native riêng. Báo cáo local: `build/reports/eeprom-review-native.xml` và `build/reports/oracle-demo-restart.json`.

Bộ hồi quy logic cũng được chạy lại cùng ngày: 38 test qua, không bỏ qua test nào; tổng lần rà soát này là 51 test qua (38 logic + 13 native). Có một cảnh báo thư viện về Starlette/httpx, không phải lỗi applet. Báo cáo logic: `build/reports/eeprom-review-logic.xml`. Bộ test có kiểm tra giải mã AES/CMAC độc lập với applet và từ chối ciphertext bị sửa.

Để giữ dữ liệu, chạy lại cùng ảnh NVM bằng launcher hiện có; không xóa ảnh hoặc cài lại applet để mô phỏng rút/cắm thẻ. Cài mới/migration là luồng riêng có backup. Các vùng dữ liệu nhạy cảm được mã hóa; mã chương trình applet/CAP không được mã hóa toàn bộ, và simulator không có khả năng chống trích xuất như phần cứng thẻ thật.
