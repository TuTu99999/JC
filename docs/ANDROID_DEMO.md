# App ReleasePass Demo cho Android Emulator

Bản thiết kế giao diện/API/role cho nhóm app ở [APP_ARCHITECTURE.md](APP_ARCHITECTURE.md); bản web tương ứng ở [WEB_ARCHITECTURE.md](WEB_ARCHITECTURE.md). Bridge đã tích hợp applet V2, frontend gọi API mức cao; giao diện archive/lịch sử của sản phẩm cần xây theo bản thiết kế.

APK native nằm tại `D:\JavaCard\build\android-demo\releasepass-demo.apk`. Source Java và manifest nằm trong `android-demo`. Bản này dùng Android Views, làm client cho các API của project và chứa các màn hình Trang chủ, Thẻ/PIN, Phát hành, Lịch sử, Admin.

## Mở app

Chạy nguyên lệnh trong PowerShell trên laptop.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\scripts\open_android.py'
```

Launcher khởi động Oracle/backend/bridge nếu cần, dùng Pixel_7 với serial emulator-5554, cài APK và mở app. Nếu Emulator đang chạy nền và cần cửa sổ mới, dùng tùy chọn sau khi đã kết thúc các job đang chạy.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\scripts\open_android.py' --restart-emulator
```

Launcher kiểm tra job PREPARED/STARTED/UNKNOWN và yêu cầu đối soát trước khi restart Emulator. Khi Emulator khởi động lần đầu, cần chờ Android sẵn sàng. Nếu System UI báo treo trong lúc khởi động, bấm Wait và đợi giao diện hệ thống phản hồi.

## Kết nối thẻ Oracle

Luồng hoạt động đi từ APK Android tới bridge trên laptop, rồi qua Windows PC/SC đến applet trong Oracle Simulator. Backend quản lý danh tính và hiệu lực chữ ký. Runner trên laptop dùng ADB để cài APK mục tiêu lên Emulator.

Android truy cập hai cổng loopback thông qua ADB reverse.

```text
Android 127.0.0.1:8000 → ADB reverse → laptop 127.0.0.1:8000
Android 127.0.0.1:8765 → ADB reverse → laptop 127.0.0.1:8765
bridge → Oracle Java Card PCSC Reader 0 → ReleasePass applet
```

Hai dịch vụ trên laptop tiếp tục bind vào loopback. Giữ Oracle và laptop hoạt động trong lúc sử dụng app. Sau khi restart ADB/Emulator, mở lại launcher để thiết lập đường hầm. Khi web hoặc app khác đang giữ đầu đọc, ngắt thẻ ở giao diện đó trước.

## Kịch bản demo

1. Mở **Thẻ/PIN**, bấm **Kết nối thẻ Oracle**, **Điền PIN demo**, rồi **Xác thực và đọc hồ sơ**. App hiển thị hồ sơ và biên nhận được đọc từ applet.
2. Mở **Phát hành**, chọn APK v2.0, nhập lý do, bấm **Tạo và gửi yêu cầu**. Phần này gọi API bằng tài khoản Developer lab.
3. Bấm **Lấy bản mô tả để ký**, xem package/version/SHA-256/đích, đóng hộp xem bằng **Đã xem**. Bấm **Điền PIN để ký**, rồi **Ký quyết định đang hiển thị** bằng vai trò Approver.
4. Khi approval ISSUED, bấm **Chuẩn bị cài**, sau đó **Chạy cài hoặc đối soát job**. Chờ SUCCEEDED và hash thực tế. Runner tiêu thụ approval khi commit, kiểm tra APK được kéo lại từ Emulator.
5. Mở **Lịch sử**, chọn deployment v1.0 thành công cũ và **Tạo rollback về bản 1.0**. App chuyển về Phát hành. Lấy descriptor, nhập PIN và ký riêng trước khi chuẩn bị/chạy cài.
6. Tạo và duyệt yêu cầu v2 mới. Bấm **Tạo bản mô tả hủy duyệt**, xem nội dung, nhập PIN và ký. Approval chuyển REVOKED, chuẩn bị cài bị chặn.
7. Trong **Thẻ/PIN**, có thể cập nhật hồ sơ rồi đồng bộ, đổi PIN bằng PIN cũ/mới, đọc biên nhận hoặc gửi lại biên nhận để khôi phục phản hồi ký. Đổi PIN và chu kỳ được kiểm tra bởi API/applet đã có.
8. Trong **Admin**, chỉnh chu kỳ PIN hoặc khóa ký từ 1 đến 365 ngày. Hủy khẩn cấp yêu cầu chọn một approval ISSUED và xác nhận trên app. Xem tài liệu PIN_POLICY.md và KEY_LIFECYCLE.md trước khi rút ngắn chu kỳ đang dùng.
9. Bấm **Ngắt thẻ và đăng xuất demo** trong Admin khi kết thúc. Bấm Back để đóng Activity cũng yêu cầu nhả phiên đầu đọc.

App có **Chọn APK để tải lên**, mở trình chọn tệp Android. Launcher chép APK mẫu hiện có vào `Download/ReleasePassDemo` sau khi đối chiếu SHA-256 trên laptop. Backend tiếp tục kiểm tra chữ ký APK, package/certificate policy và metadata khi upload. Chọn APK đã có trong danh sách cũng đủ để chạy kịch bản chính.

Nếu mất phản hồi khi cài, dùng Lịch sử để chọn đúng job PREPARED/STARTED/UNKNOWN và đối soát cùng deployment ID. Không tạo một job cài mới chỉ để thử lại mạng. Khi mất phản hồi ký, đọc và gửi lại biên nhận đã có trên thẻ.

## Phiên demo và giới hạn

Launcher cấp sẵn các token của năm vai trò lab và pairing trong file riêng của app thông qua stdin của ADB run-as. Token/PIN không nằm trong đối số adb hoặc trong APK. App đọc PIN demo vào bộ nhớ rồi xóa trường PIN khỏi file cấu hình. Phiên đăng nhập hết hạn theo backend sau khoảng một giờ. Mở lại launcher để cấp phiên mới.

APK là bản debug để launcher nhập cấu hình vào bộ nhớ riêng của app bằng run-as. Cấu hình và token thuộc môi trường lab. APK cần bộ dữ liệu demo đã chuẩn bị trên laptop và hai đường hầm ADB. Việc cài riêng APK lên điện thoại khác cần môi trường kết nối và đăng nhập phù hợp.

Ảnh hiển thị thật được kiểm tra bằng screencap của Android SDK. Công cụ điều khiển cửa sổ Windows báo `window crop is outside captured monitor`, nên vòng bấm giao diện tự động qua Windows chưa hoàn tất. Kiểm thử E2E chạy client Java được ship trong APK, ở bên trong Android Emulator, qua mạng/Oracle/PCSC/runner thật.

Quản trị người dùng, cấp ảnh thẻ mới và các màn hình web/app sản phẩm hoàn chỉnh tiếp tục dùng API và tài liệu đặc tả để nhóm giao diện tích hợp. Bản demo tập trung vào các nghiệp vụ thẻ và phát hành đã nêu ở trên.

## Build và kiểm thử

Máy dùng Android SDK build-tools 35.0.0, android.jar API 32 và JDK tại D:\DevTools\Corretto25. Build script gọi javac, D8, aapt2, zipalign và apksigner của SDK đã cài. APK có network security config chỉ cho HTTP loopback 127.0.0.1/localhost, hỗ trợ Android API 26 trở lên.

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
.\.venv\Scripts\python.exe scripts/build_android_demo.py
.\.venv\Scripts\python.exe scripts/open_android.py --test
```

Tùy chọn --test build và cài một APK instrumentation riêng, gọi DemoClient thực tế trong Android để xác thực/đọc hồ sơ qua Oracle, ký/cài v2, ký rollback/cài v1, ký hủy và xác nhận bị chặn cài, rồi đối chiếu bốn biên nhận mới trên thẻ. Báo cáo nằm ở `build/reports/android-demo-e2e.json`. Khi test kết thúc, launcher mở lại app để thao tác bằng tay.

Mỗi lần E2E tạo thêm bốn biên nhận. Thẻ V2 giữ lô 32 ô; bridge tự archive có ACK rồi giải phóng để ký tiếp, giữ counter. Test launcher ở tests/test_android_demo.py kiểm tra truyền bí mật qua stdin và chặn restart khi có job đang hoạt động. Các kiểm thử backend/applet/runner tiếp tục áp dụng vì app dùng cùng API.
