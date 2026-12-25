# ReleasePass Web

Web quản lý APK, yêu cầu phát hành, ký duyệt, triển khai và audit. Web chuyển mã nghiệp vụ sang app hoặc simulator cho thao tác với thẻ và runner.

## Chạy toàn hệ thống trên Windows

Cần Docker Desktop, Python 3.12, uv và Node.js cùng npm đã cài. Từ thư mục gốc repo, khởi động PostgreSQL rồi chuẩn bị backend.

```powershell
docker compose up -d db
Set-Location backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
uv sync --locked --no-python-downloads
uv run python -c "import secrets; print(secrets.token_hex(32))"
```

Điền khóa hex vào `AUDIT_KEY`, đặt `DEV_SEED_PASSWORD` trong `backend/.env` và giữ cùng khóa cho database hiện có. Sau đó chạy:

```powershell
uv run alembic upgrade head
uv run python -m app.cli seed-dev
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Trong PowerShell thứ hai, từ thư mục gốc repo:

```powershell
Set-Location web
npm.cmd ci
npm.cmd run gen:api
npm.cmd run dev
```

Mở `http://127.0.0.1:5173`. Vite chuyển `/api` tới `127.0.0.1:8000`. Các tài khoản seed dùng `DEV_SEED_PASSWORD`. Để chạy luồng đầu tiên, Admin cấu hình APK policy cho dự án và gán runner, enroll thẻ cho Approver rồi cấp quota. Xem [hướng dẫn backend và simulator](../backend/README.md).

### Chế độ mock

Từ `web/`, chạy `npm.cmd run dev:mock`. MSW giữ dữ liệu trong bộ nhớ tab. Đăng xuất rồi đổi tài khoản trong cùng tab để thử luồng Developer → Approver → triển khai. Tải lại trang khởi tạo lại dữ liệu mẫu. Tài khoản mock dùng mật khẩu `releasepass-demo`. Xem [dữ liệu mock](src/mocks/README.md).

## Hợp đồng và tính năng

`npm run gen:api` sinh type từ `contracts/backend.openapi.json`. Các nhóm thành viên, runner, hồ sơ, quota, so sánh APK, kiểm chứng, duyệt đôi và khóa phát hành được bật trong backend thật và mock. Nút mô phỏng trực tiếp chỉ hiển thị trong dev mock. Bật `VITE_VERIFICATION_LAB=true` ở Vite dev để gửi bản sao APK kiểm chứng tới backend có `APP_ENV=dev` hoặc `lab`. Xem [các điểm tích hợp ngoài OpenAPI](docs/API_ASSUMPTIONS.md).

## Kiểm thử

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
$env:PLAYWRIGHT_BROWSER_CHANNEL = 'msedge'
npm.cmd run test:e2e
npm.cmd run test:e2e:real
```

`test:e2e` khởi động Vite mock ở cổng 4173. `test:e2e:real` cần Docker PostgreSQL sẵn sàng cùng cổng 8000 và 4174 trống. Bộ test thật chạy migration và seed trong schema riêng của `releasepass_test`, khởi động FastAPI và Vite, gọi hai simulator trong subprocess rồi dọn schema và dữ liệu test. Có thể dùng Edge đã cài qua `PLAYWRIGHT_BROWSER_CHANNEL=msedge`, hoặc để trống để dùng Chromium đã cài cho Playwright.

Bộ test thật kiểm tra upload APK → gửi duyệt → ký → polling → prepare → triển khai → SHA-256 trong lịch sử. Các ca HTTP chặn tự duyệt, người chạy khác người chuẩn bị, dự án frozen và quorum 1/2 cũng chạy trực tiếp trên backend.

## Việc còn mở

Nghiệm thu với applet, bridge, runner và Emulator thật, gồm ký/đổi PIN trên thẻ, archive trước chữ ký thứ 33, mất nguồn, đồng bộ ảnh và đối soát sau restore DB/NVM.
