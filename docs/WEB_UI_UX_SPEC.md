# ReleasePass — Thiết kế lại UI/UX web

Phiên bản 1.0 · 06/12/2026 · **Chỉ tài liệu thiết kế; chưa sửa hoặc build web.** Bàn giao cùng [quy chuẩn chung](UI_UX_DESIGN_SYSTEM.md), [chức năng/API web](WEB_ARCHITECTURE_3_ROLES.md) và [phân quyền 3 role](ROLE_SPEC_3.md).

## 1. Hướng thiết kế

Giao diện workspace chuyên nghiệp: sidebar xanh đậm, vùng làm việc sáng, CTA xanh ngọc, bảng dữ liệu gọn, nhiều khoảng thở vừa đủ. Ưu tiên công việc và nội dung bản phát hành thay vì các thẻ số liệu trang trí.

Thiết kế phải giải quyết các điểm khó dùng hiện tại:

| Vấn đề | Thiết kế thay thế |
|---|---|
| Nhiều tab chỉ có hiển thị, không biết thao tác ở đâu | Mỗi màn có hành động chính theo quyền, trạng thái và bước tiếp theo |
| Thao tác thẻ lẫn với ký APK và nhận hạn mức | Tách trang và bước, truyền sẵn đối tượng cần thao tác |
| Dropdown toàn UUID | Nhãn tên người/phiên bản/thiết bị; ID chỉ là phụ/copy |
| JSON dài che mất nút ký | Tóm tắt nghiệp vụ + bảng so sánh; JSON trong “Chi tiết kỹ thuật” |
| Connect bị hiểu là đã xác thực | Hiển thị riêng kết nối, chủ thẻ, xác thực PIN |
| Bấm nút không thấy phản hồi | Trạng thái sát nút; kết quả nằm ngay trong luồng |
| Không rõ web 5173 và monitor 8766 | Web là điểm thao tác chính; APDU là màn chẩn đoán phụ theo quyền |

## 2. Khung trang và điều hướng

### 2.1. Desktop

Mốc thiết kế chính: 1440×900; kiểm tra thêm 1280×800. Sidebar 240px, header 72px, padding nội dung 24–32px. Nội dung tối đa 1440px; grid 12 cột, gap 24px. Form dài tối đa khoảng 880px; phần còn lại dành cho ngữ cảnh hoặc để trống có chủ đích.

```text
┌──────────────────┬──────────────────────────────────────────────────────────┐
│ ◇ ReleasePass    │ Dự án: [ReleasePass Demo ▾]      Developer   [Tài khoản] │
│                  ├──────────────────────────────────────────────────────────┤
│ Tổng quan        │ Phát hành / Yêu cầu                                      │
│                  │ Yêu cầu phát hành                     [+ Tạo yêu cầu]   │
│ PHÁT HÀNH        │ Theo dõi phiên bản và các bước kiểm duyệt.               │
│ Kho APK          │                                                          │
│ Yêu cầu          │ [Tìm theo tên/phiên bản] [Trạng thái ▾] [Thiết bị ▾]     │
│                  │ ┌──────────────────────────────────────────────────────┐ │
│ TRA CỨU          │ │ Phiên bản   Người duyệt   Thiết bị    Trạng thái     │ │
│ Lịch sử          │ │ v2.0 · #2   phamtu        Pixel 7     Chờ duyệt  →   │ │
│ Triển khai (xem) │ │ v1.0 · #1   tutu          Pixel 7     Đã triển khai→│ │
│                  │ └──────────────────────────────────────────────────────┘ │
│                  │ 1–20 kết quả                      [Trước] [Tiếp]        │
└──────────────────┴──────────────────────────────────────────────────────────┘
```

Dữ liệu trong wireframe là minh họa. Badge vai trò luôn được tính từ tài khoản/dự án thật.

### 2.2. Menu theo vai trò

| Nhóm | Admin thuần | Developer | Approver |
|---|---|---|---|
| Chung | Tổng quan | Tổng quan | Tổng quan |
| Quản trị | Người dùng; Dự án & thành viên; Quản lý thẻ; Cấp hạn mức; Cấu hình triển khai; Audit | Không | Không |
| Phát hành | Chỉ thêm khi có membership | Kho APK; Yêu cầu phát hành | Chờ duyệt; Triển khai |
| Thẻ cá nhân | Chỉ thêm khi có Approver | Không | Thẻ của tôi; Hạn mức ký |
| Tra cứu | Giám sát triển khai; Lịch sử hệ thống theo quyền | Lịch sử; Triển khai chỉ xem | Lịch sử |
| Menu tài khoản | Thông tin tài khoản, đổi mật khẩu, đăng xuất | Tương tự | Tương tự |

- Đổi PIN và biên nhận là mục con trong **Thẻ của tôi**, không tạo nhiều mục sidebar ngang cấp. Deep link vẫn dẫn thẳng được.
- Hồ sơ người duyệt nằm trong trang thẻ; thông tin tài khoản đăng nhập nằm trong menu tài khoản. Không đồng nhất hai loại hồ sơ.
- Approver xem APK từ yêu cầu hoặc đường tra cứu; không đặt nút upload tại menu của Approver thuần.
- Nhiều role: hợp quyền theo dự án, giữ nhóm rõ ràng; một route chỉ xuất hiện một lần. Không thêm nhóm Operator/Auditor.
- Admin đang quản trị toàn hệ thống có nhãn “Toàn hệ thống”. Khi chỉnh membership/policy, tiêu đề luôn ghi rõ dự án đích.
- Không bắt đăng xuất để đổi dự án. Khi đổi dự án, hủy ngữ cảnh ký/chọn APK cũ và tải quyền mới; nếu form đang có thay đổi chưa gửi, hỏi giữ lại trong phiên hoặc rời trang. Không giữ PIN.

### 2.3. Responsive

| Chiều rộng | Bố cục |
|---|---|
| Từ 1200px | Sidebar đầy đủ; detail 8/4 cột |
| 768–1199px | Sidebar thu gọn 72px hoặc drawer có nhãn; detail một cột nếu không đủ chỗ |
| Dưới 768px | Header gọn + menu drawer; form một cột; danh sách chuyển thành hàng/card; filter trong sheet |

Không giấu hành động vào hover. Bảng kỹ thuật có thể cuộn trong vùng riêng; toàn trang không tràn ngang. Thanh hành động sticky phải chừa khoảng cuối nội dung, không che ô nhập hoặc thông báo.

## 3. Dashboard theo công việc

| Vai trò | Nội dung ưu tiên | CTA |
|---|---|---|
| Admin | Việc cần xử lý: thẻ cần cấp, cảnh báo khóa/PIN, sự cố triển khai; tóm tắt người dùng/dự án | Tạo tài khoản hoặc Cấp thẻ |
| Developer | Yêu cầu của tôi đang chờ/từ chối, bản nháp gần nhất, phiên bản vừa triển khai | Tải APK |
| Approver | Hàng chờ được giao, thẻ hiện tại, lượt ký còn lại, lượt đã duyệt chờ triển khai | Xem yêu cầu cần duyệt |

Tối đa 3–4 chỉ số có ý nghĩa và đường đến dữ liệu gốc. Không tính số liệu từ một trang phân trang rồi gọi là tổng hệ thống. Nếu API chưa có thống kê, dùng danh sách việc thật và ghi đúng phạm vi.

Thông tin kết nối Oracle nằm trong chip nhỏ “Dịch vụ thẻ” ở dashboard/trang thẻ. Không đặt banner lớn chiếm toàn trang khi người dùng chỉ đọc yêu cầu. Trạng thái backend/bridge/reader/thẻ/PIN phải tách biệt.

## 4. Các màn Admin

### W-A01 · Người dùng

- Header “Người dùng” + `Tạo tài khoản`.
- Filter tìm username/tên, trạng thái; cột: tài khoản, tên, trạng thái, dự án/quyền đã được phép xem, thao tác.
- Tạo tài khoản trong drawer 560–640px; nhãn mật khẩu rõ, không sinh dữ liệu giả vào form. Tạo xong có `Gán vào dự án`; không tự cấp Approver.
- Trạng thái inactive nhìn rõ. Tài khoản cũ gắn lịch sử không được diễn đạt là đã xóa vật lý.
- Chi tiết tài khoản: dự án và membership; thêm/gỡ có xác nhận đúng dự án. Không có chức năng reset mật khẩu nếu API chưa hỗ trợ.

### W-A02 · Dự án & thành viên

Trang đầu là danh sách dự án dạng bảng, không chỉ một combobox. Chi tiết dự án có tabs `Tổng quan · Thành viên · Chính sách APK · Phát hành · Thiết bị`.

Thành viên: chọn tài khoản bằng tên, chỉ hai lựa chọn Developer/Approver, mô tả ngắn quyền; kết quả ngay trong hàng thành viên. Admin toàn hệ thống biểu diễn riêng, không xuất hiện như một role dự án thứ ba trong picker.

Tab Phát hành tách `Chính sách duyệt` và `Khóa phát hành`. Khóa/mở có lý do và ảnh hưởng; không dùng switch khiến người dùng thay đổi vô tình. Không biến nút này thành thu hồi thẻ.

### W-A03 · Quản lý thẻ

Danh sách chính: chủ thẻ/tên tài khoản, trạng thái nghiệp vụ, hạn PIN/khóa, tên ảnh Oracle nếu được biết, `Xem chi tiết`. Card ID là metadata có copy; không dùng làm nhãn người dùng.

Drawer chi tiết mở rõ ở bên phải, có tên chủ thẻ và Card ID đầy đủ. Tabs: `Thông tin · Hồ sơ & ảnh · Chính sách · Lịch sử`. Hành động `Thu hồi thẻ` ở vùng nguy hiểm phía dưới; giải thích hai trạng thái “Backend đã thu hồi” và “Đã ghi thu hồi xuống thẻ” riêng.

**Cấp thẻ mới là trang wizard riêng**, CTA duy nhất từ danh sách, không nhét hai form dài cạnh nhau:

| Bước | Nội dung | Điều kiện sang bước tiếp |
|---|---|---|
| 1. Chủ thẻ | Chọn tài khoản Approver, hiện tình trạng có thẻ ACTIVE | Backend cho phép cấp mới |
| 2. Thẻ giả lập | Chọn ảnh đã có hoặc tạo ảnh trống; đặt vào đầu đọc; đọc danh tính | Xác nhận đúng ảnh chưa cá nhân hóa |
| 3. Hồ sơ | Họ tên, mã nhân viên, đơn vị, chức vụ, email, ảnh và preview bản tối ưu | Dữ liệu hợp lệ, phù hợp dung lượng thẻ |
| 4. PIN & cấp thẻ | Tóm tắt chủ/thẻ, PIN ban đầu và xác nhận trong frame cục bộ; `Cấp thẻ` | Gửi một lần, phản hồi ngay tại đây |
| 5. Kết quả | Chủ thẻ, Card ID, ảnh/hồ sơ đã ghi hay chưa; bước đăng nhập chủ thẻ | Theo kết quả thật |

Tên dropdown: `PhamTU · đã cấp cho tutu · đang trong đầu đọc`; hoặc `Thẻ mới · chưa cấp`. Chỉ ghi chủ/trạng thái khi đã có bằng chứng registry/đọc thẻ phù hợp; chưa biết dùng “Chưa đọc danh tính”. Không mở lần lượt mọi ảnh chỉ để làm đầy nhãn.

Thẻ đã cấp: khóa nút cấp đè, chỉ dẫn chọn ảnh trống hoặc mở chi tiết thẻ. Sai chủ/thẻ khóa: hiển thị lý do, không mời nhập thử PIN. Không có nút tạo lại ID/khóa nhằm sửa lỗi giao diện.

Kết quả cấp thẻ và lưu ảnh có thể khác nhau: nếu thẻ đã cấp nhưng ảnh lỗi, hiển thị **“Đã cấp thẻ; chưa lưu được ảnh”** và `Cập nhật ảnh`; không hiện lỗi chung rồi khuyến khích cấp lại.

Admin sửa hồ sơ/ảnh trên trang chi tiết: đọc bản hiện tại, nhập sửa các trường được phép, preview khác biệt, chủ thẻ xác nhận PIN trong thành phần cục bộ, đọc lại xác nhận. Mã nhân viên bất biến là read-only.

### W-A04 · Cấp hạn mức

Chọn chủ thẻ bằng tên + Card ID phụ; cột số lượt, lý do, hạn nhận, trạng thái, người tạo. Form tạo khoản cấp ghi rõ **“Số dư chỉ tăng sau khi chủ thẻ ký nhận”**. Hạn nhận có ngày/giờ Việt Nam, không chỉ nhập một số khó hiểu.

Tạo xong: hiện khoản chờ nhận và hướng dẫn chủ thẻ vào Hạn mức ký. Admin không được bấm nhận thay Approver bằng quyền Admin thuần.

### W-A05 · Cấu hình triển khai, audit và chẩn đoán

- Cấu hình gắn theo dự án: môi trường, thiết bị, runner/binding; chỉ rõ `Thử nghiệm Android`, tên emulator và serial phụ. Token runner chỉ hiện theo hợp đồng một lần, không ở bảng thẻ.
- Audit là bảng timeline lọc theo thời gian/actor/action/dự án; nhấn mở chi tiết đã được quyền giải mã. Không có nút sửa sự kiện.
- APDU monitor ở mục Chẩn đoán của Admin; có link từ kết quả thao tác. Tách khỏi form cấp thẻ; không buộc người dùng vào 8766 mới thấy nút nghiệp vụ.
- Backup hiển thị trạng thái/thời điểm nếu có API cho phép; không vẽ nút backup/restore hoạt động giả. Thiết kế cho thao tác mới phải ghi rõ cần bổ sung hợp đồng.

## 5. Các màn Developer

### W-D01 · Kho APK

Header `Kho APK` + `Tải APK`; bảng cột vừa đủ: tên/version, package, dung lượng, người tải, thời gian, trạng thái. Hash và chứng chỉ mở trong chi tiết, không kéo bảng thành 10 cột.

Upload trong drawer hoặc trang tập trung:

1. Chọn tệp `.apk`; hiện tên/dung lượng, giới hạn thật 100 MiB.
2. Upload có progress theo dữ liệu thực; nếu không đo được, hiển thị “Đang tải” thay phần trăm giả.
3. Backend phân tích/chữ ký/policy; hiện lỗi cụ thể với trường cần xử lý, giữ mã tra cứu.
4. Thành công: tên app/package, version, chứng chỉ/hash ở mở rộng; CTA `Tạo yêu cầu từ APK này`.

Không có form nhập SHA-256 bằng tay. APK trùng được thông báo và dẫn đến artifact hiện có theo backend. File unsigned/tampered/sai package/chứng chỉ được giải thích khác nhau; không đổi nhãn thành upload thành công.

Hành động archive ghi `Ẩn khỏi kho` hoặc `Lưu trữ APK`, nêu không xóa lịch sử. Chỉ hiện cho Admin/uploader đủ quyền; không đề xuất xóa file đã gắn yêu cầu hoặc bằng chứng.

### W-D02 · Yêu cầu phát hành / rollback

Danh sách có tabs/filter trạng thái, tìm theo phiên bản/package, chip dự án; mỗi hàng dẫn tới chi tiết. Tạo mới dùng 3 bước:

| Bước | Nội dung |
|---|---|
| Chọn bản phát hành | APK trong kho, tự điền package/version/hash; không chỉnh metadata của APK |
| Nơi triển khai & người duyệt | Môi trường, thiết bị hợp lệ, Approver được phân công; loại requester |
| Kiểm tra & gửi | Tóm tắt/lý do; `Lưu bản nháp` thứ cấp, `Gửi duyệt` chính |

Không có thiết bị: empty state ghi rõ dự án chưa cấu hình đích, hướng liên hệ Admin; không cho gửi rồi lỗi âm thầm. Khi đổi môi trường, bỏ lựa chọn thiết bị không còn hợp lệ.

Rollback bắt đầu từ lịch sử của đúng thiết bị, prefill bản đích và baseline. Badge lớn “Quay lại phiên bản trước”; xác nhận ảnh hưởng nhưng không bỏ bước duyệt mới.

### W-D03 · Chi tiết yêu cầu dùng chung

Header: phiên bản/package, trạng thái, người tạo, thiết bị. Dưới header là tiến trình `Tạo → Gửi duyệt → Ký duyệt → Triển khai → Kết quả`.

Tabs `Tổng quan · So sánh APK · Bằng chứng · Lịch sử`; hoạt động mới nhất bên phải desktop. Developer có sửa/rút theo trạng thái, Approver có `Xem và ký duyệt`, Admin có hành động giám sát được phép. Một nút không thay đổi ý nghĩa theo role mà không đổi nhãn rõ ràng.

## 6. Các màn Approver

### W-P01 · Chờ duyệt

Chỉ liệt kê yêu cầu được giao trong phạm vi quyền. Hàng/card: version, người gửi, thiết bị, thời gian chờ, cảnh báo và tình trạng vòng duyệt. CTA `Xem yêu cầu`, không ký ngay từ hàng bỏ qua review.

Nếu chính sách hai người: hiển thị “Đã ký 1/2”, người đã ký theo quyền và trạng thái còn chờ. Approver ký xong không được diễn đạt là đã đủ quyền cài khi quorum chưa đạt.

### W-P02 · Review và ký

```text
┌──────────────────────────────────────────┬───────────────────────────────┐
│ ReleasePass · v2.0 → Pixel 7              │ PHIÊN KÝ                      │
│ Chờ bạn duyệt · Developer gửi yêu cầu    │ 1. Xem và so sánh     [x]      │
├──────────────────────────────────────────┤ 2. Kiểm tra bản cần ký         │
│ Bản đang cài        Bản đề nghị          │ 3. Xác thực và ký              │
│ v1.0 · #1           v2.0 · #2            │                               │
│ Quyền Android: +1 quyền mới              │ Thẻ: của tutu                 │
│ [Xem quyền] [Hash và chứng chỉ ▾]        │ Lượt ký: 6                    │
│                                          │ [Tiếp tục kiểm tra]            │
│ Lý do: ...                              │                               │
└──────────────────────────────────────────┴───────────────────────────────┘
```

Desktop dùng vùng nội dung 8 cột + panel bước 4 cột; mobile xếp dọc, CTA ở cuối từng bước. Bản so sánh không trùng hệt JSON thô: version/package/chứng chỉ, permission thêm/bớt, hash và baseline trình bày thành hàng so sánh, tô rõ thay đổi.

Luồng ký:

1. **Xem và so sánh:** tải request/comparison, hiển thị cảnh báo; xác nhận đã kiểm tra APK.
2. **Bản cần ký:** lấy descriptor/challenge; tóm tắt action, version, thiết bị, request/revision và hiệu lực. Nếu lỗi, lỗi nằm ở bước này; nút ký vẫn khóa.
3. **Thẻ & PIN:** thành phần cục bộ kiểm chủ thẻ, thẻ còn dùng được và hạn mức; nhập PIN, CTA `Ký duyệt phiên bản 2.0`. Không hiển thị ô PIN ở React cha.
4. **Kết quả:** chỉ báo đã ký/đã duyệt khi backend xác minh; hiển thị vòng duyệt và CTA `Xem triển khai` nếu đủ điều kiện. Quota thiếu có link đến Hạn mức, không tự nhận khoản cấp thay người dùng.

Đổi revision, APK, thiết bị, baseline hoặc challenge hết hạn: bỏ xác nhận cũ và yêu cầu xem lại. Không giữ sẵn checkbox “Tôi xác nhận ký” khi chưa có descriptor. `Từ chối` là action phụ có dialog lý do; `Hủy lượt duyệt` chỉ hiện đúng chủ/trạng thái và nêu không gỡ APK đã cài.

### W-P03 · Thẻ của tôi

Header chủ thẻ/ảnh, trạng thái nghiệp vụ và `Kết nối thẻ`. Tabs nội bộ: `Tổng quan · Hồ sơ · PIN & bảo mật · Biên nhận`.

Tổng quan đặt ba khối theo thứ tự:

1. **Kết nối:** dịch vụ thẻ, đầu đọc, tên ảnh đang chọn, chủ thẻ sau khi đọc, bước tiếp theo. Không đổ đường dẫn `.nvm` vào tiêu đề.
2. **Thông tin cần dùng:** trạng thái thẻ, số lượt nhập PIN còn lại, cảnh báo hết hạn nếu có. Card ID/key version/fingerprint nằm trong mở rộng “Thông tin kỹ thuật”.
3. **Liên kết nghiệp vụ:** `Xem hạn mức ký`, `Đổi PIN`, `Xem biên nhận`; không đặt ba form nghiệp vụ dài cùng trang.

PIN & bảo mật: PIN cũ/mới/xác nhận; nhắc đúng 6 số cho PIN mới; lỗi/success ngay tại nút. Thành công kết thúc phiên thẻ, xóa ô và hiện `Kết nối lại bằng PIN mới`. Không hiện lại PIN vừa đổi.

Hồ sơ hiển thị định danh/ảnh chỉ đọc với Approver theo chính sách; email có thao tác riêng nếu được phép. Nhãn “Liên hệ Admin để sửa định danh/ảnh”; không vẽ nút gửi yêu cầu tự động khi chưa có API.

Biên nhận: số đang lưu `2/32`, archive lên server và ACK sau kiểm chứng. Nếu archive chưa hoàn tất, giữ “Chờ đối soát”; không cho xóa bằng nút dọn bộ nhớ tùy ý.

### W-P04 · Hạn mức ký

Trên cùng: `Lượt còn lại`, trạng thái đồng bộ và `Đọc lại từ thẻ`. Bên dưới tabs `Chờ nhận · Lịch sử`.

Mỗi khoản chờ nhận có số lượt/lý do/người cấp/hạn nhận và `Nhận 7 lượt`. Click mở sheet hoặc vùng cục bộ ngay tại trang: khoản đã điền sẵn, kết nối đúng thẻ, nhập PIN, ký nhận. Không yêu cầu chép grant UUID hoặc tìm lại form ở trang ký APK.

Thành công: “Đã nhận 7 lượt”, số dư đọc lại và dòng lịch sử mới. Backend/thẻ chưa đối soát xong thì hiển thị riêng, không cộng số giả tại client. Khoản hết hạn/đang đối soát không có nút nhận mới.

### W-P05 · Triển khai

Danh sách chỉ ra job nào mình chuẩn bị, trạng thái và thiết bị. Từ yêu cầu đã đủ duyệt có CTA `Chuẩn bị triển khai`, giữ sẵn context.

Trang chi tiết có 4 vùng:

1. **Bản sẽ cài:** app/version/package và đích. App quản lý ReleasePass khác APK đích.
2. **Kiểm chứng:** chữ ký, hiệu lực/quorum, quyền/thẻ, policy/freeze, thiết bị/runner và hash APK; trạng thái từng điều kiện từ backend. Kết quả có thời điểm kiểm tra, commit vẫn kiểm lại.
3. **Xác nhận:** người prepare, thiết bị, tác động release/rollback; CTA `Triển khai lên Pixel 7`. Chỉ đúng preparer còn Approver được chạy.
4. **Tiến trình/kết quả:** các trạng thái thật của job. `PREPARED` chưa cài; `STARTED` đã bắt đầu; `SUCCEEDED/FAILED/UNKNOWN` theo server. Không vẽ chi tiết “đang xác minh từng byte” nếu không có event thật.

Thành công hiển thị version/hash quan sát và tên thiết bị. Có hướng dẫn mở APK từ launcher khi APK có launcher activity; không mặc định coi thành công cài đặt là đã mở app. Nút “Mở ứng dụng” chỉ thiết kế như tính năng có điều kiện nếu runner có hợp đồng được xác thực; không giả có API đó.

UNKNOWN/mất phản hồi: banner “Chưa xác định kết quả”, giữ job ID và `Kiểm tra lại trạng thái`. Không hiện `Cài lại` tự động hoặc nút tự đánh dấu thành công.

## 7. Lịch sử, bằng chứng và APDU

- Lịch sử có filter dự án, thiết bị, action, thời gian; timeline nối yêu cầu → approval → deployment. CSV theo quyền và đúng phạm vi dữ liệu backend.
- Bằng chứng hiển thị riêng SHA-256 APK, chứng chỉ Android, public key thẻ và chữ ký phê duyệt. Có chú thích ngắn, mở raw JSON khi cần trình bày lab.
- APDU cá nhân nằm trong drawer “Giao tiếp thẻ của thao tác này”; Admin có monitor hệ thống theo hợp đồng. Không cho thành viên đọc log phiên người khác.
- Mỗi dòng: tên thao tác, thời gian, TX/RX, SW và thời lượng. Nội dung PIN/hồ sơ/ảnh che ngay tại nguồn; không gửi raw rồi chỉ che bằng CSS.
- Nhóm các lệnh phụ thuộc cùng thao tác khi có context đáng tin; không gắn correlation ID giả. Poll/read tự động để dưới “Lệnh hỗ trợ” cho log dễ hiểu.
- `9000` ở SELECT chỉ ghi “Chọn applet thành công”; không gắn badge “PIN hợp lệ” hoặc “Đã ký duyệt”.

## 8. Mapping triển khai UI

| Thiết kế | Route hiện hành có thể tái sử dụng | Nguồn dữ liệu |
|---|---|---|
| Quản trị | `/admin/users`, `/admin/projects`, `/admin/cards`, `/admin/quota-grants`, `/admin/environments`, `/admin/audit` | API quản trị trong OpenAPI |
| APK/yêu cầu | `/projects/:id/artifacts`, `/projects/:id/requests`, `/requests/:id` | Artifact/request/comparison/history |
| Review/ký | `/approvals/inbox`, request detail và view ký cục bộ | Challenge/approval + bridge Oracle |
| Triển khai | `/deployments` và chi tiết theo job | Prepare/verification/job + runner qua bridge |
| Thẻ/PIN/biên nhận | `/my-card`, `/my-card/pin`, `/my-receipts` | Registry + dữ liệu thẻ được phép |
| Hạn mức | `/my-quota` | Grants/ledger + thao tác ký nhận |
| Lịch sử | `/projects/:id/history` | API lịch sử/CSV |

Tabs/drawer mới là cách trình bày, không buộc đổi URL hoặc API. Nhóm web quyết định route con khi xây và cập nhật deep link; giữ đường cũ hoặc redirect hợp lý. Bố cục frame cục bộ cũng cần được nhóm bridge chỉnh cùng theme để không còn một “trang web thứ hai” lạc tông; vẫn giữ cách ly PIN/origin.

## 9. Nghiệm thu thiết kế và bàn giao

1. Vẽ đủ các màn W-A01…05, W-D01…03, W-P01…05 và màn chung login/tài khoản/lịch sử.
2. Mỗi màn có loading, empty, success, lỗi, thiếu quyền và điều kiện khóa nút; không chỉ vẽ màn đầy dữ liệu đẹp.
3. Kiểm tra 1440, 1280, 768 và 390px; nút/nhãn căn hàng, không tràn ở tên/UUID dài, phóng to trình duyệt 200% vẫn thao tác được.
4. Thử kịch bản mới: tài khoản → membership → ảnh trống → cấp thẻ → đăng nhập chủ → Connect → PIN. Kiểm cả thẻ đã cấp/sai chủ/khóa PIN.
5. Thử riêng nhận hạn mức, ký phát hành, triển khai và rollback; không bắt chép ID để chuyển bước.
6. Admin thuần không thấy nút upload/ký/cài; Developer không có PIN; Approver không có quản trị/upload. Multi-role không lặp menu.
7. Nghiệm thu tương phản/focus/bàn phím, lỗi gần nút, không lộ PIN/token/hồ sơ trong APDU hoặc URL.
8. Bàn giao token, component, màn desktop/mobile, prototype luồng và mapping API; ghi rõ phần đã có/đề xuất thiếu API. Lần cập nhật docs này không tạo prototype chạy hoặc thay giao diện thực tế.
