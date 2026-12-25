# Nghiệm thu backend ReleasePass

Các ca HTTP dùng FastAPI TestClient và PostgreSQL 16. Test fixtures tạo schema riêng, chạy Alembic và dọn schema khi kết thúc. Hai simulator sử dụng HTTP khi chạy bài E2E.

| Ca nghiệm thu | Test hoặc kiểm tra | Trạng thái |
| --- | --- | --- |
| Đăng nhập sai, rate limit, token hết hạn, logout, disable và bảo vệ Admin hiện tại | `test_login_rate_limit`, `test_expired_session_and_logout`, `test_admin_user_state_and_session_revocation` | Pass |
| Đọc dự án theo membership, Admin vẫn cần role nghiệp vụ | `test_project_permissions`, `test_inventory_http`, `test_challenge_is_session_bound_and_signature_checked` | Pass |
| Upload APK thật, raw bytes, giới hạn, signer/policy sai, cùng hash, APK bị sửa | `test_inventory_http` | Pass |
| Tự duyệt, approver sai, quyền sửa, trạng thái, revision và retry tạo yêu cầu | `test_request_permissions_revision_and_replay` | Pass |
| Bản nền rollback và chênh lệch quyền Android giữa hai APK mẫu | `test_comparison_uses_installed_baseline_for_release_and_rollback` | Pass |
| Enrollment đúng Admin, proof sai, Auditor không đọc thẻ, receipt giả, PIN giữ counter | `test_card_enrollment_access_archive_and_pin` | Pass |
| Challenge khác phiên, hết hạn, chữ ký/hash sai, counter cũ, hoàn tất hai lần | `test_challenge_is_session_bound_and_signature_checked` | Pass |
| Thẻ revoked, khóa hết hạn, PIN hết hạn | `test_card_state_blocks_challenge` | Pass |
| APK bản sao sai hash, chữ ký độc lập với hash APK, bản sao không cấp quyền cài | `test_challenge_is_session_bound_and_signature_checked` | Pass |
| Sai Operator hoặc runner, hai job cùng approval, replay commit/report, UNKNOWN và lịch sử CSV | `test_runner_commit_consumes_approval_once_and_checks_ownership` | Pass |
| Duyệt đôi 0/2 → 2/2, trùng người, bypass payload v1, freeze tranh commit, unfreeze | `test_two_distinct_approvals_and_freeze_commit_race` | Pass |
| Grant sai chủ/sai thẻ, hết hạn, hủy, receipt đến muộn, counter đã dùng, retry không cộng hai lần | `test_grant_claim_replay_and_reconciliation` | Pass |
| Receipt ký từ phiên đã hết hạn có thể đối soát mà không cấp approval | `test_reconcile_late_spend_without_granting_an_approval` | Pass |
| Hai lần ký với một lượt, ledger chỉ ghi một lần, project không thấy số dư | `test_concurrent_signs_cannot_spend_the_same_quota` | Pass |
| Ảnh lỗi/quá lớn, xóa metadata, mã hóa và quyền đọc | `test_photo_is_normalized_encrypted_and_private` | Pass |
| Chặn ký lần 33 đến khi archive, giữ số dư và counter | `test_archive_opens_slot_33_without_changing_quota_or_counter` | Pass |
| Bảo trì, lỗi có correlation ID, audit mã hóa và idempotency có transaction | `test_foundation.py` | Pass |
| Mọi route nghiệp vụ cần xác thực, các mutation K công bố header, commit dùng hai credential | `test_all_backend_routes_require_authentication`, `test_required_mutations_publish_idempotency_header` | Pass |
| Giao dịch mới bị chặn sau restore cho đến xác nhận Admin | `test_restore_reconciliation_blocks_signing_until_admin_confirms` | Pass |
| Upload → nhận quota → ký → prepare → runner commit/report → lịch sử đúng SHA-256 | `scripts/e2e_happy_path.py` | Pass với simulator |
| Tạo dump PostgreSQL và APK/hash manifest, kiểm tra đích restore | `scripts/backup.ps1`, `scripts/restore.ps1 -WhatIf` | Pass ở máy dev |
| Restore thật cùng DB/NVM, mất nguồn, đổi PIN còn đọc ảnh trên thẻ, rollover khóa, PC/SC và emulator | Kiểm thử trên applet, bridge và runner thật | Chờ thiết bị và quy trình lab |
| Trình duyệt dùng API thật sau khi thay hợp đồng mock | Web Phase 8 | Chờ tích hợp |

Các trường hợp còn phụ thuộc thiết bị hoặc quy trình ngoài backend gồm độ bền counter/số dư/receipt khi thẻ mất nguồn, đọc ảnh từ NVM sau đổi PIN, capability của applet mới, key rollover và đối soát vật lý sau restore. Backup dev đã được tạo và validate, quy trình ghi đè database đang dùng chưa được thực hiện.
