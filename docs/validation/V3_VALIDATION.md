# Nghiệm thu nâng thẻ demo ReleasePass lên V3

Ngày nghiệm thu: 26/11/2026. Môi trường: Windows, Oracle JCDK Simulator 26.0, PCSC T=1, PostgreSQL mã hóa và Android Emulator Pixel_7.

## Kết quả

| Phần | Kết quả |
| --- | --- |
| Applet V3 và rà soát logic | 51 test qua, gồm 10 ca cắt tiến trình và một test 200 APDU sai cấu trúc |
| Backend phát hành/deployment và trang demo | 37 test qua |
| Backend/bridge V3 với applet | 3 test qua bằng database test SQLite và 3 test tương đương trên schema PostgreSQL mã hóa riêng |
| Backup | 20 test thường qua; test phục hồi toàn bộ 32 bảng trên PostgreSQL chạy riêng và qua |
| PIN policy tương thích V2 | Hai ca bridge/jCardSim và native Oracle qua khi dùng CAP V2 test riêng |
| Giao diện JavaScript | 4 test unit qua; ca native UI tùy chọn không chạy lại trong lần này |
| Migration thẻ đang dùng | Qua: backup mã hóa D/E, giữ ảnh/CAP V2, cấp CardId/key V3 mới, giữ PIN/hồ sơ, giữ public key/lịch sử cũ |
| Nhận hạn mức thật | Admin cấp 100, owner PIN/ECC nhận một lần; biên nhận được xác minh và ghi ledger |
| E2E Oracle/PCSC/HTTP/ADB thật | Qua: ký/cài v1 → ký/cài v2 → ký rollback/cài v1; ký hủy và chặn cài lượt đã hủy |
| Hạn mức E2E | Sau 4 quyết định duyệt mới: 100 còn 96; ký hủy không trừ thêm; tổng lô thẻ có 6 receipt gồm khoản cấp |

Các test lỗi tìm được khi phát triển đã được sửa và chạy lại. Bộ test V2 cũ cần CAP V2 riêng, không dùng CAP V3 để chạy các fixture ký V1. Source V2 được giữ trong `card/legacy-v2/src` để build và hồi quy; applet vận hành dùng `card/src` V3.

## Bằng chứng trên máy phát triển

`build/reports/card-v3-summary.json` và các XML audit chứa fingerprint CAP/source cùng các ca mất điện. `card-v3-upgrade.json` ghi migration và vị trí phục hồi. `phase36-live.json` ghi các job cài/rollback và hash file quan sát. Các báo cáo local có định danh môi trường nên không đưa nguyên thư mục build/data lên repo.

## Phạm vi còn lại

Giao diện web/Android được giữ nguyên. Chưa triển khai duyệt hai người, phân tích chênh lệch quyền APK hoặc freeze project; các phần này vẫn là yêu cầu bàn giao sản phẩm. Đã có ràng buộc group/policy/context trong chữ ký V3 nhưng demo dùng chính sách một người. Ảnh mã hóa lưu trên thẻ; chưa đồng bộ ảnh lên backend và chưa có bộ chuẩn hóa ảnh đầy đủ ở bridge. Oracle trên laptop không thay thế phần cứng chống trích xuất/rollback NVM.

Các khóa/PIN/token/database/NVM/backup và Oracle/JDK binaries không nằm trong repo. Máy mới phải cài môi trường và khởi tạo secret riêng trước khi chạy. Chi tiết [CARD_V3](../CARD_V3.md), [setup Oracle](../../ORACLE_SETUP.md), [PostgreSQL](../POSTGRESQL.md), [demo](../DEMO.md).
