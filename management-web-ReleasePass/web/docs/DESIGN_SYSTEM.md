# Hướng thiết kế ReleasePass

UI UX Pro Max 2.15.0 đề xuất Minimalism & Swiss Style cho màn hình quản trị. ReleasePass áp dụng bố cục lưới gọn, độ tương phản rõ, nền slate sáng và bề mặt trắng. Phase 0 đặt token màu và trang khởi động. Bố cục đăng nhập, điều hướng và dashboard bắt đầu ở Phase 1.

- Typography ưu tiên Inter nếu có sẵn trên máy, tiếp theo là system UI. Nhãn và văn bản nghiệp vụ hỗ trợ tiếng Việt.
- Dùng slate cho nội dung, xanh đậm cho hành động chính. Trạng thái luôn có nhãn, với màu là tín hiệu bổ sung.
- Trường nhập có nhãn hiển thị. Lỗi validation gắn vào từng trường. Focus bàn phím phải rõ ở mọi phần tử tương tác.
- Dùng Lucide cho icon chức năng. Nút chỉ có icon cần tên truy cập. Giao diện hỗ trợ bàn phím và không phụ thuộc vào hover.
- Kiểm tra layout tối thiểu tại 768px và 1280px khi các màn hình được triển khai.
