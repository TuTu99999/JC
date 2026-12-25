# ReleasePass

Hệ thống quản lý phát hành APK có ký duyệt bằng thẻ. Mỗi bản cài lên thiết bị phải được Approver ký bằng thẻ ECDSA P-256 của chính mình, Approver chuẩn bị, và runner tiêu thụ quyền cài **đúng một lần**. Mọi thao tác đều được ghi audit mã hóa.

Repo gồm backend FastAPI, web React và hai công cụ giả lập thẻ/runner để phát triển khi chưa có phần cứng thật.

## Mục lục

- [Tính năng](#tính-năng)
- [Kiến trúc](#kiến-trúc)
- [Cấu trúc repo](#cấu-trúc-repo)
- [Yêu cầu hệ thống](#yêu-cầu-hệ-thống)
- [Bắt đầu nhanh](#bắt-đầu-nhanh)
- [Tài khoản dev](#tài-khoản-dev)
- [Chạy một luồng phát hành đầy đủ](#chạy-một-luồng-phát-hành-đầy-đủ)
- [Kiểm thử](#kiểm-thử)
- [Sao lưu và khôi phục](#sao-lưu-và-khôi-phục)
- [Quy ước phát triển](#quy-ước-phát-triển)
- [Bảo mật](#bảo-mật)
- [Trạng thái dự án](#trạng-thái-dự-án)
- [Tài liệu](#tài-liệu)

## Tính năng

- **Tài khoản và phân quyền theo dự án:** Admin toàn hệ thống cùng hai role trong từng dự án (`DEVELOPER`, `APPROVER`; Approver vừa ký duyệt vừa triển khai). Admin không mặc nhiên có quyền nghiệp vụ; người tạo yêu cầu không được tự duyệt hay tự triển khai. Chi tiết: [docs/ROLE_SPEC_3.md](docs/ROLE_SPEC_3.md).
- **Kho APK:** upload theo SHA-256, xác minh chữ ký toàn file v2/v3, kiểm tra package và certificate theo APK policy của dự án.
- **Yêu cầu phát hành và rollback:** bản nháp, gửi duyệt, rút, từ chối, gửi lại; mọi thay đổi có `revision` chống ghi đè.
- **Ký duyệt bằng thẻ:** challenge gắn với phiên đăng nhập, hết hạn sau 5 phút, chữ ký ECDSA trên descriptor chuẩn hóa kèm counter tăng dần.
- **Duyệt đôi và khóa phát hành:** chính sách số người duyệt theo môi trường, nhóm approval, đóng băng (freeze) hoạt động phát hành theo dự án.
- **Triển khai một lần:** Approver chuẩn bị job; runner commit cần cả token runner lẫn phiên của đúng Approver đã chuẩn bị; approval bị tiêu thụ trong cùng giao dịch. Job không rõ kết quả giữ khóa thiết bị đến khi được đối soát.
- **So sánh và kiểm chứng APK:** so sánh với bản đang cài, kiểm chứng độc lập chữ ký và hash.
- **Hạn mức ký duyệt:** cấp lượt ký, nhận qua ticket, sổ cái giao dịch, receipt và đối soát.
- **Hồ sơ, audit, lịch sử:** ảnh hồ sơ mã hóa, audit AES-GCM, lịch sử dự án xuất CSV.
- **Vận hành:** idempotency cho mọi thao tác nghiệp vụ, chế độ bảo trì khi backup, script sao lưu/khôi phục.

## Kiến trúc

```mermaid
flowchart LR
    W[Web React<br/>127.0.0.1:5173] -- /api --> B[Backend FastAPI<br/>127.0.0.1:8000]
    CS[card_sim<br/>giả lập thẻ + bridge] --> B
    RS[runner_sim<br/>giả lập runner + ADB] --> B
    B --> D[(PostgreSQL 16)]
    B --> S[Kho APK theo SHA-256]
```

| Thành phần | Công nghệ | Vai trò |
| --- | --- | --- |
| `backend/` | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 | Nguồn sự thật về quyền và trạng thái; xác minh chữ ký; ghi audit |
| `web/` | React 18, TypeScript, Vite, TanStack Query, Tailwind, shadcn/ui | Giao diện quản trị và nghiệp vụ; chạy được với backend thật hoặc mock MSW |
| `tools/card_sim` | Python | Giả lập thẻ ký và bridge: enroll, ký, hủy duyệt, archive, đổi PIN, nhận hạn mức |
| `tools/runner_sim` | Python | Giả lập runner: lấy bundle, kiểm tra SHA-256, commit, cài giả, báo kết quả |

Web gọi backend qua proxy `/api` của Vite. Hợp đồng giữa hai bên là [`contracts/backend.openapi.json`](contracts/backend.openapi.json), được xuất tự động từ backend; web sinh type TypeScript từ file này.

## Cấu trúc repo

```
.
├── backend/              FastAPI: app/, migrations/, tests/
├── web/                  React + Vite: src/, e2e/, e2e-real/
├── tools/
│   ├── card_sim/         giả lập thẻ (chỉ dev/test)
│   ├── runner_sim/       giả lập runner (chỉ dev/test)
│   └── apk_fixtures/     script và khóa test tạo APK mẫu
├── contracts/            OpenAPI xuất từ backend
├── scripts/              dev-db, backup, restore, E2E
├── docs/                 quyết định thiết kế, tiến độ, nghiệm thu
├── docker-compose.yml    PostgreSQL 16 cho dev
└── WEB_ARCHITECTURE.md   tài liệu nghiệp vụ gốc
```

## Yêu cầu hệ thống

Hướng dẫn viết cho Windows và PowerShell.

| Công cụ | Phiên bản |
| --- | --- |
| Python | 3.12 |
| [uv](https://docs.astral.sh/uv/) | bản mới |
| Node.js và npm | 20 trở lên |
| Docker Desktop | để chạy PostgreSQL 16 (hoặc xem [chạy không cần Docker](docs/RUN_WITHOUT_DOCKER.md)) |

## Bắt đầu nhanh

Chạy các lệnh từ thư mục gốc repo.

### 1. Khởi động PostgreSQL

```powershell
docker compose up -d db
```

Lệnh này tạo hai database `releasepass` và `releasepass_test` trên `127.0.0.1:5432`. Nếu máy không chạy được Docker, làm theo [docs/RUN_WITHOUT_DOCKER.md](docs/RUN_WITHOUT_DOCKER.md) (PostgreSQL riêng ở cổng 5433, không cần quyền admin).

### 2. Cấu hình backend

```powershell
Set-Location backend
Copy-Item .env.example .env
uv sync --locked --no-python-downloads
uv run python -c "import secrets; print(secrets.token_hex(32))"
```

Mở `backend/.env` và điền:

| Biến | Giá trị |
| --- | --- |
| `AUDIT_KEY` | Khóa 64 ký tự hex vừa sinh. Dùng để mã hóa audit, idempotency và dữ liệu nhạy cảm |
| `DEV_SEED_PASSWORD` | Mật khẩu chung cho các tài khoản dev |
| `DATABASE_URL`, `TEST_DATABASE_URL` | Giữ nguyên nếu dùng Docker; đổi cổng thành `5433` nếu dùng `dev-db.ps1` |

Các biến còn lại (`TOKEN_TTL_SECONDS`, `APPROVAL_TTL_SECONDS`, `MAX_APK_BYTES`, `DEPLOYMENT_TIMEOUT_SECONDS`, ...) có giá trị mặc định hợp lý trong `.env.example`.

> **Lưu ý:** dữ liệu đã mã hóa chỉ đọc được bằng đúng `AUDIT_KEY` đã ghi nó. Nếu nhiều người dùng chung một database hoặc một bản backup, họ phải dùng chung khóa này. `.env` không được commit.

### 3. Tạo schema, dữ liệu mẫu và chạy backend

```powershell
uv run alembic upgrade head
uv run python -m app.cli seed-dev
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Kiểm tra: `http://127.0.0.1:8000/health` trả về `{"status":"ok"}`.

### 4. Chạy web

Mở một cửa sổ PowerShell khác, từ thư mục gốc repo:

```powershell
Set-Location web
npm.cmd ci
npm.cmd run gen:api
npm.cmd run dev
```

Mở `http://127.0.0.1:5173` và đăng nhập bằng một [tài khoản dev](#tài-khoản-dev).

### Chạy web không cần backend

Để làm giao diện mà không dựng database, dùng chế độ mock (dữ liệu nằm trong bộ nhớ tab, tải lại trang là khởi tạo lại):

```powershell
Set-Location web
npm.cmd run dev:mock
```

Tài khoản mock dùng mật khẩu `releasepass-demo`. Xem [web/src/mocks/README.md](web/src/mocks/README.md).

## Tài khoản dev

`seed-dev` chỉ chạy khi `APP_ENV=dev`. Mọi tài khoản dùng mật khẩu `DEV_SEED_PASSWORD`. Lệnh tạo hai dự án `P1-Demo`, `P2-Other`; mỗi dự án có môi trường `staging`, thiết bị `emulator-5554` và một runner.

| Tài khoản | Quyền |
| --- | --- |
| `admin` | Admin, không có role dự án |
| `dev1` | Developer ở P1 |
| `appr1`, `appr2` | Approver ở P1 |
| `dev_appr` | Developer và Approver ở P1 (kiểm chặn tự duyệt/tự triển khai) |
| `multi1` | Developer ở P1, Approver ở P2 |
| `admin_appr` | Admin và Approver ở P1 |

Admin cho môi trường thật được tạo bằng `uv run python -m app.cli create-admin <username>` (mật khẩu nhập qua prompt).

## Chạy một luồng phát hành đầy đủ

Luồng: Developer upload APK và tạo yêu cầu → Approver ký bằng thẻ → Approver chuẩn bị → runner cài và báo kết quả.

1. **Admin** cấu hình APK policy cho dự án (package và SHA-256 certificate), enroll thẻ cho Approver và cấp hạn mức ký.
2. **Admin** lấy token cho runner bằng `rotate-token` (token của runner seed không được hiển thị), lưu vào một file riêng.
3. **Developer** upload APK và tạo yêu cầu phát hành trên web.
4. **Approver** ký bằng card simulator (chạy từ `backend/`):

   ```powershell
   uv run python ../tools/card_sim --user admin enroll <owner-id>
   uv run python ../tools/card_sim --user appr1 claim-grant <grant-id>
   uv run python ../tools/card_sim --user appr1 sign-request <request-id> <card-id>
   ```

5. **Approver** chuẩn bị triển khai trên web, rồi chạy runner simulator:

   ```powershell
   uv run python ../tools/runner_sim run <deployment-id> --runner-token-file <path> --approver-user appr1
   ```

   Thêm `--simulate failed`, `timeout` hoặc `tampered` để thử các ca lỗi.

Script `scripts/e2e_happy_path.py` tự động chạy toàn bộ luồng trên với backend đang chạy. Xem [hướng dẫn simulator](tools/README.md) để kiểm tra điều kiện chạy và phiên bản lệnh.

## Kiểm thử

### Backend

Từ `backend/`. Pytest chạy migration trong schema tạm của `releasepass_test` và dọn sau khi xong.

```powershell
uv run ruff check .
uv run mypy app
uv run pytest
uv run alembic check
```

E2E với simulator (cần backend đang chạy và dữ liệu seed):

```powershell
uv run python ../scripts/e2e_happy_path.py
```

### Web

Từ `web/`:

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
npm.cmd run test:e2e
npm.cmd run test:e2e:real
```

`test:e2e` chạy Playwright trên mock. `test:e2e:real` dựng FastAPI, Vite và hai simulator trên schema riêng, cần PostgreSQL sẵn sàng và cổng 8000, 4174 trống. Có thể dùng Edge đã cài bằng `$env:PLAYWRIGHT_BROWSER_CHANNEL = 'msedge'`.

Danh sách ca nghiệm thu và trạng thái: [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md).

## Sao lưu và khôi phục

Từ thư mục gốc repo, khi Docker Compose đang chạy:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/backup.ps1
powershell -ExecutionPolicy Bypass -File scripts/restore.ps1 -BackupPath .backups/<backup-dir> -WhatIf
```

Backup gồm dump PostgreSQL, kho APK và cấu hình không bí mật; `AUDIT_KEY` phải được sao lưu riêng. Trong lúc backup, backend bật chế độ bảo trì: mọi thao tác ghi trả `503 BACKUP_IN_PROGRESS`, thao tác đọc vẫn chạy. Sau khi restore, Admin phải đối soát hạn mức trước khi hệ thống nhận giao dịch mới. Quy trình đầy đủ ở [backend/README.md](backend/README.md#sao-lưu-và-khôi-phục).

## Quy ước phát triển

- **Hợp đồng API:** không sửa `contracts/backend.openapi.json` bằng tay. Đổi backend → chạy `uv run python -m app.export_openapi` → ở `web/` chạy `npm.cmd run gen:api` → cập nhật web.
- **Định dạng lỗi:** mọi lỗi có dạng `{"error": {"code", "message", "details", "field_errors"}}`; mã lỗi là enum trong `backend/app/errors.py`.
- **Idempotency:** thao tác nghiệp vụ cần header `Idempotency-Key` (8–128 ký tự). Gửi lại cùng key và cùng body nhận lại đúng response cũ.
- **Phiên bản:** thay đổi trạng thái gửi kèm `revision` hoặc `expected_version`; sai trả `409 VERSION_CONFLICT`.
- **Số lớn:** `version_code`, `sign_counter`, số dư được trả dạng chuỗi số thập phân để không mất chính xác trên JavaScript. Thời gian là epoch giây.
- **Phân quyền:** chỉ viết trong `backend/app/security/permissions.py`; backend luôn kiểm tra quyền kể cả khi web đã ẩn nút.
- **Quyết định thiết kế:** điểm nào tài liệu gốc không quy định thì ghi vào [docs/CONTRACT_DECISIONS.md](docs/CONTRACT_DECISIONS.md). Tiến độ từng phase ghi ở [docs/PROGRESS.md](docs/PROGRESS.md).
- **Trước khi mở PR:** chạy đủ lint, typecheck và test của phần đã sửa.

Quy tắc chi tiết cho người và agent viết code: [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md), [web/AGENTS.md](web/AGENTS.md).

## Bảo mật

- Backend chỉ nghe trên `127.0.0.1`; CORS chỉ mở cho `localhost:5173` khi `APP_ENV=dev`.
- Token đăng nhập là chuỗi ngẫu nhiên, database chỉ lưu SHA-256; hết hạn sau 8 giờ. Đăng nhập sai quá 5 lần trong 15 phút bị chặn tạm.
- Mật khẩu băm bằng Argon2. Backend không giữ khóa riêng của thẻ và không biết PIN.
- Audit, response idempotency và ảnh hồ sơ được mã hóa AES-GCM bằng `AUDIT_KEY`.
- Không commit `.env`, token runner hay khóa thẻ giả lập. Các thư mục `tools/card_sim/.cards/`, `tools/runner_sim/.runner/`, `backend/storage/` và `.backups/` đã được gitignore.
- Khóa trong `tools/apk_fixtures/keys/` chỉ dùng để ký APK mẫu cho test, không dùng cho bản phát hành thật.

## Trạng thái dự án

Backend (phase B0–B10) và web (phase 0–8) đã hoàn thành và tích hợp với nhau; toàn bộ test tự động pass.

Còn mở:

- **Nghiệm thu với phần cứng thật:** applet, bridge, runner và emulator thật đang được thay bằng simulator. Cần kiểm tra ký và đổi PIN trên thẻ, archive trước chữ ký thứ 33, mất nguồn, đồng bộ ảnh và đối soát sau restore.
- **Chưa sẵn sàng chạy như server dùng chung:** backend chỉ nghe loopback, chưa có HTTPS, hosting hay CI. Trước khi mở ra mạng, cần xử lý giới hạn thao tác ghi đồng thời đang được áp dụng trước bước xác thực.

## Tài liệu

| Tài liệu | Nội dung |
| --- | --- |
| [WEB_ARCHITECTURE.md](WEB_ARCHITECTURE.md) | Nghiệp vụ gốc: vai trò, màn hình, API, trạng thái |
| [backend/README.md](backend/README.md) | Chạy backend, simulator, backup/restore |
| [web/README.md](web/README.md) | Chạy và kiểm thử web |
| [docs/CONTRACT_DECISIONS.md](docs/CONTRACT_DECISIONS.md) | Quyết định thiết kế ngoài tài liệu gốc |
| [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) | Ca nghiệm thu và kết quả |
| [docs/PROGRESS.md](docs/PROGRESS.md) | Tiến độ từng phase |
| [docs/RUN_WITHOUT_DOCKER.md](docs/RUN_WITHOUT_DOCKER.md) | Chạy PostgreSQL không cần Docker |
| [web/docs/API_ASSUMPTIONS.md](web/docs/API_ASSUMPTIONS.md) | Điểm tích hợp ngoài OpenAPI |
