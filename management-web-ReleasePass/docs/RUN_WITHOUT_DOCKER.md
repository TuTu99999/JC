# Chạy backend không cần Docker và không cần quyền admin

Áp dụng khi máy không cài được hoặc không chạy được Docker Desktop, ví dụ máy công ty. PostgreSQL chạy như một instance riêng của user hiện tại: dữ liệu nằm trong `%LOCALAPPDATA%\ReleasePass\pgdata`, chỉ nghe trên `127.0.0.1:5433`, không đụng tới PostgreSQL hệ thống (nếu có).

## Yêu cầu

- **File chạy PostgreSQL** (cần `pg_ctl.exe`, `initdb.exe`, `psql.exe`), lấy từ một trong hai nguồn:
  - PostgreSQL đã cài sẵn trên máy (`C:\Program Files\PostgreSQL\<version>\bin`). Script tự tìm. Chỉ dùng file chạy, không dùng service của bản cài đó.
  - Nếu máy chưa có: tải bản **zip binaries** của PostgreSQL 16+ cho Windows (EnterpriseDB, mục "zip archive"), giải nén vào `%USERPROFILE%\pgsql`. Không cần chạy installer, không cần admin.
- **Python 3** và `uv` cài cho user, không cần admin:
  ```powershell
  py -m pip install --user uv
  ```
  Sau đó gọi bằng `py -m uv ...`. Nếu muốn gõ ngắn là `uv`, thêm thư mục `%APPDATA%\Python\Python3xx\Scripts` vào PATH của user (Settings → Environment Variables → User variables). Thao tác này không cần admin.

## Lần đầu

Chạy ở thư mục gốc repo:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev-db.ps1 init
```

Lệnh trên tạo data folder, role `releasepass`, hai database `releasepass` và `releasepass_test`, rồi in ra `DATABASE_URL` và `TEST_DATABASE_URL`.

Tạo `backend/.env` từ `backend/.env.example`. Đổi cổng `5432` thành `5433` ở hai dòng URL, rồi điền `AUDIT_KEY` (64 ký tự hex) và `DEV_SEED_PASSWORD`. Sinh khóa bằng:

```powershell
py -c "import secrets; print(secrets.token_hex(32))"
```

`backend/.env` đã nằm trong `.gitignore`, không commit file này.

Sau đó cài dependency, migrate, chạy test và chạy server:

```powershell
cd backend; py -m uv sync; py -m uv run alembic upgrade head
```

```powershell
py -m uv run pytest
```

```powershell
py -m uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Kiểm tra: mở `http://127.0.0.1:8000/health`, phải trả về `{"status":"ok"}`.

## Hằng ngày

| Việc | Lệnh (ở thư mục gốc) |
| --- | --- |
| Bật database | `powershell -ExecutionPolicy Bypass -File scripts/dev-db.ps1 start` |
| Tắt database | `powershell -ExecutionPolicy Bypass -File scripts/dev-db.ps1 stop` |
| Xem trạng thái | `powershell -ExecutionPolicy Bypass -File scripts/dev-db.ps1 status` |
| In lại URL kết nối | `powershell -ExecutionPolicy Bypass -File scripts/dev-db.ps1 url` |

Database không tự bật lại sau khi khởi động lại máy; chạy `start` trước khi làm việc.

Tùy chọn: `-Port 5434` để đổi cổng, `-PgBin <thư mục bin>` để chỉ định bản PostgreSQL, `-DataDir <thư mục>` để đổi nơi lưu dữ liệu.

## Xóa sạch để làm lại

Chạy `dev-db.ps1 stop`, xóa thư mục `%LOCALAPPDATA%\ReleasePass\pgdata`, rồi chạy `dev-db.ps1 init`.

## Lưu ý

- Stack chuẩn của dự án là PostgreSQL 16 (`docker-compose.yml`). Bản 17/18 dùng được cho dev và test vì backend không dùng tính năng riêng của phiên bản nào. Nếu gặp khác biệt, ghi vào `docs/CONTRACT_DECISIONS.md`.
- Khi chạy với Codex: nói rõ trong prompt là "database chạy bằng scripts/dev-db.ps1 ở cổng 5433, không dùng docker compose".
