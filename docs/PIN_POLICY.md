# Chính sách đổi PIN theo chu kỳ

Mặc định người dùng cần đổi PIN sau 180 ngày, tương đương khoảng 6 tháng. Admin chỉnh chu kỳ từ 1 đến 365 ngày cho từng thẻ khi cấp thẻ hoặc qua web demo. Hệ thống cảnh báo trước 14 ngày, đến hạn yêu cầu chọn PIN mới để tiếp tục dùng chức năng bảo vệ.

Đây là chính sách quản trị theo yêu cầu của đồ án. Thời hạn được tính bằng số ngày, mốc khởi đầu là lúc cấp thẻ hoặc lúc backend xác minh một lần đổi PIN mới từ applet.

## Thao tác trên demo

Mở `scripts/open_lab.py`. Phía đầu trang có dòng hạn đổi PIN và phần **Admin chỉnh chu kỳ đổi PIN**. Chọn số ngày rồi bấm **Lưu chu kỳ đổi PIN**. Admin chỉ đặt chu kỳ. Chủ thẻ tự chọn và nhập PIN mới trong phần **Đổi PIN và mã hóa lại dữ liệu**.

Khi đến hạn, bấm xác thực PIN sẽ hiện yêu cầu đổi PIN và mở form. Điền PIN cũ ở ô PIN phía trên, nhập PIN mới hai lần rồi bấm **Đổi PIN**. Sau thành công, kết nối lại và xác thực bằng PIN mới. Hạn mới được tính theo chu kỳ đã cấu hình.

Rút ngắn chu kỳ có thể làm PIN hiện tại đến hạn sớm. Tăng chu kỳ áp dụng đầy đủ từ lần đổi PIN kế tiếp và giữ hạn đã ghi của PIN hiện tại. PIN đã đến hạn cần được đổi trước khi tiếp tục ký hoặc cài mới.

Applet từ chối cả hai trường hợp sau bằng `PIN_REUSED`, status word `6A89`.

- PIN mới bằng PIN đang dùng.
- PIN mới bằng PIN của lần đổi gần nhất. Ví dụ A → B → A bị từ chối. Chủ thẻ cần chọn C khi đang dùng B.

Lịch sử này được kiểm tra ngay trong applet bằng HMAC-SHA-256 với bí mật riêng của thẻ và domain `ReleasePass/PINHistory/v1`. Thẻ lưu fingerprint của PIN trước. Bộ đếm đổi PIN tăng cùng transaction với OwnerPIN, chuyển ngân hàng dữ liệu AES và fingerprint lịch sử. Đổi thành công sẽ mã hóa lại hồ sơ và toàn bộ biên nhận.

## Hiệu lực và API

Backend dùng thời gian server. Card trả thêm `pin_validity_days`, `pin_changed_at`, `pin_expires_at`, `pin_generation`, `pin_status`, `pin_change_required`, `pin_warning`, `pin_days_remaining`.

| API | Vai trò và tác dụng |
|---|---|
| POST /cards/enrollments | Admin chọn pin_validity_days, mặc định 180 |
| POST /cards/{id}/pin-policy | Admin đặt chu kỳ 1–365 ngày, có audit |
| GET /cards/pin-notices | Chủ thẻ xem cảnh báo của mình, Admin xem mọi thẻ |
| POST bridge /verify-pin | Xác thực trên thẻ, đồng bộ bộ đếm đổi PIN. Khi đến hạn trả verified=false, pin_verified=true, pin_change_required=true |
| POST bridge /change-pin | Kiểm tra PIN cũ, kiểm tra lịch sử trên thẻ, tái mã hóa, xác minh proof đổi PIN rồi kết thúc phiên |

Khi PIN hết hạn, backend vô hiệu phiên/challenge đang chờ, thu hồi approval ISSUED và hủy job PREPARED. Challenge/auth completion/signing/prepare/commit đều kiểm tra lại hạn. Job đã STARTED hoặc UNKNOWN vẫn có thể báo cáo và đối soát. Đổi PIN sau hạn tạo kỳ mới, còn approval cũ đã bị vô hiệu giữ nguyên trạng thái.

Luồng xác thực đặc biệt vẫn cho chủ thẻ nhập PIN cũ để đổi. Xác thực PIN đúng lúc đã đến hạn chỉ mở khả năng đổi PIN. Chức năng đọc/sửa hồ sơ, ký duyệt và cài mới cần phiên hợp lệ sau đổi PIN. Khi đồng thời đến hạn khóa ký, bridge thực hiện rollover khóa trước, rồi yêu cầu chủ thẻ đổi PIN.

## Bằng chứng đổi PIN

Backend chỉ nhận chữ ký và bộ đếm thay đổi PIN. PIN cũ/mới được chuyển tới bridge cục bộ và applet.

1. Backend tạo PIN-state challenge có nonce, userId, cardId, thời hạn và login digest. Ticket có chữ ký backend, domain `RP/PIN-STATE/v1\0`.
2. Sau VERIFY_PIN, applet nhận ticket bằng APDU `0x74`, kiểm tra binding và ký domain `RP/PIN-STATE-PROOF/v1\0` + ticket + pinGeneration[4].
3. Backend kiểm tra chữ ký với public key đúng phiên bản, chủ thẻ, login, thời hạn và bộ đếm. Chỉ pinGeneration tăng mới cập nhật pin_changed_at và kỳ mới. Proof cùng bộ đếm hoặc retry cùng proof giữ nguyên hạn đã ghi.
4. Khi mất phản hồi sau khi thẻ đổi PIN, kết nối lại và dùng PIN mới để đồng bộ bằng một challenge mới. Backend nhận bộ đếm tăng và hoàn tất kỳ mới. PIN cũ tiếp tục chịu cơ chế giới hạn số lần sai của OwnerPIN.

APDU `0x14` đọc bộ đếm công khai 4 byte, phục vụ kiểm tra phiên bản tích hợp. APDU `0x22` giữ encoding cũ PIN-length/PIN/PIN-length/PIN. Hai APDU mới cần CAP tương thích. Các bản ghi cũ trong database được thêm hạn từ issued_at + 180 ngày. Migration giữ nguyên hạn đã lưu ở các lần mở database tiếp theo.

## Kiểm thử và nâng bản demo

`tests/test_pin_policy.py` kiểm tra quyền Admin, giới hạn chu kỳ, cảnh báo theo chủ thẻ, PIN trùng, A → B → A, reset, expiry tại auth/sign/prepare/commit, proof giả/replay và đổi PIN khi đã quá hạn. Luồng bridge có Oracle thật với NVM riêng, lưu hồ sơ/biên nhận qua restart và khôi phục khi mất phản hồi sau đổi PIN. Các fault test đổi PIN trước đây tiếp tục chạy với transaction có fingerprint và pinGeneration mới.

CAP bổ sung bộ đếm và fingerprint lịch sử, nên cần nâng ảnh thẻ lab một lần. Trước nâng phải lưu NVM, CAP/source, database, journal, artifacts, hồ sơ và biên nhận của ảnh cũ. Hồ sơ có thể cấp lại vào ảnh mới, chữ ký/biên nhận lịch sử tiếp tục kiểm chứng bằng thẻ và public key được lưu. PIN demo có thể giữ khi cấp ảnh mới. Các lần đổi PIN về sau diễn ra trên cùng thẻ.

Trên máy demo, ảnh trước nâng được giữ tại `data/oracle-card-pre-pin-policy-20261108`. Bản sao nhất quán CAP/source/DB/NVM/hồ sơ và 12 biên nhận được lưu tại `backups/pin-policy-20261108-160332`. Ảnh schema mới đã được cấp với cùng PIN demo và hồ sơ khôi phục từ bản xuất cũ. Biên nhận đã ký của thẻ cũ nằm trong ảnh và bản xuất lịch sử của thẻ đó.
