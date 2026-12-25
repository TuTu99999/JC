> Cá nhân hóa theo vai trò: `RoleUiPolicy` lọc các mục Trang chủ/Thêm và Công cụ phát hành theo tài khoản + dự án hiện tại. Thẻ/hồ sơ/hạn mức cá nhân dành cho Approver, triển khai dành cho Operator, quản trị/cấp hạn mức dành cho Admin; các mục đọc yêu cầu/APK/lịch sử dùng chung người có quyền đọc dự án. Thông tin dịch vụ/ghép nối chỉ hiện cho Admin/Approver/Operator. Admin không có role Approver không hiện xác thực/đọc thẻ cá nhân hoặc Đổi PIN trong menu thẻ; vẫn có cấp thẻ và đồng bộ thu hồi.
>
> ViewPager trước đăng nhập giữ 8 trang tổng quan. Sau đăng nhập, thêm nội dung riêng Admin/Thẻ/Auditor và lọc phần thao tác theo hợp các role của dự án đang chọn, không suy vai trò từ dự án khác. Chưa chọn dự án chỉ có phần chung và quản trị toàn hệ thống nếu là Admin. Caption hiển thị đối tượng hướng dẫn; tiến độ theo số trang thực tế. Lưu trang bằng mã nội dung trong SavedStateHandle, không dùng vị trí cố định khi danh sách role thay đổi. Nếu nội dung không còn phù hợp thì về tổng quan. Bổ sung unit test cho khác dự án, nhiều role, mất quyền và Admin không thừa hưởng role nghiệp vụ; không chạy UI test.

> Hướng dẫn luồng chính: thêm destination root `flow_guide` với `FlowGuideFragment`, `FlowGuideViewModel` lưu chỉ số trang bằng SavedStateHandle và ViewPager2. Có 8 trang: tổng quan, vai trò, chuẩn bị, tạo yêu cầu, ký duyệt, triển khai, rollback, kết quả chưa rõ. Lối vào tại Đăng nhập và Thêm; không yêu cầu đăng nhập/chọn dự án, không tự bật. Có vuốt ngang, Trước/Tiếp, tiến độ, Đóng/Hoàn tất; từng trang cuộn dọc, danh sách dùng RecyclerView. Layout chung cả Live/Preview. Hướng dẫn theo tình huống dạng bottom sheet được giữ lại.

> Bổ sung dialog/sheet/hướng dẫn 03/12/2026: `dialog_confirmation.xml`, `dialog_card_pin.xml`, `bottom_sheet_actions.xml`, `bottom_sheet_guide.xml`, `item_guide_step.xml`; danh sách chọn dùng RecyclerView. Dialog PIN dùng cho xác thực, ký duyệt, nhận hạn mức và hoàn tất cấp thẻ. Sheet chọn đầu đọc/thẻ/chủ thẻ/grant/thao tác có chặn lựa chọn sau đổi scope. Hướng dẫn theo 6 chủ đề mở qua nút Hướng dẫn/Cách xử lý, không tự bật. Xác nhận đăng xuất/ngắt thẻ/triển khai/thu hồi có nội dung phù hợp; mã PIN không được lưu lại và modal đóng khi màn dừng. Dùng chung hai flavor; không chạy UI test.

> Cập nhật 03/12/2026: Cài đặt kết nối có layout riêng dùng chung hai flavor, nằm ngoài các tab để truy cập trước đăng nhập. Toàn bộ URL/đầu đọc/mã ghép nối đặt tại đây; các màn đăng nhập, thẻ/ký/cấp thẻ và xác nhận triển khai không còn form cấu hình kỹ thuật. Pairing chỉ giữ trong phiên RAM. Menu thử nghiệm đã ẩn khỏi luồng thông thường.

# ReleasePass — giao diện Android XML dùng chung

Ứng dụng dùng Kotlin, Android Views/XML, Material Components, một `MainActivity` và Nav Graph có 43 destination Fragment. Live và Preview dùng **cùng layout, Fragment, Controller, ViewModel và repository**. Sửa giao diện tại `app/src/main/res/layout` áp dụng cho cả hai flavor.

## Chạy ứng dụng

- `liveDebug`: dữ liệu HTTP thật, người dùng đăng nhập và chọn dự án.
- `previewDebug`: tự mở tài khoản/dự án minh họa bằng dữ liệu offline. Vẫn sử dụng đầy đủ luồng MVVM của cùng giao diện; các thao tác thay đổi nghiệp vụ, tải tệp và kết nối Bridge/runner trả trạng thái chỉ xem trước. Không dùng credential hoặc PIN thật.
- `liveRelease`: HTTPS, cần cấu hình backend triển khai. `previewRelease` bị tắt.

Hai flavor có application ID riêng, có thể cài song song. Không còn `BuildConfig.PREVIEW_MODE`, nhánh inflate riêng cho Preview hoặc layout trong `src/live/res`/`src/preview/res`.

## Cấu trúc

```text
src/main/
  java/.../AppScreens.kt             Registry route → layout + tiêu đề
  java/.../MainActivity.kt           Host NavController và workspace
  java/.../ReleasePassFragment.kt    Bind các controller dùng chung
  java/.../ui/                      Fragment, Controller, ViewModel, Adapter
  java/.../core/AppContainer.kt      Nối repository với transport theo flavor
  res/layout/                       Một bộ XML chung
  res/navigation/nav_graph.xml      43 destination; tools:layout khớp registry
src/live/java/.../data/
  VariantDataSource.kt              HTTP thật; không tự đăng nhập
src/preview/
  java/.../data/VariantDataSource.kt Phiên mẫu và dữ liệu offline
  java/.../data/PreviewTransport.kt  Đọc fixture; không fallback sang mạng
  java/.../data/PreviewAccess.kt     Giới hạn đọc và phiên mẫu
  assets/preview_catalog.json       Dữ liệu minh họa, chỉ đóng gói Preview
```

Luồng chung: **Fragment/Controller → ViewModel + StateFlow → Repository → API client → transport theo flavor**. Preview đi qua cùng parser DTO, kiểm tra phạm vi tài khoản/dự án và renderer như Live. Các tên class `Live…Controller` là tên từ lần tích hợp backend trước; hiện chúng bind cả hai flavor.

## Layout Activity, Fragment và phần dùng chung

Có **35 file XML layout**: 1 Activity, 21 layout màn hình, 4 item, 1 bottom sheet, 3 dialog và 5 view dùng chung. Có 43 destination Fragment vì các màn cùng cấu trúc tái sử dụng một XML; mỗi route chỉ có một lựa chọn layout trong `AppScreens`.

`activity_main.xml` thuộc `MainActivity`, chứa header/chọn dự án, `FragmentContainerView` và bottom navigation. Các `fragment_*.xml` dưới đây thuộc màn hình; các `item_*.xml`, `view_*.xml`, dialog và bottom sheet là thành phần tái sử dụng.

| Layout chung | Route sử dụng |
| --- | --- |
| `fragment_backend_tools.xml` | `backend_tools`, `enrollment` |
| `fragment_account_list.xml` | `recovery`, `card_detail`, `receipts`, `receipt_detail`, `archives`, `admin`, `members`, `admin_cards`, `policy`, `release_control`, `audit`, `connection` |
| `fragment_quota_list.xml` | `quota_grants`, `quota`, `quota_history` |
| `fragment_workspace.xml` | `home`, `more` |
| `fragment_login.xml` | `login` |
| `fragment_projects.xml` | `projects` |
| `fragment_release_list.xml` | `requests`, `artifacts` |
| `fragment_request_detail.xml` | `request_detail` |
| `fragment_request_form.xml` | `request_form` |
| `fragment_approval.xml` | `comparison`, `sign`, `approval_group`, `verification`, `card`, `card_auth` |
| `fragment_profile.xml` | `profile` |
| `fragment_photo.xml` | `photo` |
| `fragment_change_pin.xml` | `change_pin` |
| `fragment_quota_claim.xml` | `quota_claim` |
| `fragment_upload.xml` | `upload` |
| `fragment_deployment_list.xml` | `deployments`, `history` |
| `fragment_prepare.xml` | `prepare` |
| `fragment_deployment_detail.xml` | `deployment_detail` |
| `fragment_rollback.xml` | `rollback` |
| `fragment_admin_grant.xml` | `admin_grant` |
| `fragment_unavailable.xml` | `ui_states` |

`fragment_unavailable` dành cho route `ui_states` chưa được mở như tính năng sản phẩm. Các màn đã tích hợp có loading/error/empty ngay trong layout chung của nhóm tính năng, không dùng một bộ màn trạng thái Preview riêng.

## Navigation và vòng đời

- `nav_home`, `nav_requests`, `nav_card`, `nav_history`, `nav_more` là năm graph tab. Login nằm ngoài các tab. Back stack do Navigation Component quản lý.
- Quyền tài khoản/dự án áp dụng thống nhất cho cả hai flavor. Tài khoản mẫu Preview có các vai trò để mở những màn minh họa; đó là dữ liệu mẫu riêng của Preview.
- Màn theo tài khoản như hồ sơ, hạn mức và quản trị có thể mở trước khi chọn dự án theo quyền. Màn theo dự án kiểm tra project scope.
- Dialog gắn với vòng đời view; các trường PIN/pairing được dọn khi dừng màn. Chọn tệp và thao tác bất đồng bộ giữ ràng buộc tài khoản/đối tượng.
- Không giữ navigation hoặc kết quả ký/cài giả trong Controller Preview riêng.

## Quy ước giao diện

- TextView dùng kích thước thích ứng với nội dung; màn dài cuộn, danh sách dùng RecyclerView.
- Nội dung UI thực nằm trong string resources, dữ liệu API bind lúc render. `tools:` chỉ phục vụ Layout Editor.
- Form yêu cầu và upload dùng lại phần nội dung đã có; loading/error/retry được đưa vào `view_release_status` trong vùng cuộn.
- Icons Lucide là VectorDrawable dùng chung; giấy phép tại `THIRD_PARTY_NOTICES.md`.

## Chuyển đổi và kiểm chứng

Đã bỏ layout/binding prototype riêng (`DesignPreview`, `PreviewLists`, `WorkflowLayoutController` và các helper mẫu liên quan), chuyển các layout `view_live_*` thành tên màn/phần dùng chung. Những test UI Preview chỉ phục vụ cấu trúc prototype cũ được gỡ cùng prototype; không thêm hoặc chạy UI test mới trong đợt này.

Các tệp cũ đã có trong Git HEAD trước chuyển đổi. Thay đổi có sẵn của người dùng trong `BackendToolsApi.kt` được giữ nguyên. Build hai flavor đã qua, 82 unit test Live và 85 unit test Preview đều thành công; lint 0 lỗi, 57 cảnh báo mỗi flavor. Kết quả chi tiết ghi ở `docs/validation/shared-layout-checks.txt`; ảnh/log UI ở `docs/previews/` thuộc thiết kế cũ, không xác nhận bộ layout hiện tại.

Đối chiếu nghiệp vụ và giới hạn Bridge tại [ANDROID_IMPLEMENTATION.md](ANDROID_IMPLEMENTATION.md), [BACKEND_API_COVERAGE.md](BACKEND_API_COVERAGE.md) và [BRIDGE_INTEGRATION.md](BRIDGE_INTEGRATION.md).
