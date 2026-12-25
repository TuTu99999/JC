# Sao lưu đầy đủ ReleasePass lúc 21:00

## Tự chạy bằng Windows

Windows Task Scheduler đã có task **ReleasePass-Full-Backup-21h**, chạy **21:00 mỗi ngày theo giờ Việt Nam**. Không cần mở Codex, VS Code, web/app hay Oracle trước. Task chạy ẩn bằng `pythonw.exe` và dùng tài khoản Windows **ASUS** để đọc khóa được DPAPI bảo vệ.

Cần máy đang bật và tài khoản ASUS đã đăng nhập Windows; khóa màn hình vẫn chạy. Nếu máy tắt hoặc chưa đăng nhập đúng giờ, Windows chạy bù khi có thể; có thêm trigger một phút sau đăng nhập. Có bật WakeToRun để yêu cầu đánh thức máy ngủ, tùy chính sách nguồn của máy. Máy tắt hoàn toàn không thể sao lưu đúng lúc tắt.

Lịch Codex cũ **Sao lưu ReleasePass lúc 21h** đã được chuyển sang PAUSED để không chạy trùng. Startup của app cũng không tạo thêm lượt backup DB riêng khi cấu hình full backup đang có.

Task cho phép chạy khi dùng pin, không chạy hai bản đồng thời và thử lại tối đa 3 lần, cách nhau 10 phút khi lỗi. Thời gian tối đa một lần chạy là 2 giờ. Xem task trong **Task Scheduler → Task Scheduler Library → ReleasePass-Full-Backup-21h**.

## Những gì được giữ

- PostgreSQL ReleasePass: toàn bộ cluster riêng đã dừng sạch, các role/cấu hình/khóa và thêm một logical dump của schema nghiệp vụ để dự phòng.
- Thẻ hiện tại: `data/oracle-card/card.nvm`, manifest và bộ CAP tương ứng. Ảnh NVM chứa cả khóa riêng, trạng thái PIN, hồ sơ và biên nhận của applet.
- Toàn bộ APK blobs, fixtures, journal và các file staging của runner.
- Khóa backend, thông tin GP manager, pairing/token/cấu hình, khóa mã hóa được DPAPI bọc và khóa ký APK demo.
- Source backend/bridge/runner, scripts, docs, tests, source applet/Android demo, class host/CAP, APK demo, Oracle SDK/runtime của project và danh sách thư viện khóa phiên bản.

Không đóng gói hệ điều hành Windows, tài khoản/profile Windows, Python/Java/PostgreSQL cài ngoài project, driver PC/SC đã cài trong Windows, hay ổ đĩa Android Emulator. Các runtime hệ thống cần được cài tương thích nếu chuyển máy. Bản sao lịch sử khác và các ảnh thẻ cũ đã lưu riêng không bị dọn/xóa bởi lịch này.

## Nơi lưu và giữ bản cũ

Hai nơi chứa cùng file mã hóa:

```text
D:\JavaCard\backups\full
E:\ReleasePassBackups\full
```

| Thư mục | Giữ | Cách chọn |
| --- | --- | --- |
| `daily` | 7 bản | Bản mới nhất của mỗi ngày có sao lưu |
| `weekly` | 4 bản | Bản ngày đầu tiên thành công trong từng tuần ISO, bắt đầu thứ Hai |
| `prechange` | 7 bản | Bảy lượt gần nhất trước cập nhật chủ động |

File có dạng `rpsys-<thời gian>-<id>.rpsys`, mã hóa **AES-256-GCM**. Khóa nằm trong `data/backup-key.dpapi`, có bản đã bọc ở mỗi thư mục backup. Nội dung rõ chỉ đi vào luồng mã hóa; không tạo ZIP backup rõ trên ổ đĩa.

D và E đều là phân vùng trên **Disk 0** của laptop. Bản E tách vị trí lưu nhưng không chống được hỏng cả Disk 0. Nếu muốn bảo vệ trước hỏng ổ vật lý, chép thêm gói `.rpsys` và khóa đã bọc sang thiết bị lưu trữ khác. File DPAPI phụ thuộc tài khoản Windows hiện tại; chuyển máy/cài lại Windows cần chuẩn bị chuyển khóa có bảo vệ.

## Một lượt sao lưu diễn ra thế nào

1. Tạo cờ bảo trì; web/bridge từ chối thao tác mới bằng `503 BACKUP_IN_PROGRESS`, còn report của runner đang chạy được phép hoàn tất.
2. Dừng bridge bằng cơ chế shutdown có chờ request đang chạy; chờ các khóa thiết bị của runner được nhả rồi chặn writer DB và dừng backend. Không ép dừng ADB đang cài. Quá thời gian chờ thì báo lỗi, giữ bản cũ và khởi động lại thành phần đã dừng.
3. Đọc định danh/public key/retries của thẻ mà không nhập PIN hoặc ký. Dừng Oracle bằng supervisor để flush NVM. Dừng sạch cluster PostgreSQL riêng của ReleasePass sau khi lấy logical snapshot/dump.
4. Đóng gói file và thư mục cần thiết, ghi SHA-256 từng file vào manifest và mã hóa trực tiếp. Snapshot bao gồm cả các thư mục rỗng PostgreSQL cần khi khởi động.
5. Mở lại đúng các thành phần vốn đang bật. Nếu trước đó app/Oracle/DB đều tắt thì sau sao lưu chúng vẫn tắt. Phiên xác thực thẻ trong bộ nhớ bị xóa qua restart; người dùng kết nối và xác thực lại khi tiếp tục dùng.
6. Giải mã vào thư mục kiểm tra tạm có quyền riêng. Khởi động cluster PostgreSQL bản sao và Oracle bản sao ở cổng riêng, so mọi bản ghi/giải mã trường nhạy cảm, kiểm tra danh tính/public key/retries thẻ, kiểm tra journal SQLite và hash toàn bộ APK được DB tham chiếu. Không ghi đè môi trường gốc.
7. Chỉ sau khi khôi phục thử đạt mới lưu file hoàn chỉnh trên D và E, đối chiếu hash và dọn các bản do công cụ quản lý vượt hạn giữ. Lỗi mã hóa/khôi phục/chép E sẽ không dọn bản cũ. Thư mục kiểm tra chứa nội dung rõ được xóa sau kiểm tra.

Backup có thể khiến web/bridge tạm không phục vụ thao tác trong lúc chụp dữ liệu. Thời gian phụ thuộc dung lượng; lần chạy kiểm tra trên máy hiện tại khoảng một đến hai phút tính cả kiểm tra khôi phục. Phần kiểm tra bản sao diễn ra sau khi các dịch vụ gốc được mở lại.

Nếu tiến trình backup bị tắt giữa lúc dừng dịch vụ, `data/full-backup-maintenance.json` giữ trạng thái trước khi dừng. Lần backup sau khôi phục trạng thái đó trước khi tiếp tục. Nếu mở lại một thành phần lỗi, cờ bảo trì được giữ để không chạy hệ thống khi chưa đầy đủ; xem log trước khi can thiệp, không xóa cờ để bỏ qua kiểm tra.

## Kiểm tra kết quả

- Thành công gần nhất: `data/full-backup-last-success.json`.
- Lỗi gần nhất nếu có: `data/full-backup-last-error.json`.
- Cấu hình: `data/full-backup.json`.
- Bản task Windows đã xuất: `data/full-backup-task.xml`.
- Kết quả Task Scheduler: `LastTaskResult = 0` là tiến trình đã hoàn tất thành công. `267009` biểu thị đang chạy.

```powershell
Get-ScheduledTaskInfo -TaskName 'ReleasePass-Full-Backup-21h'
Get-Content -LiteralPath 'D:\JavaCard\data\full-backup-last-success.json'
```

Chạy ngay bằng Windows:

```powershell
Start-ScheduledTask -TaskName 'ReleasePass-Full-Backup-21h'
```

Lệnh task dùng `--due`: tránh tạo trùng nếu đã có lượt đạt hạn; chép bù E khi thiếu. Bản tạo lúc chiều không thay lượt 21:00 cùng tối đó. Muốn ép tạo một bản mới thủ công:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
& 'D:\JavaCard\.venv\Scripts\python.exe' -E -m releasepass.full_backup run
```

Kiểm tra lại file đã lưu trên E mà không dừng dịch vụ gốc:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
$backupFile = Get-ChildItem -LiteralPath 'E:\ReleasePassBackups\full\daily' -Filter '*.rpsys' |
    Sort-Object Name -Descending | Select-Object -First 1
& 'D:\JavaCard\.venv\Scripts\python.exe' -E -m releasepass.full_backup verify --file $backupFile.FullName
```

Đăng ký lại task nếu cần, chạy PowerShell với quyền quản trị dưới tài khoản Windows gốc:

```powershell
& 'D:\JavaCard\scripts\register_full_backup.ps1'
```

## Trước cập nhật và phục hồi vận hành

Dùng wrapper full backup trước lệnh cập nhật. Ví dụ cập nhật thư viện đã khóa phiên bản:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
& 'D:\JavaCard\.venv\Scripts\python.exe' -E -m releasepass.full_backup before-update -- 'D:\JavaCard\.venv\Scripts\python.exe' -m pip install -r 'D:\JavaCard\requirements.lock.txt'
```

Wrapper chỉ chạy lệnh cập nhật khi bản full backup đạt. Guard nâng schema trong `Store` vẫn tạo thêm bản DB `pre-schema` theo [BACKUP.md](BACKUP.md). Thao tác quản trị SQL trực tiếp/công cụ ngoài phải chủ động đi qua quy trình backup; không có cơ chế chặn mọi công cụ quản trị bên ngoài.

Phục hồi vận hành phải làm vào nơi cách ly bằng cả bộ cùng thời điểm, không ghép DB cũ với NVM/journal mới. Chuẩn bị runtime/driver tương thích và quyền đọc DPAPI; giữ schema vì mã hóa trường dùng schema trong AAD. Không cho hệ thống vừa phục hồi phát hành ngay: vô hiệu phiên/challenge/approval tồn đọng, đối soát deployment với Emulator thực tế và kiểm tra tính liên tục counter/PIN/khóa trước khi mở lại quyền. `verify` hiện chỉ dựng bản sao để kiểm tra rồi dọn, không tự ghi đè dữ liệu vận hành hoặc cấp lại quyền từ snapshot cũ.

Nguồn: [thiết lập Task Scheduler](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasksettingsset?view=windowsserver2025-ps), [kiểu đăng nhập của task](https://learn.microsoft.com/en-us/windows/win32/taskschd/principal-logontype), [backup PostgreSQL](https://www.postgresql.org/docs/18/backup.html).


## Dự phòng khóa backup bằng passphrase

`backup-key.dpapi` (cả bản ở `data` lẫn bản trong mỗi thư mục backup) chỉ mở được bằng đúng tài khoản Windows này. Mất ổ C, cài lại Windows hoặc chuyển máy thì mọi `.rpsys` trên D/E đều không mở được. Bản escrow giải quyết việc này mà không đổi lịch 21h (task vẫn dùng DPAPI, không cần ai nhập gì).

- `python -m releasepass.backup_escrow create` sinh passphrase ngẫu nhiên 30 ký tự Crockford base32 (150 bit, không phân biệt hoa thường), **hiện đúng một lần**, bắt gõ lại để xác nhận đã chép. Ghi `backup-key.escrow.json` vào `D:\JavaCard\backups\full` và `E:\ReleasePassBackups\full`, đọc lại cả hai bản trước khi báo thành công. `--own-passphrase` để tự đặt (tối thiểu 20 ký tự).
- Escrow = khóa backup 32 byte bọc AES-256-GCM bằng khóa dẫn xuất scrypt (N=2^17, r=8, p=1, salt 16 byte ngẫu nhiên). Passphrase **không lưu ở đâu** trong hệ thống: cất trong trình quản lý mật khẩu và một bản giấy, tách khỏi máy.
- Diễn tập định kỳ: `python -m releasepass.backup_escrow check` (nhập passphrase; báo lỗi nếu khóa backup đã đổi mà chưa tạo escrow mới).
- Máy mới/tài khoản mới: chép project và một `.rpsys` cùng `backup-key.escrow.json`, chạy `python -m releasepass.backup_escrow restore --file <escrow>`. Lệnh bọc lại khóa bằng DPAPI của tài khoản mới vào `data/backup-key.dpapi` (không ghi đè nếu đã có khóa khác), sau đó dùng `python -m releasepass.full_backup verify --file <.rpsys>` và quy trình phục hồi như thường.
- Gói `.rpsys` của stack hiện tại chứa sẵn `persistence.key` (master key giải mã `recovery_secrets`), DB dump và toàn bộ NVM/CAP, nên chỉ cần passphrase là phục hồi đủ. Mất **cả** passphrase lẫn khóa DPAPI thì không phục hồi được; đó là chủ ý.
- Gói đồng bộ của stack gốc trước cutover (`synchronized\rpstack-*.rpsys`, không phải `integration`) giữ khóa trường DB gốc dưới dạng DPAPI; trên máy mới chỉ phần khóa đó là không đọc được.