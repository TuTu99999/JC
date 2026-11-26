# Sao lưu PostgreSQL thủ công và trước nâng schema

## Lịch và nơi lưu

Lịch vận hành hiện tại là **full backup 21:00 mỗi ngày bằng Windows Task Scheduler**, không cần Codex, gồm cả thẻ Oracle/APK/runner/khóa/source. Xem [FULL_BACKUP.md](FULL_BACKUP.md). Lịch Codex trước đây đã tắt. Tài liệu này mô tả module backup riêng PostgreSQL còn được giữ để chạy thủ công và bảo vệ trước nâng schema.

| Loại | Số bản giữ | Cách chọn |
| --- | --- | --- |
| Hằng ngày | 7 | Bản mới nhất của từng ngày có chạy backup |
| Hằng tuần | 4 | Bản ngày đầu tiên tạo thành công trong từng tuần ISO, bắt đầu thứ Hai |
| Trước cập nhật / nâng schema | 7 | Bảy bản gần nhất, tách khỏi bản ngày/tuần |

Hai nơi lưu chứa cùng bản mã hóa:

- `D:\JavaCard\backups\postgresql`
- `E:\ReleasePassBackups\postgresql`

Các thư mục con là `daily`, `weekly`, `prechange`. File có dạng `rpdb-<thời gian>-<id>.rpbak`. Các backup lịch sử của thẻ/migration trong những thư mục khác được giữ nguyên.

Đã kiểm tra trên máy này: **D và E đều thuộc Disk 0**, lần lượt là partition 5 và 4. Bản trên E giúp tách vị trí lưu nhưng không bảo vệ khi Disk 0 hỏng. Muốn có thêm bản chống hỏng ổ vật lý cần chép gói mã hóa và khóa đã bọc sang ổ ngoài/thiết bị lưu trữ khác.

## Mã hóa và kiểm tra mỗi bản

1. Giữ một transaction chỉ đọc ở mức REPEATABLE READ, xuất snapshot PostgreSQL và thống kê digest tất cả bản ghi trong schema `releasepass`.
2. `pg_dump` dùng đúng snapshot đó để tạo custom archive. Database vẫn phục vụ web/app trong lúc sao lưu.
3. Gói archive, manifest và khóa mã hóa trường database bằng AES-256-GCM, nonce ngẫu nhiên mới. Dump và khóa rõ chỉ được xử lý trong bộ nhớ của tiến trình.
4. Giải mã kiểm tra, dùng `pg_restore` nạp vào **database tạm tên ngẫu nhiên**, đối chiếu số bảng, số dòng, digest của mọi bảng và giải mã các trường nhạy cảm bằng khóa trong gói. Database tạm được xóa sau kiểm tra; không ghi đè database đang chạy.
5. Ghi file mã hóa vào D và E bằng file tạm rồi đổi tên; đọc lại và đối chiếu hai bản. Chỉ sau đó mới dọn bản cũ theo chính sách.

Khóa backup độc lập với khóa AES của database, nằm trong `data/backup-key.dpapi`, được Windows DPAPI bảo vệ theo tài khoản Windows hiện tại. Một bản khóa đã bọc được lưu ở mỗi thư mục backup. Các file `.rpbak` không chứa mật khẩu PostgreSQL rõ.

Để giải mã trên máy/tài khoản Windows khác cần quy trình chuyển khóa có bảo vệ; chép file DPAPI sang máy mới chưa đủ. Giữ quyền truy cập tài khoản Windows và khóa khi chuẩn bị cài lại máy.

Nếu E không ghi được, lần backup báo lỗi và không dọn bản cũ. Có thể đã có bản mới hợp lệ ở D, nhưng chỉ báo thành công khi đủ hai bản. Báo cáo thành công tại `data/backup-last-success.json`, lỗi gần nhất tại `data/backup-last-error.json`. Báo cáo không chứa mật khẩu hoặc nội dung nghiệp vụ rõ. Khi có cấu hình full backup, startup không chạy thêm lượt backup DB riêng.

## Chạy thủ công và kiểm tra

Chạy từ PowerShell:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
& 'D:\JavaCard\.venv\Scripts\python.exe' -E -m releasepass.database_backup run
```

Lệnh dành cho lịch tự động hoặc kiểm tra chạy bù:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
& 'D:\JavaCard\.venv\Scripts\python.exe' -E -m releasepass.database_backup run --due
```

Một bản thủ công tạo lúc chiều không thay thế lượt sao lưu 21:00 tối cùng ngày. Nếu đã có lượt đạt hạn, `--due` kiểm tra/chép bù bản ở E khi thiếu rồi trả `already_backed_up`.

Kiểm tra khôi phục lại một file đã lưu mà không thay đổi database chính:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
$backupFile = Get-ChildItem -LiteralPath 'D:\JavaCard\backups\postgresql\daily' -Filter '*.rpbak' |
    Sort-Object Name -Descending | Select-Object -First 1
& 'D:\JavaCard\.venv\Scripts\python.exe' -E -m releasepass.database_backup verify --file $backupFile.FullName
```

## Trước cập nhật và thay cấu trúc

Khi `Store` sắp áp dụng cấu trúc PostgreSQL, hệ thống đối chiếu fingerprint mã schema/adapter với lần đã khởi tạo thành công. Nếu đổi, phải tạo và kiểm tra bản `pre-schema` trên cả hai ổ trước khi chạy DDL. Backup lỗi sẽ chặn thay đổi. Marker `data/backup-schema-version.json` chỉ cập nhật sau khi transaction schema thành công. Schema test riêng được loại khỏi cơ chế vận hành này.

Dùng wrapper khi cập nhật ứng dụng hoặc chạy công cụ migration riêng. Ví dụ cập nhật các thư viện đã khóa phiên bản:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
& 'D:\JavaCard\.venv\Scripts\python.exe' -E -m releasepass.database_backup before-update -- 'D:\JavaCard\.venv\Scripts\python.exe' -m pip install -r 'D:\JavaCard\requirements.lock.txt'
```

Wrapper chỉ chạy lệnh sau `--` khi backup `pre-update` thành công. Việc sửa SQL trực tiếp trong pgAdmin hoặc cập nhật bằng công cụ khác phải chủ động đi qua bước này; ứng dụng không chặn được mọi lệnh quản trị bên ngoài. Dừng nhận deployment mới và xử lý job đang chạy trước khi nâng schema theo quy trình bàn giao.

## Phạm vi phục hồi

Bản do module `database_backup` tạo gồm schema PostgreSQL `releasepass`, toàn bộ dữ liệu trong schema và khóa AES để đọc các trường database. Đây là bản DB riêng; **full backup định kỳ hiện đã bao gồm NVM/APK/runner/khóa/source** theo [FULL_BACKUP.md](FULL_BACKUP.md).

Chức năng `verify` chỉ phục hồi vào database tạm để kiểm tra. Phục hồi vận hành cần môi trường cách ly, giữ tên schema vì AAD gắn với schema, đối soát trạng thái thẻ/runner và vô hiệu quyền tồn đọng theo PHASE7.md. Không dùng database cũ để cấp lại approval đã tiêu thụ. Không tự động thay database chính bằng bản cũ.

Nguồn chính thức: [pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html), [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html).
