# ReleasePass — Thiết kế lại UI/UX Android

Phiên bản 1.0 · 06/12/2026 · **Chỉ tài liệu bàn giao; không sửa code, build hay cài APK trong lần thiết kế này.** Đọc cùng [quy chuẩn chung](UI_UX_DESIGN_SYSTEM.md), [chức năng/API app](APP_ARCHITECTURE_3_ROLES.md), [ma trận quyền](ROLE_SPEC_3.md) và [bản web](WEB_UI_UX_SPEC.md).

## 1. Định hướng thiết kế

Android là ứng dụng quản lý ReleasePass, không phải APK đích được phát hành. Người dùng xử lý công việc trên điện thoại; Oracle/thẻ giả lập và runner/ADB vẫn ở laptop. Giao diện không mô tả Android Emulator như một thẻ NFC vật lý.

Phong cách: nền sáng, header gọn, CTA xanh ngọc, card ít viền, chữ rõ, trạng thái bằng icon và chữ. Dùng thành phần native phù hợp nền tảng Kotlin/Views/XML hiện tại; không yêu cầu chuyển framework chỉ để áp dụng thiết kế.

Thiết kế chuẩn ở chiều rộng 360–430dp, nội dung một cột. Hỗ trợ màn lớn/tablet bằng rail và list/detail; thao tác được ở hướng ngang và cỡ chữ lớn. Không đưa bảng desktop nhiều cột vào một WebView rồi coi là giao diện app.

## 2. Khung ứng dụng

### 2.1. Điều hướng dưới thống nhất

| Tab | Người được thấy | Nội dung |
|---|---|---|
| Trang chủ | Mọi tài khoản active | Việc cần xử lý, dự án hiện tại, cảnh báo liên quan |
| Công việc | Mọi tài khoản active | Nhóm thao tác theo quyền Admin/Developer/Approver |
| Dự án | Theo quyền đọc | Danh sách dự án, APK, yêu cầu, lịch sử và triển khai được phép |
| Thẻ | Admin hoặc tài khoản có Approver | Quản lý thẻ với Admin; thẻ cá nhân với chủ thẻ Approver |
| Tài khoản | Mọi tài khoản active | Đổi mật khẩu, kết nối dịch vụ, trợ giúp, đăng xuất |

Developer thuần có 4 tab; không giữ một tab Thẻ trống/khóa gây hiểu nhầm. Thứ tự tab còn lại ổn định. Tài khoản nhiều role vẫn tối đa 5 tab, không tạo thêm thanh Operator/Auditor hoặc thanh tab thứ hai.

Tab Công việc là hub ngắn, không phải danh sách 20 chức năng bằng nhau:

- **Admin:** Người dùng; Dự án & thành viên; Cấp hạn mức; Cấu hình triển khai; Audit. Thao tác thẻ đi vào tab Thẻ.
- **Developer:** Tải APK; Yêu cầu của tôi; Tạo yêu cầu; Lịch sử & rollback.
- **Approver:** Chờ tôi duyệt; Triển khai; Hạn mức ký; Biên nhận.
- Nhiều role: chia nhóm có tiêu đề và hợp quyền, không nhân đôi cùng chức năng. Không có nút “đổi role” tự cấp quyền.

Tab Thẻ của Admin có Approver tách hai mục rõ: **Quản lý thẻ** và **Thẻ của tôi**; không tự dùng PIN hoặc thẻ của người khác trong mục quản trị.

### 2.2. App bar và chọn dự án

Trang cấp đầu có logo nhỏ/tên trang, tên dự án hiện tại và vai trò. Bấm tên dự án mở sheet có tìm kiếm, tên và vai trò từng dự án. Admin quản trị toàn hệ thống có nhãn tương ứng; không gán mọi form quản trị vào dự án đang chọn một cách ngầm định.

Đổi dự án tải lại quyền, nội dung và hành động. Nếu đang review/ký, bỏ xác nhận ngữ cảnh cũ. Không tự phát lại thao tác đang có kết quả chưa rõ. Rời form chưa gửi có xác nhận; PIN không được lưu trong draft.

Chi tiết dùng nút Back với tiêu đề ngắn. Back từ dialog PIN quay về bản tóm tắt, không tự gửi hoặc coi là từ chối yêu cầu. Deep link vẫn kiểm phiên/quyền/dự án tại repository/backend.

### 2.3. Wireframe màn chính Approver

```text
┌───────────────────────────────────┐
│ ReleasePass            [Tài khoản]│
│ ReleasePass Demo ▾  ·  Approver   │
├───────────────────────────────────┤
│ Chào Tú                           │
│ Bạn có yêu cầu đang chờ xem xét.  │
│                                   │
│ CẦN XỬ LÝ                         │
│ v2.0 · ReleasePass                │
│ Developer gửi · Pixel 7          │
│ Chờ bạn duyệt                     │
│ [Xem và duyệt]                    │
│                                   │
│ THẺ CỦA TÔI                      │
│ Đã cấp · Chưa kết nối             │
│ 6 lượt ký còn lại                 │
│ [Kết nối]      [Xem hạn mức]       │
│                                   │
│ Gần đây                           │
│ v1.0 · Đã triển khai   10:30      │
├───────────────────────────────────┤
│ Nhà   Việc   Dự án   Thẻ   Tôi    │
└───────────────────────────────────┘
```

Đây là dữ liệu minh họa. Số lượt/việc chờ chỉ hiển thị khi đã có dữ liệu thật, không dùng giá trị mẫu trong chế độ Live.

## 3. Thành phần đặc trưng Android

| Thành phần | Thiết kế |
|---|---|
| Bottom navigation | 4–5 mục, có nhãn; icon và tên được TalkBack đọc; không đè nội dung |
| Page header | App bar ngắn; mô tả một câu ở nội dung nếu cần |
| Card công việc | Version, đối tượng, trạng thái, người chịu trách nhiệm; một CTA |
| Bottom sheet | Chọn dự án, filter, chọn APK/thẻ/thiết bị; nội dung dài chuyển màn riêng |
| Dialog xác nhận | Một quyết định ngắn, tóm tắt đối tượng; không chứa toàn bộ form hồ sơ |
| Form toàn màn | Cấp thẻ, tạo yêu cầu, đổi PIN; bước hiện rõ ở đầu |
| Sticky action | Ở đáy vùng làm việc, trên thanh hệ thống/bàn phím; có padding chống che nội dung |
| Snackbar | Thông báo hỗ trợ; lỗi/cấp thẻ/ký phải có trạng thái bền ngay trong màn |
| Chi tiết kỹ thuật | Khối mở rộng, hash/UUID có copy; không là nội dung chính |

- Ô nhập có nhãn, lỗi và hướng dẫn; không bó hẹp chữ ở cỡ 16sp trở lên.
- Với danh sách, pull-to-refresh chỉ tải lại dữ liệu đọc. Không bao giờ dùng thao tác kéo để ký/claim/cấp thẻ/cài.
- Nếu nhiều trang dữ liệu: nút “Tải thêm” hoặc phân trang theo API; giữ vị trí cuộn khi trở về. Không gọi một trang là toàn bộ lịch sử.
- File picker dùng tài liệu hệ thống; không đòi quyền toàn bộ bộ nhớ khi chỉ cần một APK/ảnh. Hiển thị lỗi file bị thu hồi quyền đọc.
- Bàn phím mở không che CTA/ô lỗi. Không tự chia PIN thành 6 ô; một trường số được che dễ dùng và dễ hỗ trợ TalkBack hơn.

## 4. Màn chung

### M-C01 · Đăng nhập và dịch vụ

Màn đăng nhập có logo nhỏ, tên app, username, mật khẩu, `Đăng nhập`; link `Thiết lập kết nối` thứ cấp. Không trộn server URL, pairing token và PIN thẻ vào form đăng nhập.

Trong Tài khoản → Kết nối:

- Máy chủ quản lý: địa chỉ, trạng thái, kiểm tra kết nối.
- Dịch vụ thẻ trên laptop: địa chỉ, ghép nối phiên khi cần; chỉ hiển thị cấu hình/thao tác nhạy cảm theo quyền.
- Thông tin thiết bị đích khi được phép; không hiện runner token.
- “Nâng cao” giải thích ADB reverse trong môi trường lab; không đưa lệnh PowerShell vào bước nghiệp vụ hằng ngày.

Hỗ trợ hai trạng thái độc lập: đăng nhập backend thành công nhưng dịch vụ thẻ offline; backend offline nhưng còn dữ liệu đọc được từ lần trước. Không gọi cả hai là “sai mật khẩu”.

### M-C02 · Trang chủ

Ưu tiên một việc cần làm nhất và tối đa 2–3 số liệu được phép. Admin thấy việc quản trị, Developer thấy draft/yêu cầu của mình, Approver thấy yêu cầu được giao và thẻ/hạn mức. Không trải toàn bộ chức năng thành lưới icon nhiều hàng.

### M-C03 · Dự án và lịch sử

Danh sách dự án có tên/vai trò; chi tiết có các mục `APK · Yêu cầu · Triển khai · Lịch sử` theo quyền. Người có quyền đọc vẫn vào xem chi tiết, nhưng không xuất hiện CTA mutate trái role.

Lịch sử dùng timeline hoặc danh sách ngày; filter trong sheet, chi tiết bằng chứng mở màn riêng. CSV/tải APK theo API hiện có; chỉ tạo nút share/export khi đầu ra và phạm vi được hỗ trợ. Không đưa token vào URL download.

### M-C04 · Tài khoản

Username, tên, vai trò theo dự án; các hàng `Đổi mật khẩu · Kết nối · Hướng dẫn · Đăng xuất`. Đổi mật khẩu là màn riêng, không gọi là đổi PIN.

Đăng xuất xóa token/PIN/pairing và dữ liệu phiên nhạy cảm. Nếu đã gửi thao tác có kết quả chưa rõ, giữ tham chiếu phục hồi được phép theo hợp đồng, không giữ credential và không tự retry sau login.

## 5. Admin trên Android

### M-A01 · Người dùng và thành viên

Danh sách tài khoản dạng hàng: avatar chữ cái, username/tên, trạng thái; search/filter và CTA `Tạo tài khoản`. Tạo xong có bước tiếp `Thêm vào dự án` với tên dự án rõ ràng.

Màn Gán quyền có dự án đích, tài khoản, hai lựa chọn Developer/Approver kèm mô tả. Review quyền đã có trước khi lưu. Admin toàn hệ thống hiển thị riêng; không cho thêm bằng picker role dự án.

Tài khoản mới tạo chưa có dự án: empty state ở lần login đầu tiên hướng liên hệ Admin; không đưa vào ReleasePass Demo mặc định.

### M-A02 · Quản lý thẻ và cấp mới

Tab Thẻ của Admin: danh sách chủ thẻ + username, trạng thái, Card ID rút gọn/copy ở chi tiết. Đừng dùng avatar hoặc tên ảnh Oracle để kết luận danh tính thẻ.

Cấp mới là wizard toàn màn, mỗi bước tối đa một nhóm nhiệm vụ:

| Bước | UI |
|---|---|
| Chọn chủ thẻ | Danh sách tài khoản đủ Approver và điều kiện cấp mới |
| Chuẩn bị thẻ | Chọn ảnh Oracle hoặc tạo trống qua bridge; đọc lại danh tính và trạng thái |
| Hồ sơ & ảnh | Họ tên, mã nhân viên, đơn vị, chức vụ, email; picker ảnh và preview bản tối ưu |
| Kiểm tra & PIN | Tóm tắt chủ/thẻ/hồ sơ; PIN ban đầu + xác nhận; CTA Cấp thẻ |
| Kết quả | Card ID, chủ thẻ, trạng thái lưu hồ sơ/ảnh và bước đăng nhập của chủ thẻ |

Tạo/chọn ảnh Oracle là thao tác trên laptop qua bridge; nếu app chưa có API hoặc quyền đó, hiển thị “Chuẩn bị thẻ trên máy tính” và cho đọc lại. Không giả tạo ảnh bằng file Android riêng rồi gọi là Oracle card.

Ảnh lớn hợp lệ được tối ưu bản sao phù hợp giới hạn thật 32.000 byte; preview và thông báo nén, không thay tệp gốc. Không thiết kế crop/edit phức tạp nếu chưa cần cho nhận diện; ảnh mặc định là chữ cái khi chưa có ảnh.

Thẻ đã cấp/sai chủ/PIN khóa được hiển thị cụ thể; form cấp không cho ghi đè. Trường hợp ảnh lỗi sau khi đã cấp có CTA cập nhật ảnh, không lặp cá nhân hóa.

### M-A03 · Sửa hồ sơ, thu hồi, cấp hạn mức

- Sửa định danh/ảnh: Admin chuẩn bị phần được phép, chủ thẻ nhập PIN trong màn consent riêng; đọc lại và đối chiếu. Mã nhân viên bất biến read-only.
- Thu hồi: chọn thẻ, lý do, xác nhận hậu quả; kết quả backend và ghi xuống thẻ tách riêng. Không dùng toggle bật/tắt.
- Cấp hạn mức: chọn chủ bằng tên, số lượt, lý do, ngày/giờ hạn nhận. Sau tạo ghi “Chờ chủ thẻ nhận”; không giả tăng số dư.
- Audit: danh sách sự kiện lọc được, chi tiết chỉ đọc. Cấu hình môi trường/runner là chức năng quản trị riêng; không nằm trong form PIN.

Form cấu hình dài có thể nhiều bước; nếu chưa triển khai chức năng app tương ứng, nêu rõ trạng thái bàn giao thay vì vẽ nút dẫn tới màn trống.

## 6. Developer trên Android

### M-D01 · Kho APK và upload

Mỗi hàng có tên/package, version, dung lượng, thời gian; mở metadata đầy đủ ở detail. CTA `Tải APK lên` trong Công việc/đầu trang kho, không che nội dung bằng nhiều FAB cùng lúc.

Upload: picker `.apk` → tên/dung lượng → gửi → backend kiểm chứng → kết quả. Thể hiện upload/đang phân tích riêng nếu có dữ liệu thật. Giới hạn 100 MiB theo hợp đồng; không yêu cầu nhập hash hoặc chứng chỉ bằng tay.

Nếu file trùng: “APK này đã có trong kho”, dẫn artifact backend trả về. Nếu sai chữ ký/policy: nêu nguyên nhân cụ thể và mã tra cứu; không khuyên đổi tên file để qua kiểm tra.

### M-D02 · Tạo/gửi yêu cầu

Từ chi tiết APK có CTA `Tạo yêu cầu`. Ba bước:

1. APK và phiên bản đã điền sẵn.
2. Môi trường, thiết bị, Approver đủ điều kiện và lý do.
3. Review, `Lưu nháp` hoặc `Gửi duyệt`.

Danh sách dài dùng sheet có tìm kiếm; mỗi mục cho thấy tên rõ, ID ở phụ nếu cần. Chưa có thiết bị/Approver thì chỉ rõ mục thiếu và liên hệ Admin, không để nút im lặng.

Xem chi tiết yêu cầu từ list/dự án, theo dõi timeline, sửa/rút theo trạng thái và quyền sở hữu. Requester không có đường tự ký dù tài khoản còn có Approver.

### M-D03 · Rollback

Từ lịch sử thiết bị → bản cũ → `Yêu cầu quay lại bản này`. Màn review ghi bản đang cài, bản đích, thiết bị, lý do và Approver. Gửi yêu cầu mới, không cài trực tiếp hoặc tái dùng approval cũ.

## 7. Approver trên Android

### M-P01 · Chờ duyệt

List yêu cầu được phân công, filter trạng thái; card gồm app/version, người gửi, thiết bị, thời gian và cảnh báo. Chạm mở review; không có swipe ký ngay. Từ chối yêu cầu phải có lý do và xác nhận đúng đối tượng.

Chính sách nhiều người: hiển thị “Đã ký 1/2”, người còn chờ theo quyền; trạng thái đã ký của bản thân không đồng nghĩa được triển khai.

### M-P02 · Review và ký

Trên điện thoại, dùng chuỗi màn ngắn thay vì panel cạnh nhau:

```text
Yêu cầu v2.0
    ↓
So sánh APK → Kiểm tra bản cần ký → Xác thực thẻ & PIN → Kết quả
```

**Review:** tên app/version, requester, thiết bị, lý do; so sánh theo từng hàng “Đang cài / Đề nghị”. Permissions mới có badge và danh sách mở rộng; hash/chứng chỉ ở phần kỹ thuật. Không render JSON nguyên khối để người dùng tự tìm thông tin.

**Bản cần ký:** lấy descriptor/challenge từ backend đúng phiên; trình bày action, version, thiết bị, request/revision và hạn dùng. Checkbox xác nhận chỉ xuất hiện khi dữ liệu đã tải; đổi revision/baseline bỏ xác nhận cũ.

**Xác thực thẻ:** chọn/đọc thẻ, kiểm đúng chủ, còn lượt thử và quota. PIN là màn/dialog gắn với thao tác cụ thể:

```text
┌───────────────────────────────────┐
│ Xác nhận ký duyệt                 │
│ ReleasePass v2.0 · Pixel 7       │
│ Thẻ của tutu                     │
│ Sử dụng 1 lượt ký                │
│                                   │
│ PIN thẻ                          │
│ [● ● ● ● ● ●                ◉]  │
│                                   │
│ [Hủy]          [Ký duyệt v2.0]    │
└───────────────────────────────────┘
```

Luôn che PIN ban đầu; bàn phím số, không tự gửi khi nhập ký tự thứ sáu. Hiển thị số lượt còn lại sau phản hồi sai; không tự thử lại và không ghi PIN vào journal/log/analytics.

**Kết quả:** chỉ “Đã duyệt” khi backend chấp nhận; nếu đủ vòng duyệt có CTA `Xem triển khai`. Thiếu quota dẫn tới nhận khoản cấp rồi quay lại kiểm tra challenge; không ký tiếp với descriptor cũ đã hết hạn.

Nếu thẻ đã ký nhưng phản hồi backend chưa rõ, hiển thị “Cần đối soát” cùng operation cũ; không có nút ký mới như thể chưa làm gì.

### M-P03 · Thẻ của tôi và PIN

Màn Thẻ hiển thị chủ/ảnh và trạng thái nghiệp vụ. Khu Kết nối có tên reader/dịch vụ, tên ảnh hiện tại và nút `Kết nối`. Sau đọc danh tính, trạng thái **“Đã kết nối · Chưa xác thực PIN”** là trạng thái bình thường, kèm CTA thích hợp.

Các mục con: `Hồ sơ · Đổi PIN · Hạn mức ký · Biên nhận · Thông tin kỹ thuật`. Không đặt form đổi PIN, cấp hạn mức, ký request và deploy cùng một ScrollView.

| Tình huống | Hiển thị / hành động |
|---|---|
| Không có reader/Oracle offline | Cách kiểm tra kết nối laptop; đọc backend vẫn dùng được |
| Chưa đọc danh tính | Không gán chủ thẻ bằng tên ảnh |
| Ảnh chưa cá nhân hóa | “Thẻ chưa được cấp”; liên hệ Admin; không mở form tạo PIN cho Approver |
| Sai chủ | Khóa PIN, yêu cầu chọn đúng thẻ |
| Đúng chủ, chưa PIN | Cho nhập/xác thực theo thao tác; không báo lỗi tài khoản |
| PIN sai | Báo còn bao nhiêu lần thật, giữ nguyên đối tượng, xóa giá trị PIN |
| Hết lượt thử | “Thẻ bị khóa PIN”; liên hệ Admin/cấp thay theo chính sách, không reset giả |
| Thu hồi/hết hạn | Lý do và bước phù hợp; không tự cho ký/cài |

Đổi PIN là màn riêng: PIN cũ, PIN mới đúng 6 số, xác nhận; điều kiện không trùng PIN hiện tại hoặc lần đổi trước. Thành công xóa input, kết thúc phiên và hướng kết nối bằng PIN mới. Đổi PIN không mô tả là đổi Card ID/cặp khóa ký.

Fingerprint và key version ở mục kỹ thuật có giải thích, không gọi fingerprint là vân tay. Hồ sơ/ảnh theo quyền hiện tại: Approver đọc, chỉ tự sửa email nếu được phép; định danh/ảnh do Admin quản lý có consent.

### M-P04 · Hạn mức ký

Màn riêng gồm số dư/trạng thái đối soát, khoản chờ nhận và lịch sử. Khoản có số lượt, lý do, người cấp, hạn nhận; CTA `Nhận 7 lượt` mở xác nhận gắn sẵn grant.

Luồng nhận: review khoản → kết nối đúng thẻ → nhập PIN → ký nhận → backend ghi nhận → đọc số dư. Không nhập grant ID bằng tay và không chọn APK. Retry đọc/đối soát không biến thành claim mới.

### M-P05 · Triển khai

Tiếp nối request đã đủ duyệt; show app/version, emulator, runner, người chuẩn bị. Review bằng chứng trước khi prepare; CTA chạy chỉ cho đúng người prepare còn Approver ở dự án.

Không yêu cầu PIN thêm chỉ để cài nếu hợp đồng runner không yêu cầu. Chữ ký duyệt, quorum, thời hạn, freeze, hash APK và quyền vẫn kiểm lại ở backend/runner.

Tiến trình là trạng thái thật, không animation chạy đầy 100% cố định. Tắt màn app hoặc quay lại không tự hủy job đã commit. Khi mở lại, đọc job cũ theo quyền trước khi tiếp tục.

Màn kết quả ghi rõ:

- `Đã cài và kiểm tra phiên bản` nếu backend báo thành công.
- Package/version/hash quan sát, tên và serial emulator ở chi tiết.
- “Mở app đích trong danh sách ứng dụng của emulator” nếu APK có launcher; không hứa app tự mở sau install.
- Thất bại/chưa rõ: lý do, mã tra cứu, `Kiểm tra lại trạng thái`; không cho tự chọn SUCCEEDED hoặc cài lặp.

### M-P06 · Biên nhận và giao tiếp thẻ

Biên nhận đang trên thẻ và đã archive có tabs riêng; hiện số lượng `2/32`, counter và action ở từng hàng. Archive/ACK chỉ giải phóng khi backend xác minh, không có swipe xóa bằng chứng.

APDU là mục mở rộng sau thao tác: tên lệnh, SW, thời lượng, TX/RX được che nhạy cảm. Chủ thẻ chỉ xem log được phép của phiên/thao tác mình; monitor toàn hệ thống thuộc Admin. Không gọi SELECT 9000 là xác thực PIN thành công.

## 8. Trạng thái, phục hồi và khả năng truy cập

| Trường hợp | Yêu cầu UX |
|---|---|
| App chuyển nền/đổi tiến trình | Không lưu PIN; không tự khôi phục proof/consent; đọc lại trạng thái theo hợp đồng phục hồi |
| Đổi dự án/tài khoản | Xóa ngữ cảnh thẻ/descriptor và các lựa chọn không còn hợp lệ |
| Chưa rõ kết quả thao tác | Giữ tham chiếu phục hồi được phép, dẫn đối soát; không retry tự động |
| Backend/bridge mất kết nối | Phân biệt thành phần lỗi; giữ dữ liệu cũ chỉ xem với thời điểm cập nhật |
| Phiên hết hạn | Yêu cầu login lại, không giữ thao tác nguy hiểm ở trạng thái đã xác nhận |
| Không quyền sau refresh | Bỏ CTA, rời màn chứa dữ liệu không còn được phép; không giữ màn cache để thao tác |
| Font hệ thống lớn/TalkBack | Không cắt nhãn, mô tả icon/button; thứ tự đọc theo luồng |
| Bàn phím/edge-to-edge | Tôn trọng insets, giữ ô nhập/CTA/feedback nhìn thấy; không tràn dưới navigation bar |

Không dùng khóa màn hình/vân tay của laptop làm bằng chứng ECDSA. Nếu sau này thêm bảo vệ bằng sinh trắc học của Android, đó là lớp mở app riêng và phải thiết kế/đánh giá riêng; chưa thuộc tài liệu chức năng hiện tại.

## 9. Mapping với tích hợp hiện tại

| UI mới | Nhóm hợp đồng |
|---|---|
| Đăng nhập/tài khoản/dự án | Auth/me/projects/members |
| Admin người dùng/thẻ/cấu hình | Users/cards/enrollments/profile-access/policy/inventory |
| Upload/yêu cầu/rollback | Artifact/release-request/comparison/history |
| Kết nối/PIN | Bridge readers/connect/session/verify-pin/change-pin |
| Ký/nhận hạn mức | Backend challenge/ticket + bridge thao tác thẻ + receipt complete/reconcile |
| Deploy | Prepare/job/verification + runner qua bridge |
| Lịch sử/biên nhận/APDU | API đọc theo quyền, bridge trace đã được che |

Tên màn trong docs là định danh thiết kế, không khẳng định tên class/route Android sẵn có. Nhóm app ánh xạ vào navigation/repository hiện tại, kiểm quyền tại operation boundary. Thiếu hợp đồng thì ghi rõ trước khi làm; không đưa private key, runner token, ADB hoặc thuật toán ký thay thẻ vào APK.

## 10. Nghiệm thu và bàn giao cho nhóm app

1. Thiết kế đủ M-C01…04, M-A01…03, M-D01…03, M-P01…06; có trạng thái trống/lỗi/đang tải/mất kết nối/quyền bị gỡ.
2. Kiểm tra tối thiểu 360, 393, 430dp; hướng ngang, màn lớn, bàn phím mở và cỡ chữ hệ thống 200%. Giữ vùng chạm 48dp.
3. Thiết kế bottom nav/hub cho từng role và multi-role; không lẫn “Quản lý thẻ” với “Thẻ của tôi”.
4. Luồng tài khoản mới/cấp thẻ/PIN/Connect phải đi hết bằng UI; PIN có nhãn đúng, không có trạng thái im lặng sau khi bấm.
5. Review/ký, nhận hạn mức, đổi PIN và triển khai là các thao tác riêng, có consent đúng context; không yêu cầu chép ID.
6. Kiểm chứng thực tế Oracle qua bridge và runner sau khi nhóm app xây; mock/Preview không thay nghiệm thu Live.
7. Bàn giao component, token, màn từng trạng thái, prototype điều hướng và mapping API. Đợt docs này chỉ xác định thiết kế và tiêu chí, chưa cung cấp APK hay prototype chạy.
