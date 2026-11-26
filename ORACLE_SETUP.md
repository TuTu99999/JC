# Oracle Java Card cho ReleasePass

Môi trường hiện tại dùng VS Code, Oracle Java Card Development Kit Tools 26.0 và Oracle Simulator 26.0. Oracle Simulator chạy nền, Windows hiển thị đầu đọc `Oracle Java Card PCSC Reader 0`.

## Cài đặt đã xác minh

| Thành phần | Vị trí hoặc thông tin |
|---|---|
| Oracle Tools | `D:\JavaCard\tools\OracleJCDK26\tools` |
| Oracle Simulator | `D:\JavaCard\tools\OracleJCDK26\simulator` |
| Tổng dung lượng hai bộ sau giải nén | 17.169.305 byte, khoảng 16,4 MiB |
| JDK hiện có | `D:\DevTools\Corretto25`, OpenJDK 25 |
| Applet target | Java Card 3.0.5, compiler `javac --release 8` |
| Native runtime | Java Card 3.2, GlobalPlatform SCP03 |
| Driver PC/SC | Oracle 26.0, Windows xác nhận thiết bị OK |
| Chữ ký catalog driver | Microsoft Windows Hardware Compatibility Publisher, hợp lệ |

Hai ZIP tải từ trang Oracle và đã đối chiếu SHA-256 với checksum Oracle cung cấp. Báo cáo máy đọc được nằm tại `build/reports/oracle-downloads.json`. Bản runtime đã provision SCP03 keys được lưu trong `data/oracle/runtime`. Các keys quản trị dev nằm trong `data/oracle/manager-secrets.json`.

Oracle cấp quyền sử dụng bộ công cụ cho phát triển, kiểm thử, tạo prototype và demo theo OTN Developer License. Các quyền sử dụng khác cần điều khoản phù hợp. [Trang tải chính thức](https://www.oracle.com/java/technologies/javacard-downloads.html), [giấy phép áp dụng](https://www.oracle.com/a/tech/docs/otn-java-developer-license-v120418.html)

## Chạy trên máy hiện tại

Từ terminal tại `D:\JavaCard`, chạy lệnh sau.

```powershell
.\.venv\Scripts\python.exe -m releasepass.dev
```

Lệnh mở Oracle Simulator, backend ở cổng 8000 và bridge ở cổng 8765. Tiến trình chạy nền với log trong `data`. Bridge dùng Windows PC/SC để giao tiếp với thẻ.

```powershell
# Trạng thái và điều khiển riêng runtime thẻ
.\.venv\Scripts\python.exe -m releasepass.oracle_runtime status
.\.venv\Scripts\python.exe -m releasepass.oracle_runtime stop
.\.venv\Scripts\python.exe -m releasepass.oracle_runtime start
```

Để xem log của chính runtime Oracle trong PowerShell hiện tại, dừng phiên đang chạy rồi dùng `--console`.

```powershell
.\.venv\Scripts\python.exe -m releasepass.oracle_runtime stop
.\.venv\Scripts\python.exe -m releasepass.oracle_runtime start --console
```

PowerShell hiển thị phiên bản Oracle Simulator và log hoạt động, đồng thời giữ lệnh chạy cho tới khi dừng runtime. Nhấn Ctrl+C để dừng và lưu thẻ. Ảnh NVM được dùng lại ở lần khởi động tiếp theo. File `tools/OracleJCDK26/simulator/runtime/bin/jcsw.exe` là chương trình dòng lệnh. Lệnh trên sử dụng bản runtime đã cấu hình tại `data/oracle/runtime/jcsw.exe` và ảnh thẻ ReleasePass.

Thẻ demo ACTIVE thuộc tài khoản `approver`. PIN và cardId nằm trong `data/demo-card.json`, password tài khoản nằm trong `data/demo-credentials.json`. Các file này là bí mật của môi trường dev. Hướng dẫn thao tác API nằm trong [DEMO.md](docs/DEMO.md).

## Build và kiểm chứng

```powershell
.\.venv\Scripts\python.exe scripts/build_card.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/probe_card.py --hmac-mode on-card-sha256
.\.venv\Scripts\python.exe scripts/check_demo_restart.py
```

`setup_oracle.py` provision bản runtime dev bằng Configurator chính thức và biên dịch Java client dùng AMService. Trên máy mới, giải nén hai bộ vào các thư mục tương ứng, chạy `scripts/setup_oracle.py` và cài driver theo tài liệu Oracle bằng quyền administrator. Công cụ driver trả exit code 1 cả khi thành công trong bản đã thử, cần đối chiếu thông báo và trạng thái thiết bị Windows. [Hướng dẫn driver Oracle](https://docs.oracle.com/en/java/javacard/3.2/jcdksu/windows--install-pcsc-driver-optional.html)

## Giữ trạng thái thẻ

Ảnh NVM nằm trong `data/oracle-card/card.nvm`. Lần khởi tạo thẻ đầu tiên cài CAP và lưu manifest. Những lần chạy tiếp theo dùng `-i`/`-o` để nạp/lưu cùng ảnh thẻ. File lock giữ một chủ ghi, manifest đối chiếu fingerprint nội dung CAP.

Ảnh thiếu/hỏng hoặc CAP thay đổi sẽ dừng khởi động để xử lý phục hồi hoặc migration có quản trị. Khi phát triển applet mới, cần chuẩn bị ảnh thẻ mới hoặc quy trình migration, rồi cấp thẻ theo registry. Giữ cùng bộ ảnh NVM và keys quản trị khi sao lưu môi trường.

Đã kiểm tra qua các process khác nhau, cùng khóa ký vẫn xác minh được sau restart, PIN retries và trạng thái khóa vẫn giữ, counter tiếp tục tăng. Bài thử dừng process đột ngột sau một lần sai PIN cũng giữ được số lượt còn lại. Bằng chứng nằm trong `build/reports/pytest.xml`, `oracle-live-persistence.json` và `oracle-demo-restart.json`.

## Chuyển applet phase 3–6

Nâng bản chính sách PIN cần CAP có pinGeneration và fingerprint PIN trước. Ảnh trước lần nâng này ở data/oracle-card-pre-pin-policy-20261108. Bản sao nhất quán cùng CAP/source/database/12 biên nhận/hồ sơ ở backups/pin-policy-20261108-160332. Ảnh đang chạy dùng CAP mới, giữ PIN demo và khôi phục hồ sơ. Chi tiết ở docs/PIN_POLICY.md.

Ngày 08/11/2026 bổ sung tự rollover cặp khóa ký theo hạn. Hướng dẫn hiện hành ở docs/KEY_LIFECYCLE.md. Bản CAP cũ tương ứng ảnh thẻ trước rollover được giữ tại data/backups/pre-key-rotation-build; ảnh NVM cũ tại data/oracle-card-pre-key-rotation-20261108, bản sao nhất quán/CAP/source/DB và 18 biên nhận tại backups/key-rotation-20261108-124526. PIN demo giữ nguyên khi cấp ảnh schema mới. Tự rollover sau đó đã đạt qua Windows PCSC, giữ dữ liệu trên cùng thẻ và qua restart. Không đổi manifest của ảnh cũ để ép chạy CAP mới.

Do thêm cấu trúc encrypted storage và counter, ảnh thẻ phase 2 đã được giữ tại data/oracle-card-phase2-preserved. CAP cũ được lưu ở data/backups/phase2-card-build. Ảnh mặc định data/oracle-card/card.nvm là thẻ đã cấp lại qua registry bằng keyVersion mới. Kết quả lưu hồ sơ/receipt/PIN sau restart và fault injection nằm trong tests/test_oracle_phase34.py. Codec APDU nghiệp vụ P1=01 có trong docs/PHASE34.md.
