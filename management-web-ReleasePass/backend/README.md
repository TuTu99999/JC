# ReleasePass backend

FastAPI và PostgreSQL 16 phục vụ web, card simulator và runner simulator. API dev nghe trên `127.0.0.1:8000`. Hợp đồng xuất từ backend nằm trong `contracts/backend.openapi.json`.

## Chạy trên Windows

Cần Docker Desktop, Python 3.12 và uv đã cài. Từ thư mục gốc repo chạy các lệnh dưới đây.

```powershell
docker compose up -d db
Set-Location backend
Copy-Item .env.example .env
uv sync --locked --no-python-downloads
```

Điền `AUDIT_KEY` bằng khóa ngẫu nhiên 32 byte dạng hex và đặt `DEV_SEED_PASSWORD` cho các tài khoản dev. Giữ cùng khóa audit cho database hiện tại, bản backup và môi trường khôi phục. `.env` chứa bí mật và được Git bỏ qua.

```powershell
uv run python -c "import secrets; print(secrets.token_hex(32))"
uv run alembic upgrade head
uv run python -m app.cli seed-dev
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`GET /health` là kiểm tra tiến trình. Admin production được tạo bằng `uv run python -m app.cli create-admin <username>`, nhập mật khẩu qua prompt. Seed chỉ chạy khi `APP_ENV=dev`. Tài khoản seed gồm `admin`, `dev1`, `appr1`, `appr2`, `dev_appr`, `multi1` và `admin_appr`. Admin cần role riêng nếu thực hiện thao tác nghiệp vụ theo dự án.

## Mô phỏng thẻ và runner

Chạy các lệnh bên dưới từ `backend/`. Card simulator chỉ dùng cho dev/test. Khóa riêng, counter, số dư, receipt và các thao tác chờ nằm trong `tools/card_sim/.cards/`. Dùng tài khoản Admin để enroll và tài khoản chủ thẻ để dùng thẻ.

```powershell
uv run python ../tools/card_sim --user admin enroll <owner-id>
uv run python ../tools/card_sim --user appr1 claim-grant <grant-id>
uv run python ../tools/card_sim --user appr1 sign-request <request-id> <card-id>
uv run python ../tools/card_sim --user appr1 archive <card-id>
uv run python ../tools/card_sim --user appr1 change-pin <card-id>
uv run python ../tools/card_sim --user appr1 revoke-approval <approval-id> <card-id> "Reason"
```

`sign-request` lấy và xác nhận bản so sánh trước khi tạo challenge trong cùng phiên. Với `sign-challenge`, dùng `--session-token-file` từ chính phiên đã tạo challenge và lưu file trong thư mục local bị Git bỏ qua. Khi phản hồi bị mất, chạy lại `claim-grant` với grant ID ban đầu hoặc `sign-challenge` với challenge ID và cùng token phiên để nộp receipt đã lưu. Nếu phiên ký đã hết, dùng `reconcile-spend <card-id> <challenge-id>` để ghi lượt đã dùng bằng receipt cũ. Đối soát này không cấp quyền triển khai.

Tạo runner qua API Admin hoặc cấp token cho runner seed qua `rotate-token`. Lưu token vào file riêng trên máy runner rồi chạy bằng tài khoản Approver đã prepare job.

```powershell
uv run python ../tools/runner_sim run <deployment-id> --runner-token-file <path> --approver-user appr1
```

`--simulate failed` báo lỗi cài, `timeout` để job chờ đối soát và `tampered` kiểm tra từ chối APK sai SHA-256 trước commit. Job quá `DEPLOYMENT_TIMEOUT_SECONDS` được chuyển sang `UNKNOWN` và vẫn khóa thiết bị.

Xem [hướng dẫn simulator](../tools/README.md) để kiểm tra điều kiện chạy và phiên bản lệnh.

## Kiểm tra và xuất hợp đồng

```powershell
uv run ruff check .
uv run mypy app
uv run pytest
uv run alembic check
uv run python -m app.export_openapi
uv run python ../scripts/e2e_happy_path.py
```

Pytest chạy migration trong schema riêng của `releasepass_test`. Script E2E cần API dev đã chạy và cấu hình seed hợp lệ. Script dùng APK mẫu, cấp một lượt ký, ký bằng card simulator, cho runner simulator commit và report, rồi kiểm tra SHA-256 trong lịch sử. Script có thể xoay token runner của dự án demo.

## Sao lưu và khôi phục

Từ thư mục gốc repo với Docker Compose đang chạy, tạo backup bằng lệnh dưới đây. Thư mục backup mặc định là `.backups/` và bị Git bỏ qua.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/backup.ps1
powershell -ExecutionPolicy Bypass -File scripts/restore.ps1 -BackupPath .backups/<backup-dir> -WhatIf
```

Backup gồm PostgreSQL custom dump, APK theo hash và cấu hình không bí mật. Sao lưu riêng `AUDIT_KEY` qua cơ chế quản lý bí mật của môi trường. Database dump chứa dữ liệu người dùng và lịch sử, nên lưu backup ở nơi có quyền truy cập phù hợp.

Dừng API ở cổng 8000 trước khi chạy restore thật. Restore yêu cầu cùng Alembic revision và cùng khóa audit. PowerShell hiện xác nhận trước khi ghi đè database và thư mục APK. Nếu restore dừng sau khi bắt đầu nhập database, maintenance vẫn bật. APK trước restore được giữ trong thư mục cùng cấp để có thể khôi phục thủ công.

Sau khi restore thành công, các phiên cũ mất hiệu lực và các vòng duyệt, job PREPARED chưa dùng bị vô hiệu hóa. Đối chiếu mã thẻ, counter, số dư và các receipt đang chờ với thiết bị thẻ trước khi bỏ chặn. Admin đăng nhập mới, lấy version qua `GET /quota-reconciliation` rồi gọi `POST /quota-reconciliation/confirm` với `Idempotency-Key`, `expected_version` và lý do. Các grant đã bắt đầu nhận vẫn cần receipt đúng operation để đối soát.

## Đối chiếu với applet, bridge và runner thật

Cần xác nhận định dạng canonical descriptor, phiên đăng nhập và chống replay, enrollment, domain chữ ký PIN/thu hồi, ngưỡng archive, cách pin public key ký ticket cấp hạn mức, atomicity của counter/số dư/receipt trên NVM, khả năng ảnh sau mã hóa, và claim recovery khi mất nguồn. Kiểm tra thêm APK thực tế trên emulator và kết quả cài do runner báo. Các quyết định cụ thể và khác biệt với mock web được ghi trong [CONTRACT_DECISIONS.md](../docs/CONTRACT_DECISIONS.md).
