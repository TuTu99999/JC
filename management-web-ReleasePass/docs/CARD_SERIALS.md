# Card ID do hệ thống cấp

Thẻ mới dùng Card ID thật dạng `RP-2026A-0001`, thay cho UUID ngẫu nhiên. Đây là khóa định danh lưu trong database, ticket và vùng identity trên thẻ, không phải nhãn trang trí.

| Phần | Quy tắc |
| --- | --- |
| `RP` | ReleasePass |
| `2026` | Năm cấp, tính theo giờ Việt Nam |
| `A` | Lô trong năm, A đến Z |
| `0001` | Số trong lô, 0001 đến 9999 |

Sau `RP-2026A-9999` là `RP-2026B-0001`; năm 2027 bắt đầu `RP-2027A-0001`. Hết lô Z trong một năm thì từ chối cấp thêm, không quay vòng. Admin không nhập hoặc sửa mã. Backend cấp mã khi tạo enrollment; enrollment đã lưu vẫn giữ số đã cấp dù hết hạn, bị hủy hoặc thẻ bị thu hồi. Transaction thất bại hoàn toàn có thể trả lại số chưa từng được công bố.

## Tương thích và lưu trữ

- Thẻ UUID đã cấp giữ nguyên ID, khóa, PIN, dữ liệu và lịch sử. Không đổi ID cũ vì nó đã nằm trong bằng chứng ký và các liên kết dữ liệu.
- Vùng Card ID trên applet vẫn dài 16 byte: serial 13 byte ASCII và 3 byte NUL; UUID cũ vẫn dùng nguyên 16 byte trước đây. Applet đối chiếu cả 16 byte và lưu persistent identity vào NVM. Không phải nạp lại CAP hoặc tạo lại thẻ cũ.
- Đổi PIN, thay khóa và kết nối lại không đổi Card ID. Slot/đường dẫn ảnh Oracle, tài khoản, yêu cầu và giao dịch vẫn dùng UUID riêng.
- `card_serial_counters` và thao tác cấp enrollment nằm trong cùng transaction PostgreSQL; UPSERT khóa dòng theo năm để chống trùng khi cấp đồng thời. Migration `0019` chỉ thêm bảng đếm, không sửa thẻ hiện có. Không hỗ trợ hạ migration xóa bảng đếm để tránh cấp lại số cũ.
- Card ID không phải bí mật và không thay thế PIN, chữ ký, kiểm tra chủ thẻ hay phân quyền. Khóa, nonce và token vẫn được tạo ngẫu nhiên an toàn.
- Counter phải được sao lưu cùng DB. Khi khôi phục DB cũ, phải đối soát các thẻ phát hành sau mốc backup trước khi mở cấp thẻ; không tự xóa hoặc đặt lại counter.

Nguồn cấp mới là backend hiện hành trong repo này, cổng 8001. Backend demo cũ ở thư mục gốc `releasepass/backend.py` là stack cũ, không dùng để cấp thẻ cho web/app hiện hành; thư viện APDU gốc vẫn tương thích cả hai dạng ID để bridge giao tiếp Oracle.

## Kiểm chứng

Đã kiểm tra cấp đồng thời 20 số khác nhau, chuyển lô/năm, giới hạn dải và rollback transaction. Trên Oracle với ảnh thẻ tạm: cấp serial, xác thực, hồ sơ/ảnh, nhận hạn mức, ký/triển khai, biên nhận, thay khóa, đổi/khôi phục PIN và chạy lại simulator đều đạt. Thẻ demo cũ không được đổi ID hay PIN trong kiểm thử này.
