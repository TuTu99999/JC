# PostgreSQL và mã hóa dữ liệu ReleasePass

> Kết nối đang dùng cho web 5173/backend 8001: **PostgreSQL 17, host 127.0.0.1, port 55433, database releasepass_original, user releasepass**. Server pgAdmin đã được cập nhật theo cấu hình này. Phần cổng 55432 bên dưới mô tả DB nguồn trước khi chuyển backend; xem [cấu hình hiện hành](../management-web-ReleasePass/docs/ORIGINAL_SYNC.md#kết-nối-pgadmin-hiện-hành).

Database chính đã chuyển sang PostgreSQL 18.4 ngày 24/11/2026. Có 1.219 bản ghi ở 28 bảng tại thời điểm chuyển, được đối chiếu số lượng và SHA-256 của nội dung sau khi giải mã. Database của runner tiếp tục là SQLite cục bộ để ghi journal cài đặt.

## Kết nối trên laptop

| Thuộc tính | Giá trị |
| --- | --- |
| Host | `127.0.0.1` |
| Port | `55432` |
| Database | `releasepass` |
| Schema | `releasepass` |
| User | `releasepass` |
| Cấu hình backend | `data/database.json` |
| Thư mục cluster | `data/postgres/cluster` |
| PostgreSQL tools | `E:/PostgreSQL/bin` |

Cluster ReleasePass dùng tài khoản riêng có quyền sở hữu database, đăng nhập SCRAM-SHA-256. Backend dùng psycopg 3. Các transaction ghi sử dụng advisory lock theo schema để giữ thứ tự xử lý cấp quyền, hủy duyệt và commit khi có nhiều yêu cầu đồng thời. Read Committed kết hợp lock này bảo toàn các thao tác kiểm tra rồi cập nhật vốn được tuần tự hóa trong SQLite.

Các launcher `releasepass.dev`, `scripts/open_lab.py` và `scripts/open_android.py` đọc cấu hình database đã kích hoạt. Khi khởi động dịch vụ, PostgreSQL riêng được bật trước backend. Cấu hình PostgreSQL thiếu hoặc khóa không đọc được làm khởi động thất bại, yêu cầu sửa cấu hình hoặc khôi phục khóa.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' -m releasepass.postgres_runtime status
& 'D:\JavaCard\.venv\Scripts\python.exe' -m releasepass.postgres_runtime start
```

## Xem bằng pgAdmin

Đã đăng ký nhóm **ReleasePass**, server **ReleasePass PostgreSQL** trong pgAdmin hiện có. Server dùng địa chỉ và tài khoản ở bảng trên. Password command gọi `scripts/pgadmin_password.py` để giải mã thông tin kết nối bằng Windows DPAPI, kết quả được pgAdmin nhận trong bộ nhớ.

Command dùng Python với tùy chọn `-E`, bỏ qua các biến môi trường Python do pgAdmin truyền vào. Sau khi sửa cấu hình server từ bên ngoài, mở lại pgAdmin để loại bỏ bản cấu hình kết nối đã cache. Giữ các truy vấn đang soạn khi chương trình hỏi lưu.

```text
"D:\JavaCard\.venv\Scripts\python.exe" -E "D:\JavaCard\scripts\pgadmin_password.py"
```

Lệnh này dành cho password command của pgAdmin. Cấu hình server được xuất tại `data/postgres/pgadmin-servers.json`, chứa đường dẫn helper và thông tin kết nối.

## Phạm vi mã hóa

Backend mã hóa bằng AES-256-GCM trước khi gửi các trường sau vào PostgreSQL.

| Bảng | Trường mã hóa |
| --- | --- |
| `user_profiles` | `profile` |
| `release_requests` | `reason` |
| `cards` | `reason` do người dùng nhập |
| `audit` | `details` |
| `api_idempotency` | `response` |
| `deployments` | `detail` do người dùng/runner cung cấp |

Mỗi lần ghi sinh nonce 12 byte mới. AAD gắn ciphertext với schema, tên bảng, tên cột và định danh bản ghi. Thay byte ciphertext, đổi khóa hoặc chép dữ liệu mã hóa sang bản ghi khác làm kiểm tra GCM thất bại. Các mã hệ thống cố định như `REPLACED`, `PIN_CHANGE_REQUIRED` có thể được lưu rõ để mô tả trạng thái.

Metadata nghiệp vụ gồm ID, thời gian, trạng thái, fingerprint, hash APK và public key tiếp tục phục vụ truy vấn. Mật khẩu tài khoản dùng scrypt với salt. Đây là mã hóa trường dữ liệu tại tầng ứng dụng. Mã hóa toàn bộ ổ đĩa, file PostgreSQL và bảo vệ metadata là phạm vi cấu hình lưu trữ của hệ điều hành.

Khóa AES ngẫu nhiên 32 byte và thông tin kết nối được Windows DPAPI bảo vệ theo tài khoản Windows hiện tại, lưu trong `data/postgres/database-key.dpapi` và `connection.dpapi`. Khóa mã hóa database độc lập với PIN và khóa AES của thẻ. Khi triển khai sang tài khoản hoặc máy khác cần chuẩn bị quy trình chuyển khóa. Sao chép các file DPAPI riêng lẻ sang máy mới chưa đủ để mở khóa.

## Chuyển dữ liệu và bản sao trước chuyển

`releasepass.database_migration` lấy snapshot nhất quán từ SQLite, nhập theo thứ tự khóa ngoại, mã hóa trường nhạy cảm rồi đối chiếu tất cả bản ghi. Cấu hình được kích hoạt sau khi đối chiếu thành công. Bản sao SQLite được mã hóa AES-GCM trước khi lưu vào `backups/postgres-migration-20261124-171859/releasepass.sqlite.aesgcm`, kèm bản khóa đã được DPAPI bọc và báo cáo.

Sau khi người dùng xác nhận, bản sao này đã được giải mã tạm, kiểm tra bằng SQLite và đối chiếu dữ liệu trước khi xóa file SQLite chính cũ cùng WAL/SHM. Marker `data/postgres-required` yêu cầu backend sử dụng cấu hình PostgreSQL. Báo cáo ở `build/reports/postgres-migration.json`.

Các bản sao lịch sử tạo trước lần chuyển này giữ định dạng của thời điểm tạo. Bản sao migration phục vụ phục hồi có quản trị. Khi phục hồi dữ liệu cũ cần vô hiệu quyền tồn đọng và đối soát deployment như quy trình PHASE7.md. Lịch hiện tại là full backup mã hóa lúc 21:00 mỗi ngày bằng Windows Task Scheduler, giữ 7 bản ngày và 4 bản tuần trên D/E; xem [FULL_BACKUP.md](FULL_BACKUP.md).

## Sao lưu PostgreSQL hiện hành

Backup định kỳ dùng `releasepass.full_backup`: dừng nhất quán backend/bridge/Oracle/cluster PostgreSQL riêng, mã hóa và kiểm tra khôi phục DB/NVM/runner/APK trước khi lưu D/E và dọn bản cũ. Chi tiết ở [FULL_BACKUP.md](FULL_BACKUP.md). Module `database_backup` vẫn tạo logical backup riêng cho thao tác thủ công và guard nâng schema theo [BACKUP.md](BACKUP.md).

Với bản sao toàn môi trường theo PHASE7.md, dừng backend/bridge, giải quyết job đang chạy, dừng Oracle để lưu NVM và dừng PostgreSQL bằng lệnh sau trước khi sao chép cluster.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' -m releasepass.postgres_runtime stop
```

Sao lưu cùng bộ `data/postgres`, `data/database.json`, `data/postgres-required`, APK blobs, journal runner, ảnh Oracle, CAP và các khóa/cấu hình tương ứng. Khởi động lại bằng `releasepass.dev`. Dùng cùng phiên bản PostgreSQL tương thích khi phục hồi file cluster. Với logical backup có thể dùng `pg_dump`/`pg_restore`, cần giữ khóa mã hóa để backend đọc lại các trường và giữ cùng schema trong AAD.

## Bằng chứng kiểm tra

- `postgres-migration.json` ghi số lượng và digest từng bảng.
- `postgres-encryption.xml` kiểm tra mã hóa, nonce, chống sửa/đổi bản ghi, khóa sai và migration retry.
- `postgres-workflows.xml` và `postgres-pin-policy.xml` kiểm tra ký, cài đồng thời, revoke/commit, rollback, key rollover và chu kỳ PIN. Bản chạy PIN cuối đã sửa mã hệ thống `PIN_CHANGE_REQUIRED`.
- `postgres-live.json` xác nhận backend dùng PostgreSQL, dữ liệu lưu đã mã hóa và xác thực/đọc hồ sơ trên Oracle qua Windows PC/SC thành công.
- `pgadmin-connection.json` xác nhận password command chạy dưới môi trường Python của pgAdmin và kết nối database thành công.

Chạy kiểm thử bằng các schema tạm riêng.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' -m pytest tests/test_backend.py tests/test_postgres.py tests/test_releases.py tests/test_deployments.py tests/test_key_lifetime.py tests/test_key_rotation.py tests/test_pin_policy.py --postgres-config 'D:\JavaCard\data\postgres\database.json' -q
```
