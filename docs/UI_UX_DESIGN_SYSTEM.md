# ReleasePass — Quy chuẩn thiết kế UI/UX chung

Phiên bản 1.0 · 06/12/2026 · Trạng thái: **thiết kế đề xuất, chỉ tài liệu**. Chưa áp dụng giao diện này vào web hoặc APK. Đọc cùng [thiết kế web](WEB_UI_UX_SPEC.md), [thiết kế Android](ANDROID_UI_UX_SPEC.md) và [ma trận quyền](ROLE_SPEC_3.md).

## 1. Định hướng

ReleasePass là công cụ làm việc: người dùng cần biết việc nào đang chờ, ai chịu trách nhiệm và bước tiếp theo. Phong cách thống nhất: nền sáng, chữ rõ, xanh ngọc làm màu hành động, xanh đậm cho điều hướng. Hình khiên/thẻ chỉ làm nhận diện; không dùng hiệu ứng quét NFC hoặc vân tay để mô tả Oracle giả lập.

Mục tiêu thiết kế:

- Người mới nhận ra vai trò và dự án hiện tại ngay ở đầu màn hình.
- Một màn hoặc một bước có một hành động chính; thao tác nguy hiểm tách khỏi thao tác thường dùng.
- Tên người, dự án, APK và thiết bị là nhãn chính. UUID/hash đặt ở chi tiết có nút sao chép.
- Tách nghiệp vụ khỏi chẩn đoán: không hiển thị JSON/APDU dài làm nội dung chính.
- Web và Android dùng cùng thuật ngữ/trạng thái, nhưng có bố cục riêng phù hợp thiết bị.
- Không thêm quyền hoặc bỏ điều kiện bảo mật chỉ để giảm số bước.

## 2. Phạm vi và thứ tự ưu tiên tài liệu

| Tài liệu | Trách nhiệm |
|---|---|
| `ROLE_SPEC_3.md` | Quyền và điều kiện nghiệp vụ bắt buộc |
| `WEB_ARCHITECTURE_3_ROLES.md`, `APP_ARCHITECTURE_3_ROLES.md` | Chức năng và tích hợp |
| Tài liệu này | Màu, chữ, thành phần, quy tắc phản hồi và ngôn ngữ |
| `WEB_UI_UX_SPEC.md`, `ANDROID_UI_UX_SPEC.md` | Bố cục và luồng màn hình thiết kế mới |
| OpenAPI backend + hợp đồng bridge | API/schema và hành vi thật khi xây giao diện |

Đây là yêu cầu bàn giao, không xác nhận mọi cách bố trí/đường dẫn con đã có trong sản phẩm. Không tự tạo API giả để khớp bản vẽ. Nếu thiếu API, ghi rõ nhu cầu, giữ trạng thái “chưa hỗ trợ”, và thống nhất hợp đồng trước khi làm chức năng đó.

## 3. Hệ màu

Ưu tiên giao diện sáng trong đợt đầu; chưa yêu cầu dark mode toàn ứng dụng. Màu tối chỉ dành cho thanh điều hướng web và vùng mã/log mở rộng.

| Token | Giá trị | Sử dụng |
|---|---|---|
| `canvas` | `#F6F8FB` | Nền trang |
| `surface` | `#FFFFFF` | Bảng, form, dialog |
| `surface-subtle` | `#F1F5F9` | Phần phụ, tiêu đề nhóm, skeleton |
| `nav-background` | `#0F172A` | Sidebar web |
| `text-primary` | `#0F172A` | Tiêu đề và nội dung chính |
| `text-secondary` | `#475569` | Mô tả, metadata |
| `text-muted` | `#596B80` | Thời gian và ghi chú phụ |
| `border` | `#CBD5E1` | Đường chia và viền card trang trí |
| `control-border` | `#7C8DA3` | Viền ô nhập/control cần phân biệt với nền |
| `focus-ring` | `#1D4ED8` | Viền focus 3px, cách control 2px; trên sidebar tối dùng `#5EEAD4` |
| `primary` | `#0F766E` | Nút chính, mục đang chọn |
| `primary-hover` | `#115E59` | Hover/pressed |
| `primary-soft` | `#F0FDFA` | Nền mục đang chọn, thông tin thẻ |
| `info` | `#1D4ED8` | Chờ/xử lý/thông tin, chữ trên nền `#EFF6FF` |
| `success` | `#166534` | Kết quả thành công, chữ trên nền `#F0FDF4` |
| `warning` | `#92400E` | Sắp hết hạn/cần chú ý, nền `#FFFBEB` |
| `danger` | `#B91C1C` | Lỗi/thu hồi/xác nhận nguy hiểm, nền `#FEF2F2` |
| `disabled-background` | `#E2E8F0` | Nút bị khóa, chữ `#64748B` |

Nút chính dùng chữ trắng trên `primary`. Chữ bình thường cần tỷ lệ tương phản tối thiểu 4,5:1; chữ lớn 3:1. Kiểm tra cả trạng thái hover, focus, lỗi và badge trước nghiệm thu. Không dùng màu xanh/đỏ đơn lẻ để diễn đạt kết quả: luôn có chữ và biểu tượng.

## 4. Chữ, khoảng cách và hình khối

| Thành phần | Web | Android |
|---|---|---|
| Font | Be Vietnam Pro đang có trong dự án; fallback sans-serif | Font hệ thống có tiếng Việt; dùng `sp`, theo cỡ chữ hệ thống |
| Tiêu đề trang | 28px/36px, 700 | 24sp/32sp, 700 |
| Tiêu đề khu vực | 18px/26px, 600 | 18sp/26sp, 600 |
| Nội dung | 14–16px, line-height 1,5 | 16sp/24sp |
| Metadata | 12–13px, không dùng cho thông tin quyết định | 12–14sp |
| Hash/APDU | Font monospace 12–13px | Font monospace, cho cuộn và sao chép |

- Dùng thang khoảng cách `4, 8, 12, 16, 24, 32, 48`. Web padding vùng nội dung 24–32px; Android 16dp.
- Card/form bo 16px; ô nhập/nút 10–12px; badge trạng thái bo tròn. Không biến mọi nút thành viên thuốc lớn.
- Card tĩnh có viền mảnh, bóng rất nhẹ hoặc không bóng. Dialog/sheet có độ nổi rõ hơn.
- Web control thông thường cao 44px; vùng bấm tối thiểu 44×44px. Android vùng chạm tối thiểu 48×48dp; ô nhập thông thường cao ít nhất 56dp.
- Icon nét đồng nhất, kích thước 20–24. Chữ luôn đi cùng icon cho hành động nghiệp vụ; icon-only phải có tên truy cập được.
- Motion ngắn khoảng 150–200ms cho mở/đóng; tôn trọng giảm chuyển động. Spinner chỉ nói đang chờ, không giả phần trăm.

## 5. Thành phần dùng chung

| Thành phần | Nội dung và hành vi |
|---|---|
| Project switcher | Tên dự án + vai trò ở dự án đó; tìm kiếm; đổi dự án phải tải lại quyền/dữ liệu |
| Page header | Tiêu đề, một câu mô tả nếu cần, tối đa một CTA chính và menu phụ |
| Status badge | Chữ ngắn + icon + màu; không biến chữ ký hợp lệ thành “được triển khai” |
| Person label | Tên hiển thị, username phụ; avatar chữ cái nếu chưa có ảnh, không dùng ảnh giả |
| Artifact label | Tên app/package, versionName và versionCode; không chỉ hiển thị artifact UUID |
| Card summary | Chủ thẻ, trạng thái, tên ảnh giả lập; Card ID đầy đủ ở chi tiết/copy |
| Evidence panel | Các kết quả kiểm chứng riêng lẻ, nguồn/thời điểm kiểm tra; raw payload ở mở rộng |
| Timeline | Ai, thao tác, thời gian, kết quả; nguồn từ lịch sử thật |
| Empty state | Lý do chưa có dữ liệu + bước có thể thực hiện theo quyền |
| Inline feedback | Đang gửi/lỗi/thành công ngay cạnh nút vừa bấm; toast chỉ hỗ trợ |
| Confirm dialog | Đối tượng cụ thể, hậu quả, lý do nếu cần; nút “Thu hồi thẻ”, không chỉ “OK” |

Không bọc mọi hàng dữ liệu trong nhiều card lồng nhau. Bảng phù hợp danh sách; card phù hợp tóm tắt hoặc nhóm thông tin có ý nghĩa.

## 6. Nhập liệu và phản hồi

1. Nhãn luôn ở trên ô nhập; placeholder chỉ gợi ý, không thay nhãn. Ghi đơn vị/định dạng ngay tại ô: “Số lượt ký”, “Hạn nhận · giờ Việt Nam”.
2. Ô lỗi có thông báo gần ô, giữ nội dung không nhạy cảm, đưa focus tới ô lỗi đầu tiên. Form nhiều lỗi có phần tóm tắt ở đầu form.
3. Khi gửi: khóa nút submit cùng ý định, đổi nhãn “Đang cấp thẻ…”, giữ rõ người/thẻ đang thao tác. Không cho double-submit tạo ý định mới.
4. Kết quả thành công hiển thị trong form: đối tượng + kết quả + bước tiếp theo. Không chỉ cuộn tới toast xa phía trên.
5. Mất phản hồi: “Chưa xác định kết quả. Kiểm tra trạng thái trước khi thực hiện lại.” Đối soát cùng operation/job; không tự phát lệnh ký, đổi PIN hoặc cài lại.
6. Lỗi hệ thống có “Chi tiết lỗi” chứa mã lỗi và mã tra cứu/copy. Không lộ PIN, token, khóa hoặc nội dung hồ sơ trong lỗi/log.
7. Nút khóa do thiếu điều kiện phải có lý do nhìn thấy được. Với người không có quyền, ẩn hành động; nếu mở URL trực tiếp, hiển thị trang từ chối quyền.

## 7. Thuật ngữ và trạng thái bắt buộc phân biệt

| Nhãn | Ý nghĩa / cách trình bày |
|---|---|
| Kết nối thẻ | Chọn applet và đọc danh tính; chưa xác thực PIN |
| Xác thực PIN | Chủ thẻ nhập PIN cho thao tác được phép; không gọi là OTP |
| Đã cấp thẻ | Đã ràng buộc chủ thẻ; không đồng nghĩa phiên hiện tại đã xác thực |
| Đang trong đầu đọc | Ảnh Oracle được chọn; không đồng nghĩa đã có người sở hữu |
| Thu hồi thẻ | Thay đổi nghiệp vụ có hậu quả; không đặt nhãn “tắt/bật” nếu không có mở lại |
| Chữ ký hợp lệ | Kiểm tra mật mã đạt; approval vẫn có thể hết hạn/đã dùng/bị thu hồi |
| Đủ điều kiện triển khai | Tổng hợp quyền, hiệu lực, quorum, freeze, thiết bị và bằng chứng hiện hành |
| Khoản cấp chờ nhận | Admin đã tạo khoản; số dư trên thẻ chưa tăng |
| Đã nhận hạn mức | Chủ thẻ đã ký nhận và backend đã xác minh/ghi nhận |
| Đang triển khai | Runner đã nhận/commit theo backend; chưa chắc app đã cài xong |
| Thành công | Có kết quả backend/runner đã đối chiếu; không suy từ HTTP 200 đơn lẻ |
| Chưa xác định kết quả | Hiển thị cùng deployment/operation cũ, dẫn đến đối soát |

PIN mới đúng 6 chữ số; PIN cũ 6–12 số chỉ dùng cho thẻ cũ tương thích. Nhập sai tối đa 3 lần liên tiếp; hiển thị số lượt thật được trả về, không đếm tại frontend. Thẻ đã khóa không có nút “quên PIN/reset” khi chưa có hợp đồng hỗ trợ.

## 8. Thao tác thẻ và dữ liệu nhạy cảm

- Form PIN web nằm trong thành phần cục bộ khác origin của bridge; áp dụng cùng theme tại thành phần đó. React cha không đọc PIN, không giả lập bằng ô nhập ở trang chính rồi chuyển tiếp.
- Android nhập PIN trong dialog/màn xác nhận một thao tác; xóa sau hoàn tất/thoát/lỗi; không giữ qua đổi tài khoản hoặc process death.
- PIN/mật khẩu mặc định che; nút hiện tạm thời có nhãn truy cập và luôn trở về che khi đổi màn. Không cho copy PIN từ kết quả hoặc log.
- Ảnh/hồ sơ chỉ tải khi đúng quyền; không dùng cache công khai. Ảnh trên thẻ vẫn giới hạn theo hợp đồng; tệp gốc lớn được tối ưu bản sao và cho xem trước khi ghi.
- Ký nhận hạn mức, ký duyệt APK, đổi PIN là ba luồng độc lập. Không yêu cầu người nhận hạn mức đi qua form duyệt APK.
- Chỉ hiển thị bước/tình trạng đã được API hoặc APDU xác nhận. Không mô phỏng thẻ “đã quẹt” nếu chỉ nhận sự kiện click.
- Diện tích màn hình dành cho Card ID/fingerprint/khóa/hạn PIN là thông tin phụ có giải thích. Fingerprint là mã nhận dạng public key, không phải vân tay sinh học.

## 9. Trạng thái toàn màn hình

| Trạng thái | Cách thiết kế |
|---|---|
| Đang tải lần đầu | Skeleton theo cấu trúc thật, không hiện 0 giả |
| Tải lại | Giữ dữ liệu cũ, ghi “Đang cập nhật”; không làm nhấp nháy toàn trang |
| Trống | Không có dữ liệu thật; CTA theo quyền |
| Mất backend | Giữ dữ liệu đã đọc ở chế độ chỉ xem, đánh dấu cũ; khóa mutation |
| Bridge/Oracle offline | Chỉ chặn thao tác cần thẻ/runner, không chặn đọc lịch sử backend |
| Sai chủ thẻ | Nêu tên chủ đã được phép biết, yêu cầu chọn đúng thẻ; khóa nhập PIN |
| Hết phiên | Xóa dữ liệu nhạy cảm/phiên thẻ, yêu cầu đăng nhập lại; không tự gửi lại thao tác |
| Dữ liệu thay đổi/revision conflict | Tải lại, yêu cầu xem và xác nhận lại; không giữ checkbox ký cũ |
| Bảo trì/sao lưu | Banner ngắn, đọc vẫn dùng được; mutation khóa theo phản hồi backend |
| Không quyền | Mô tả quyền cần thiết, đường về dự án được cấp; không lộ dữ liệu dự án khác |

## 10. Khả năng truy cập và nội dung

- Web thao tác đủ bằng bàn phím, focus rõ, dialog trả focus đúng nơi mở, thông báo mới được trình đọc màn hình đọc. Không dựa tooltip-hover để báo lỗi.
- Android hỗ trợ TalkBack, cỡ chữ lớn, bàn phím số cho PIN; không dùng ô PIN tự tách 6 ô gây khó dán/đọc. Không khóa hướng ngang để che lỗi bố cục.
- Thời gian hiển thị giờ Việt Nam với nhãn múi giờ tại hạn dùng; phần chi tiết có thời gian đầy đủ. Dùng “Hết hạn lúc …” thay vì chỉ màu đỏ.
- Tên dài xuống dòng hợp lý; ID/hash có mở đầy đủ/copy; không buộc cuộn ngang cả trang để đọc một hash.
- Nhãn chính bằng tiếng Việt. Package, mã trạng thái chuẩn và APDU giữ nguyên ở phần kỹ thuật.
- Không dùng tên “Oracle phase 3–6 lab” làm tên môi trường trong thiết kế mẫu; dùng “Thử nghiệm Android”. Đó là ví dụ trình bày, không thay dữ liệu thật trong DB.

## 11. Bộ bàn giao cho người xây giao diện

1. Bộ token/component có normal, focus, loading, disabled, error, empty và success.
2. Mỗi luồng có wireframe, màn chính và trạng thái lỗi; thể hiện rõ vai trò, dự án và nguồn dữ liệu.
3. Dữ liệu mẫu đánh dấu “minh họa”; khi nối backend không dùng số liệu mẫu làm fallback.
4. Danh sách màn hình theo hai tài liệu UI/UX; giữ ma trận quyền/API hiện hành.
5. Review ở web desktop/tablet/mobile và Android chữ lớn, bàn phím mở, mất kết nối.
6. Nghiệm thu quyền/flow thật riêng với Oracle/runner; bản vẽ đẹp chưa chứng minh tích hợp.

Thứ tự đề xuất: chốt token và shell → thiết kế tài khoản/dự án → Admin cấp thẻ → Developer gửi yêu cầu → Approver nhận hạn mức/ký/triển khai → lỗi, lịch sử và APDU → bàn giao. Đây là thứ tự công việc để nhóm giao diện thực hiện, không phải yêu cầu build trong lần cập nhật docs này.
