# backend/AGENTS.md — Quy tắc backend ReleasePass

Quy tắc cho mọi thay đổi trong `backend/` và `tools/`. Nghiệp vụ gốc: `../WEB_ARCHITECTURE.md` (mục 2, 4, 5, 6, 7, 8, 10–15). Khi mâu thuẫn, tài liệu gốc thắng. Mọi điểm tài liệu không quy định mà bạn phải tự chọn → ghi vào `../docs/CONTRACT_DECISIONS.md` (mục, lựa chọn, lý do).

**Đợt 3 vai trò:** `../docs/ROLE_SPEC_3.md` thắng mọi nội dung về quyền trong file này. Cụ thể: role chỉ còn `DEVELOPER`, `APPROVER`; mọi chỗ ghi "Operator" (prepare, commit runner) hiểu là Approver theo ROLE_SPEC_3 mục 3.4–3.5; seed dev theo ROLE_SPEC_3 mục 9 (thay mục 10 bên dưới); quyền tập trung ở `app/security/policy.py` (thay mục 6 sau prompt BE2).

## 1. Phạm vi

- Xây backend REST mà web và app/bridge/runner dùng chung. Đây là **nguồn sự thật** về quyền và trạng thái: mọi kiểm tra trong ma trận mục 2 phải thực hiện ở backend, kể cả khi gọi HTTP trực tiếp.
- Chưa có thẻ thật, applet, bridge, app Android, runner thật. Thay bằng công cụ dev trong `../tools/` (mục 8). Backend **không** chứa private key của thẻ, **không** biết PIN.

## 2. Tech stack (cố định)

- Python 3.12, quản lý bằng `uv`
- FastAPI + Pydantic v2; Uvicorn bind **`127.0.0.1:8000`** (không bind 0.0.0.0)
- PostgreSQL 16 chạy bằng `docker compose` (file `../docker-compose.yml`); SQLAlchemy 2.0 (sync, psycopg 3); Alembic cho migration
- `cryptography` (ECDSA P-256, AES-GCM, SHA-256), `argon2-cffi` (hash mật khẩu), `androguard` (phân tích APK)
- pytest + httpx TestClient, ruff, mypy

Không dùng Supabase, Firebase hay BaaS. Không dùng ORM auto-CRUD sinh endpoint.

## 3. Cấu trúc

```
backend/
  app/
    main.py            # tạo app, middleware, router
    config.py          # pydantic-settings, đọc .env
    db.py              # engine, session, transaction helper
    models/            # SQLAlchemy models
    schemas/           # Pydantic request/response
    routers/           # auth, users, projects, artifacts, devices, runners, requests,
                       # approvals, challenges, deployments, runner_api, cards, history, audit, extended/*
    services/          # nghiệp vụ: state machine, quyền, ký, idempotency, audit, apk
    security/          # tokens, permissions, crypto helpers
    errors.py          # ApiError + mã lỗi
    cli.py             # seed-dev, maintenance on/off, create-admin
    export_openapi.py  # ghi ../contracts/backend.openapi.json
  migrations/          # Alembic
  tests/
    fixtures/apk/      # APK mẫu do người dùng cung cấp (xem README)
  storage/apk/         # kho APK theo SHA256 (gitignore)
  pyproject.toml
  .env.example
```

## 4. Lệnh

- Database, chọn một trong hai cách:
  - `docker compose up -d db` (ở thư mục gốc, cổng 5432)
  - **Không có Docker:** `powershell -ExecutionPolicy Bypass -File scripts/dev-db.ps1 start` (cổng 5433, xem `docs/RUN_WITHOUT_DOCKER.md`). **Chỉ dùng khi prompt cho phép rõ ràng.**
  - Nếu Docker không chạy được và prompt không cho phép cách trên: **DỪNG và báo lại**. Không tự tải PostgreSQL portable, Python, JDK hay bất kỳ binary nào; không dựng database tạm; không dùng hay sửa service PostgreSQL có sẵn trên máy.
  - Dùng cổng nào thì lấy theo `DATABASE_URL`/`TEST_DATABASE_URL` trong `backend/.env`; không hard-code cổng trong code hay test.
- `cd backend && uv sync` (nếu `uv` không có trong PATH thì dùng `py -m uv ...`)
- `uv run alembic upgrade head`
- `uv run python -m app.cli seed-dev`
- `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`
- `uv run ruff check . && uv run mypy app && uv run pytest`
- `uv run python -m app.export_openapi`

Báo xong một task chỉ khi ruff, mypy, pytest pass và đã xuất lại OpenAPI. Báo kết quả thật.

## 5. Quy ước API (bắt buộc, áp dụng cho mọi endpoint)

1. **Lỗi** luôn có dạng
   `{"error": {"code": "VERSION_CONFLICT", "message": "...", "details": {}, "field_errors": [{"field": "reason", "message": "..."}]}}`.
   Ghi đè handler mặc định của FastAPI để 422 dùng `VALIDATION_ERROR` với `field_errors`. Mã lỗi là enum trong `errors.py` và trong OpenAPI.
2. **`X-Correlation-ID`**: nhận từ request nếu hợp lệ, không thì sinh UUID; trả ở mọi response và ghi vào log/audit.
3. **Xác thực**: `POST /auth/login` trả token opaque (`secrets.token_urlsafe(32)`), DB chỉ lưu SHA-256 của token, TTL mặc định 8 giờ, không refresh. `Authorization: Bearer`. Sai → 401 `AUTH_INVALID`. Đăng nhập sai quá 5 lần/15 phút theo username+IP → 429 `LOGIN_RATE_LIMITED` + `Retry-After`. User bị disable thì mọi phiên mất hiệu lực.
4. **Idempotency-Key** trên endpoint đánh dấu `K` ở mục 4 và mọi mutation nghiệp vụ mới ở mục 13: header 8–128 ký tự, thiếu → 400 `IDEMPOTENCY_KEY_REQUIRED`. Lưu (user hoặc runner, route, key, hash body, status, response) **trong cùng transaction** với thay đổi nghiệp vụ. Cùng key + cùng body → trả lại đúng response cũ. Cùng key khác body → 409 `IDEMPOTENCY_KEY_CONFLICT`. Đang xử lý → 409 `IDEMPOTENCY_IN_PROGRESS`.
5. **Revision / expected_version** trên mọi thay đổi trạng thái; sai → 409 `VERSION_CONFLICT`.
6. **Thời gian** trả ra là epoch **giây** (int). **Số lớn** (`version_code`, `sign_counter`, số dư hạn mức, counter) là **string số thập phân** trong JSON.
7. **Đồng thời**: dùng `SELECT ... FOR UPDATE` trên các dòng request/approval/device/project/card khi đổi trạng thái. Freeze và commit cài phải tuần tự hóa qua khóa dòng project (mục 12).
8. **Bảo trì/backup**: khi cờ maintenance bật (`app.cli maintenance on`), mọi mutation trả 503 `BACKUP_IN_PROGRESS` + `Retry-After`; GET vẫn chạy.
9. **CORS** chỉ cho `http://localhost:5173` và `http://127.0.0.1:5173` khi `APP_ENV=dev`.
10. **Audit**: mọi mutation ghi `audit_events` (actor, action, entity_type, entity_id, project_id, correlation_id, created_at dạng plaintext; payload chi tiết mã hóa AES-GCM bằng `AUDIT_KEY` trong env). Không bao giờ ghi password, token, PIN vào log/audit.
11. Không có endpoint trả PIN, private key, token runner (trừ lần tạo đầu tiên), hay sửa `keyVersion`/`is_admin` qua form.

## 6. Quyền (mục 2 của tài liệu gốc)

- Một module duy nhất `security/permissions.py` với các hàm như `require_project_role(user, project_id, role)`, `require_admin(user)`, `require_project_read(user, project_id)`. Router không tự viết logic quyền.
- `is_admin` **không** ngầm có role dự án. Admin không có membership APPROVER thì không ký được; không có DEVELOPER thì không upload được.
- Requester không được là approver cùng request → 403 `SELF_APPROVAL_FORBIDDEN`. Approver phải active, có role APPROVER trong project và được chỉ định → không thì 403 `APPROVER_MISMATCH`.
- Thẻ: user thường chỉ thấy thẻ của mình; Admin thấy tất cả.
- Đọc dữ liệu project: chỉ thành viên (bất kỳ role) hoặc Admin. Truy cập project khác → 403 `FORBIDDEN` (không tiết lộ tồn tại hay không).

## 7. Quyết định thiết kế đã chốt (ghi lại nguyên văn vào CONTRACT_DECISIONS.md ở phase B0)

Các điểm sau tài liệu gốc không định nghĩa; dùng đúng như dưới đây để web, `card_sim`, `runner_sim` khớp nhau. Khi có applet/bridge thật, đây là chỗ phải đối chiếu lại.

- **Descriptor quyết định**: JSON chuẩn hóa (khóa sắp xếp, không khoảng trắng, UTF-8, số lớn dạng string). Trường: `domain="releasepass.decision.v1"`, `action` (`RELEASE|ROLLBACK|REVOKE_APPROVAL`), `challenge_id`, `nonce` (32 byte hex), `request_id`, `revision`, `project_id`, `environment_id`, `device_id`, `artifact_id`, `artifact_sha256`, `package_name`, `version_code`, `certificate_sha256`, `base_deployment_id` (hoặc null), `approver_user_id`, `card_id`, `key_version`, `expires_at`. Bản mở rộng thêm `policy_hash`, `approval_group_id`, `comparison_version`. `descriptor_hash = SHA-256(descriptor_bytes)`.
- **Chữ ký thẻ**: ECDSA P-256/SHA-256 trên thông điệp `descriptor_hash (32 byte) || sign_counter (uint64 big-endian)`, `signature_hex` là DER hex. Backend xác minh bằng public key đúng `key_version` của thẻ và yêu cầu `sign_counter` > counter lớn nhất đã chấp nhận của thẻ.
- **Signing challenge**: gắn `session_id` của phiên tạo ra nó (đóng vai `login_digest`); GET/complete bằng phiên khác → 403 `CHALLENGE_SESSION_MISMATCH`. TTL 5 phút. Chỉ hoàn tất một lần.
- **Approval**: TTL mặc định 24 giờ. `effective` được tính lúc đọc: `status=ISSUED`, chưa hết hạn, approver còn active + role APPROVER, thẻ ACTIVE, khóa và PIN chưa hết hạn, request chưa đổi revision. Request đổi nội dung → approval cũ `INVALIDATED`.
- **Enrollment thẻ**: Admin tạo enrollment → backend sinh `card_id` + `nonce`. Complete gửi `public_key_hex` (SEC1 uncompressed) và `proof_signature_hex` (ký nonce) — chỉ cùng Admin đã tạo.
- **Runner API**: runner xác thực bằng `X-Runner-Token` (DB lưu hash; token trả rõ một lần). `commit` cần **cả** `X-Runner-Token` của runner được bind với device **và** Bearer token của đúng Operator đã prepare → đảm bảo "chạy bằng đúng người đã prepare" ở phía server.
  - `GET /runner/jobs/{deployment_id}/bundle` — bằng chứng approval/group, artifact_sha256, package, version_code, cert.
  - `GET /runner/jobs/{deployment_id}/artifact` — tải APK.
  - `POST /runner/jobs/{deployment_id}/commit` (K) — atomically: kiểm tra approval/group còn effective, project không frozen, device không bận → job `STARTED`, approval `CONSUMED`.
  - `POST /runner/jobs/{deployment_id}/report` (K) — `{result: SUCCEEDED|FAILED, installed_sha256, observed_version_code, message}`; chỉ từ STARTED/UNKNOWN.
- **Receipt archive**: `POST /cards/{card_id}/receipt-archives` (chủ thẻ, K) nhận lô tối đa 32 receipt đã ký từ thẻ; backend xác minh chữ ký từng receipt rồi lưu bền.
- **Đổi PIN**: `POST /cards/{card_id}/pin-events` (chủ thẻ, K) với bằng chứng ký của thẻ; cập nhật `pin_changed_at`, không reset counter.

## 8. Công cụ dev trong `../tools/` (chỉ dev/test)

- `tools/card_sim`: CLI Python mô phỏng thẻ + bridge. Lưu khóa riêng P-256, counter, profile trong file JSON **ngoài repo hoặc trong thư mục gitignore** (`tools/card_sim/.cards/`). Lệnh: `enroll`, `sign-challenge <challenge_id>`, `revoke-approval <approval_id>`, `archive`, `change-pin`, và (phase mở rộng) `claim-grant <grant_id>`. Đăng nhập bằng tài khoản của chính chủ thẻ để lấy token riêng (đúng ràng buộc phiên).
- `tools/runner_sim`: CLI mô phỏng runner + ADB: `run <deployment_id>` lấy bundle, tính lại SHA-256 APK đã tải, commit, "cài giả", report. Có cờ `--simulate failed|timeout|tampered` để test.
- Backend **không** import code từ `tools/`. Tools chỉ gọi HTTP.

## 9. Kiểm thử

- Test chạy trên DB Postgres thật `releasepass_test` (mỗi test trong transaction rollback hoặc truncate). Không mock DB.
- Mỗi quy tắc chặn trong mục 2, 6, 7, 11, 12, 15 của tài liệu gốc phải có test gọi HTTP trực tiếp chứng minh bị chặn (403/409/...), không chỉ test service.
- Test đồng thời cho: commit vs freeze, hai commit cùng approval, hai lần ký cùng counter, hai lần chi hạn mức khi số dư 1.
- APK: dùng `tests/fixtures/apk/` nếu có; nếu chưa có, test phân tích APK được `skip` kèm lý do, phần còn lại dùng `FakeApkInspector` qua interface `ApkInspector`.

## 10. Seed dev

`app.cli seed-dev` tạo (mật khẩu chung lấy từ `DEV_SEED_PASSWORD` trong `.env`):
`admin` (is_admin, không membership), `dev1` (DEVELOPER P1), `appr1`, `appr2` (APPROVER P1), `op1` (OPERATOR P1), `aud1` (AUDITOR P1), `multi1` (DEVELOPER P1 + APPROVER P2), `admin_appr` (is_admin + APPROVER P1). Hai project `P1-Demo`, `P2-Other`; mỗi project một environment `staging`, một device `emulator-5554`, một runner. Web mock (`web/src/mocks`) dùng đúng các tài khoản này.
