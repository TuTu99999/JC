# Phân trang toàn bộ web

Mặc định 10 mục mỗi trang. Từ 11 mục mới hiện điều hướng; 10 mục hoặc ít hơn không hiện thanh chuyển trang. Áp dụng cùng quy tắc cho bảng desktop và danh sách mobile.

## Các vùng đã rà soát

| Vùng | Danh sách |
|---|---|
| Quản trị | Tài khoản, dự án, thành viên/vai trò, thẻ, khóa theo phiên bản, lịch sử thẻ, khoản cấp hạn mức, audit, thiết bị, runner, chính sách môi trường |
| Developer | Kho APK, yêu cầu phát hành, lịch sử/rollback và sự kiện từng yêu cầu |
| Approver | Hàng chờ duyệt, các lượt duyệt/hủy, khoản cấp chờ nhận, giao dịch hạn mức, biên nhận lưu trữ |
| Triển khai | Danh sách triển khai, lịch sử thiết bị, các lượt chưa rõ kết quả cần đối soát |
| Danh sách phụ | Approver chưa có thẻ trên dashboard, quyền APK trong bảng so sánh |

Menu điều hướng, biểu đồ, thông tin của một hồ sơ và các lựa chọn trong ô select là điều khiển nhập liệu/thông tin đơn, không chia thành trang bản ghi. Tổng hợp trên dashboard và kiểm tra quyền/busy/quorum vẫn tính trên toàn bộ dữ liệu, không tính riêng trang đang xem.

## Cách hoạt động

- `src/lib/pagination.ts` định nghĩa mốc mặc định 10.
- `DataTable`, `ReadTable` dùng chung `Pagination`; các bảng nhận nguyên danh sách tự chia trang.
- `PaginatedItems` áp dụng cho timeline, danh sách và thẻ thông tin không dùng bảng.
- Tài khoản, APK, yêu cầu, triển khai, khoản cấp Admin, giao dịch và biên nhận giữ phân trang phía server bằng API sẵn có; không phân trang hai lần. Các endpoint không trả tổng số lấy dư một mục để xác định còn trang tiếp, tránh hiện trang rỗng khi tổng số đúng 10/20 mục.
- Khi đổi tìm kiếm/bộ lọc, về trang đầu. Danh sách phía client bị xóa hết trang cuối sẽ lùi về trang hợp lệ. Polling không tự đưa về trang đầu khi phạm vi lọc giữ nguyên.
- Biên nhận cố định 10 mục, không còn lựa chọn 25/50/100. Mục số sự kiện audit tải về giới hạn dữ liệu truy vấn; mỗi trang hiển thị vẫn là 10 sự kiện.
- Không đổi hợp đồng API, nghiệp vụ thẻ, phân quyền, app Android hoặc dữ liệu trong DB.

## Kiểm chứng

- Unit kiểm tra 0/1/10 mục không có pager; 21 mục không thiếu/trùng qua ba trang; đổi bộ lọc, danh sách thu nhỏ và giữ thứ tự sắp xếp.
- API/UI unit kiểm tra 10/11/20/21 APK, offset 0/10/20 và limit 11, không chuyển sang trang thừa.
- Playwright kiểm tra 21 tài khoản, bộ lọc và các trang 10/10/1 ở 1440px và 390px; chạy lại các E2E nghiệp vụ hiện có.
- Kiểm tra đọc trên web thật: tài khoản/thẻ/audit có 10 dòng, đi tiếp rồi quay lại được; dự án hiện có 4 mục nên không hiện pager. Bằng chứng cục bộ `.runtime/pagination-live-report.json` và `.runtime/pagination-live-audit.png`.

Kết quả cuối ngày 14/12/2026: lint/typecheck/build đạt, **109 unit đạt**. E2E có **67 ca đạt**: 66 ca đạt trong lượt đầy đủ, một ca bố cục 1440px/200% mất phiên được chạy lại riêng và đạt. Hai ca phân trang mới ở desktop/mobile đều đạt. Build còn cảnh báo kích thước chunk JS lớn hơn 500 kB.
