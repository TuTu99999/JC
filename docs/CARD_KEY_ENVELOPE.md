# Thẻ cấp mới — model4

CAP `build/card-owner-recovery` dùng PIN+salt/PBKDF2 bọc K ngẫu nhiên, với recovery envelope phụ thuộc S giữ tại backend. S được vận chuyển qua RSA-OAEP-SHA256 vào RAM thẻ, HKDF tạo R; không dùng bí mật nội bộ thẻ để mở recovery envelope. Thẻ cũ giữ nguyên. Quy trình và kiểm thử: [OWNER_PIN_RECOVERY.md](../management-web-ReleasePass/docs/OWNER_PIN_RECOVERY.md).

---

# Cập nhật mô hình khóa hiện hành

CAP mới: `build/card-envelope-pin-salt`, capabilities key_model=3 (`PIN_SALT_WRAPPED_RANDOM_AES`). K và khóa CMAC bản ghi sinh ngẫu nhiên trên thẻ. PBKDF2-HMAC-SHA256(PIN, salt16, 10000) tạo 32 byte: hai nửa dành cho mã hóa và CMAC của gói bọc. Bí mật riêng không tham gia dẫn xuất KEK; vẫn tồn tại độc lập để bảo vệ đường khôi phục và lịch sử PIN.

K đã bọc nằm trong EEPROM/NVM; khóa dạng rõ chỉ ở transient RAM. Đổi PIN thay salt và gói bọc, giữ ciphertext hồ sơ/ảnh/hạn mức/biên nhận. Recovery yêu cầu ticket Admin được thẻ xác minh, không xuất K hay khóa ECDSA riêng. Khóa công khai lưu trên thẻ và DB.

Theo lựa chọn cuối của chủ dự án, chỉ áp dụng cho thẻ mới. Thẻ cũ approver/tutu được giữ nguyên, không thay thế; chúng không hỗ trợ recovery và chủ thẻ quên PIN. Giữ ảnh cũ cùng backup đã đối chiếu; muốn cấp lại phải phân biệt hồ sơ đã đồng bộ trên DB với dữ liệu chưa đọc được trên thẻ. Không có nâng cấp tại chỗ giữ mọi khóa.

---

# Khóa dữ liệu ngẫu nhiên và KEK từ PIN

Áp dụng cho CAP `build/card-envelope/releasepass/card/javacard/card.cap` và các thẻ mới được cấp bằng CAP này. Thẻ đã cấp có CAP/NVM được ghim riêng, vẫn dùng mô hình cũ; không tự cài lại CAP, đổi Card ID hoặc tạo lại cặp ECDSA để nâng cấp. NVM cũ không tương thích trực tiếp với layout mới. Việc chuyển thẻ cũ cần quy trình thay/nâng cấp thẻ riêng có đối soát hồ sơ, ảnh, biên nhận và registry; không được tuyên bố tất cả thẻ đang dùng đã chuyển mô hình.

## Khóa và nơi lưu

- K AES-128 mã hóa dữ liệu và một khóa AES-128 độc lập kiểm tra CMAC được tạo ngẫu nhiên trong applet bằng RandomData, mỗi thẻ một bộ. Không lấy khóa dữ liệu trực tiếp từ PIN nữa.
- PBKDF2-HMAC-SHA256 (10.000 vòng theo cấu hình hiện tại) dùng PIN và salt16 byte. Kết quả được trộn bằng HMAC với bí mật32 byte của thẻ và hai domain `RP/PIN-KEK-ENC/v1`/`RP/PIN-KEK-MAC/v1` để có khóa bọc và khóa xác thực riêng. Tham số này là cấu hình lab đã kiểm thử, không phải khuyến nghị bảo mật sản xuất cho PIN6 số.
- EEPROM giữ hai slot envelope: IV16 + ciphertext32 (K và khóa CMAC dữ liệu) + AES-CMAC16. CBC và encrypt-then-MAC kiểm tra tag trước khi mở khóa. Salt và bí mật riêng của thẻ ở EEPROM; KEK và K dạng rõ chỉ nằm trong vùng làm việc transient và AESKey TYPE_AES_TRANSIENT_DESELECT.
- Public key ECDSA nằm trong KeyPair trên thẻ và CardKey trong PostgreSQL. Private key của cặp ECDSA là đối tượng khóa bền vững trên thẻ, không có APDU xuất private key. K/KEK không đi ra backend hoặc React.
- Applet xóa khóa và buffer tạm khi logout, deselect, xác thực lỗi, sau thay/khôi phục PIN. Khi select lại cũng chủ động xóa phiên; reset áp dụng quy tắc transient của Java Card. NVM simulator cần được bảo vệ vì không có lớp bảo vệ vật lý như thẻ thật.

## Đổi và khôi phục PIN

- Đổi PIN: xác thực PIN cũ, sinh salt mới, dẫn xuất KEK mới và bọc lại cùng bộ khóa dữ liệu. Không đổi ciphertext của hồ sơ, ảnh, hạn mức hay biên nhận. Commit OwnerPIN và con trỏ slot envelope trong cùng giao dịch JCRE.
- Quên PIN/khóa PIN: đường recovery giữ nguyên cơ chế authorization có chữ ký hệ thống, nonce, Card ID, phiên và generation. Chỉ sau khi vé được kiểm tra hợp lệ, applet mở recovery capsule nội bộ để lấy lại cùng K, rồi bọc bằng KEK của PIN mới. Không gửi K lên backend.
- Có hai bản capsule khôi phục được bọc bằng các khóa riêng dẫn xuất từ bí mật thẻ với domain recovery khác domain KEK. Không dùng quyền đăng nhập Admin đơn thuần để đọc K hoặc bỏ qua việc thẻ kiểm tra vé.

## Tương thích và nhận diện

- Protocol applet vẫn là V3; GET_CAPABILITIES thêm byte12=2. Crypto profile GET_STORAGE_INFO[0]=2. Bridge nhận phản hồi capabilities11/12 byte cũ và13 byte mới, trả data_key_model=PIN_WRAPPED_RANDOM_AES cho thẻ mới, PIN_DERIVED_AES cho thẻ cũ.
- CardSlots ưu tiên CAP card-envelope khi tạo ảnh thẻ mới; bản CAP trong mỗi ảnh đã cấp không bị ghi đè. Giữ quy tắc cổng19001 tăng dần.
- StdioCard có công cụ reflection để kiểm thử jCardSim (DUMP/KEY_STATE/TAMPER_CAPSULE). Đây là host test, không nằm trong CAP và không tạo APDU xuất khóa cho ứng dụng.

## Bằng chứng kiểm thử

- 25 test jCardSim đạt: mở capsule độc lập bằng thư viện chuẩn, K giữ nguyên qua đổi PIN; ciphertext các bản ghi không đổi; salt/envelope thay đổi; lỗi CMAC từ chối và xóa khóa; logout/reselect không giữ khóa đã mở.
- 19 test native/integration đạt: PIN recovery, restart, hồ sơ/ảnh/hạn mức/biên nhận và ECDSA giữ nguyên, hai thẻ/cổng đồng thời và frame; thêm bộ16 test CardSlots đạt sau bổ sung kiểm tra chọn CAP mới/không ghi đè CAP cũ.
- 4 test ngắt nguồn Oracle trước/sau commit đổi PIN và recovery đạt: sau restart chỉ PIN đúng theo điểm commit được dùng, dữ liệu và public key giữ nguyên.
- Log: build/card-envelope-unit-final.log, build/card-envelope-powercut-tests.log, management-web-ReleasePass/.runtime/envelope-native-acceptance.log.
