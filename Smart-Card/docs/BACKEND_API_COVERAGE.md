> Cập nhật 03/12/2026: giữ API cũ và nối contract Oracle V3 từ backend tích hợp `bb107945`; 22 endpoint `/oracle` được sử dụng qua Bridge native hoặc trực tiếp cho descriptor/checkpoint/grants. Màn Thẻ có đọc/ghi hồ sơ/ảnh, nhận/đối soát quota, archive/ACK; Admin có enrollment/thu hồi. Luồng ký lấy descriptor nhị phân trước xác nhận, complete nhận raw receipt V3. Bảng bên dưới vẫn ghi các API cũ và công cụ proof thủ công tương ứng. Xem [BRIDGE_INTEGRATION.md](BRIDGE_INTEGRATION.md).

# Đối chiếu Android với backend ReleasePass

Ngày đối chiếu: 01/12/2026. Nguồn: `management-web-ReleasePass/backend/app/main.py`, toàn bộ `routers/*.py` và schema tương ứng trong workspace; 101 cặp HTTP method/path. Bảng này xác nhận mã Android có lối gọi tương ứng, **không phải kết quả E2E với server đang chạy**. Không suy ra API từ tài liệu đề xuất.

- **94 endpoint có client Android**: gồm các luồng đã có và phần bổ sung ở giai đoạn 7.
- **3 endpoint cũ dùng nghiệp vụ v2 tương đương**: create/update release và create rollback; không hạ quorum để gọi v1 cho đủ số lượng. Challenge/prepare v1 chỉ dùng cho dữ liệu legacy thực sự.
- **4 endpoint thuộc dịch vụ runner**: bundle, artifact, commit, report. Android yêu cầu prepare/run và quan sát trạng thái; runner giữ trách nhiệm tải và cài APK, dùng credential riêng, báo cáo bằng chứng thực.

## Lối vào trong app

Chọn dự án hoặc chưa chọn dự án → **Công cụ phát hành**. Danh mục phụ thuộc tài khoản/vai trò và dự án hiện tại. Các công cụ theo tài khoản hoạt động khi chưa có dự án. Có lối tắt từ quản trị, chi tiết thẻ, khoản cấp, kho APK, lịch sử, nhóm duyệt, màn ký và kiểm chứng. Đối tượng được chọn trong RecyclerView; xác nhận mutation luôn chỉ rõ đối tượng và tham số. Backend quyết định quyền/trạng thái cuối cùng.

- Admin: tạo/vô hiệu hóa/đổi token runner, cấp thẻ, xác nhận thu hồi vật lý bằng proof, hủy duyệt khẩn cấp, đánh dấu job UNKNOWN, xác nhận đối soát sau restore.
- Chủ thẻ: lấy ticket/hoàn tất tiếp nhận hạn mức, nộp sự kiện PIN, lưu receipt đã ký, đối soát lượt ký. Admin xem được thông tin thẻ theo API nhưng không nhận hoặc nộp receipt hộ chủ thẻ.
- Approver được giao: xuất challenge và nộp chữ ký trong đúng phiên đăng nhập tạo challenge. Máy chủ còn kiểm tra requester, revision, card/key, descriptor, quorum và hiệu lực.
- Người có quyền đọc dự án: tải APK, xuất lịch sử CSV, xem ledger công khai theo dự án. Ledger này không có balance_before/balance_after riêng tư.
- Kiểm tra APK thử nghiệm chỉ mở trong Debug và vẫn chịu gate dev/lab phía backend; kết quả không cập nhật quyền triển khai trong app.

## Bằng chứng từ thẻ

Các HTTP endpoint backend cho ticket/complete/archive/PIN/reconcile đã có schema, vì vậy Android có thể xuất dữ liệu đầu vào và nhập tệp JSON bằng chứng đúng schema để nộp lên máy chủ. Chi tiết từng cấu trúc ở [BRIDGE_INTEGRATION.md](BRIDGE_INTEGRATION.md#bàn-giao-bằng-chứng-backend--giai-đoạn-7).

Đây là bước bàn giao thủ công khi thiếu Bridge HTTP thực. Android không tự phát APDU mới, sinh ECDSA/private key, tạo receipt mẫu, ghi hồ sơ/ảnh vào applet hoặc ACK giải phóng receipt. Cấp thẻ chỉ hoàn tất sau proof nonce hợp lệ; ticket quota chưa cộng số dư; complete quota chỉ thành công sau server kiểm tra receipt. Spend reconcile giải quyết lượt đã tiêu và vô hiệu challenge cũ, **không tạo phê duyệt**. Hoàn tất ký cùng phiên cũ; spend reconcile có thể dùng phiên đăng nhập mới theo backend.

## Tệp và credential

- APK tải theo luồng vào cache riêng, giới hạn 100 MiB, so size/SHA-256 với metadata có xác thực rồi mới cho lưu bằng SAF. App không cài APK tải về. CSV dùng endpoint xuất chính thức và SAF.
- Token tạo/rotate runner tách khỏi UiState và kết quả công khai. Giữ trong RAM tối đa hai phút, xuất một lần qua SAF; xóa khi nền/hết phiên/đổi scope/hết hạn/đóng ViewModel. Không clipboard, log hoặc journal token. Tệp người dùng chọn lưu có `runner_id`, `backend_url`, `token`: bản bàn giao cấp cấu hình, không cam kết là định dạng cấu hình trực tiếp của runner.
- Tệp bằng chứng giới hạn 64 KiB, JSON schema chặt, không nhận PIN/password/token/private_key; uint64 giữ dạng chuỗi. Backend kiểm tra chữ ký thật và binding giao dịch.
- Mutation có Idempotency-Key giữ nguyên body/key cho thử lại có chủ ý trong cùng ViewModel. Endpoint không có key không có nút gửi lại mù. Journal bền chỉ giữ metadata, không giữ payload hoặc credential qua process death.

## Toàn bộ endpoint

| HTTP endpoint | Trạng thái | Luồng sử dụng | Thành phần gọi |
| --- | --- | --- | --- |
| `GET /health` | Android | Công cụ phát hành → Trạng thái dịch vụ | `DefaultBackendToolsRepository` |
| `POST /auth/login` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `POST /auth/logout` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `GET /me` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `GET /users` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `POST /users` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `POST /users/{user_id}/state` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `GET /projects` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `POST /projects` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `GET /projects/{project_id}/members` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `POST /projects/{project_id}/members` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `DELETE /projects/{project_id}/members/{user_id}/{role}` | Android | Đăng nhập / tài khoản / dự án / quản trị | `HttpAccountApi, AccountFeatureApi` |
| `POST /release-requests/{request_id}/signing-challenges` | Android | So sánh / ký / nhóm duyệt / tra cứu kết quả | `HttpApprovalApi, DefaultApprovalRepository` |
| `POST /v2/release-requests/{request_id}/signing-challenges` | Android | So sánh / ký / nhóm duyệt / tra cứu kết quả | `HttpApprovalApi, DefaultApprovalRepository` |
| `GET /signing-challenges/{challenge_id}` | Android | So sánh / ký / nhóm duyệt / tra cứu kết quả | `HttpApprovalApi, DefaultApprovalRepository` |
| `POST /approvals/{approval_id}/revocation-challenges` | Android | So sánh / ký / nhóm duyệt / tra cứu kết quả | `HttpApprovalApi, DefaultApprovalRepository` |
| `POST /signing-challenges/{challenge_id}/complete` | Android | Công cụ phát hành → Nộp chữ ký duyệt/hủy | `DefaultBackendToolsRepository` |
| `GET /approvals/{approval_id}` | Android | So sánh / ký / nhóm duyệt / tra cứu kết quả | `HttpApprovalApi, DefaultApprovalRepository` |
| `GET /release-requests/{request_id}/approvals` | Android | So sánh / ký / nhóm duyệt / tra cứu kết quả | `HttpApprovalApi, DefaultApprovalRepository` |
| `POST /approvals/{approval_id}/emergency-revoke` | Android | Công cụ phát hành → Hủy duyệt khẩn cấp | `DefaultBackendToolsRepository` |
| `GET /cards` | Android | Thẻ / quản trị thẻ / hồ sơ / biên nhận | `AccountFeatureApi, HttpApprovalApi` |
| `GET /cards/key-notices` | Android | Công cụ phát hành → Khóa sắp hết hạn | `DefaultBackendToolsRepository` |
| `GET /cards/pin-notices` | Android | Công cụ phát hành → PIN sắp hết hạn | `DefaultBackendToolsRepository` |
| `POST /cards/enrollments` | Android | Công cụ phát hành → Cấp thẻ: xuất nonce | `DefaultBackendToolsRepository` |
| `POST /cards/enrollments/{enrollment_id}/complete` | Android | Công cụ phát hành → Cấp thẻ: nhập proof | `DefaultBackendToolsRepository` |
| `GET /cards/{card_id}` | Android | Thẻ / quản trị thẻ / hồ sơ / biên nhận | `AccountFeatureApi, HttpApprovalApi` |
| `GET /cards/{card_id}/keys` | Android | Công cụ phát hành → Lịch sử khóa thẻ | `DefaultBackendToolsRepository` |
| `POST /cards/{card_id}/revoke` | Android | Thẻ / quản trị thẻ / hồ sơ / biên nhận | `AccountFeatureApi, HttpApprovalApi` |
| `POST /cards/{card_id}/rotation-policy` | Android | Thẻ / quản trị thẻ / hồ sơ / biên nhận | `AccountFeatureApi, HttpApprovalApi` |
| `POST /cards/{card_id}/pin-policy` | Android | Thẻ / quản trị thẻ / hồ sơ / biên nhận | `AccountFeatureApi, HttpApprovalApi` |
| `GET /me/profile` | Android | Thẻ / quản trị thẻ / hồ sơ / biên nhận | `AccountFeatureApi, HttpApprovalApi` |
| `GET /me/receipt-archives` | Android | Thẻ / quản trị thẻ / hồ sơ / biên nhận | `AccountFeatureApi, HttpApprovalApi` |
| `GET /cards/{card_id}/receipt-archives` | Android | Công cụ phát hành → Biên nhận theo thẻ | `DefaultBackendToolsRepository` |
| `POST /cards/{card_id}/receipt-archives` | Android | Công cụ phát hành → Lưu biên nhận từ thẻ | `DefaultBackendToolsRepository` |
| `POST /cards/{card_id}/pin-events` | Android | Công cụ phát hành → Nộp sự kiện PIN | `DefaultBackendToolsRepository` |
| `POST /cards/{card_id}/revocation-sync` | Android | Công cụ phát hành → Nộp xác nhận thu hồi | `DefaultBackendToolsRepository` |
| `POST /deployments/prepare` | Android | Triển khai / lịch sử / quản trị audit | `HttpDeploymentApi, AccountFeatureApi` |
| `POST /v2/deployments/prepare` | Android | Triển khai / lịch sử / quản trị audit | `HttpDeploymentApi, AccountFeatureApi` |
| `GET /deployments/{deployment_id}` | Android | Triển khai / lịch sử / quản trị audit | `HttpDeploymentApi, AccountFeatureApi` |
| `GET /devices/{device_id}/deployments` | Android | Triển khai / lịch sử / quản trị audit | `HttpDeploymentApi, AccountFeatureApi` |
| `POST /deployments/{deployment_id}/mark-unknown` | Android | Công cụ phát hành → Ghi nhận job UNKNOWN | `DefaultBackendToolsRepository` |
| `GET /runner/jobs/{deployment_id}/bundle` | Runner | Runner tải bundle/APK, commit hoặc report; Android prepare/run/đọc kết quả | `Dịch vụ runner trên máy tính` |
| `GET /runner/jobs/{deployment_id}/artifact` | Runner | Runner tải bundle/APK, commit hoặc report; Android prepare/run/đọc kết quả | `Dịch vụ runner trên máy tính` |
| `POST /runner/jobs/{deployment_id}/commit` | Runner | Runner tải bundle/APK, commit hoặc report; Android prepare/run/đọc kết quả | `Dịch vụ runner trên máy tính` |
| `POST /runner/jobs/{deployment_id}/report` | Runner | Runner tải bundle/APK, commit hoặc report; Android prepare/run/đọc kết quả | `Dịch vụ runner trên máy tính` |
| `GET /projects/{project_id}/history` | Android | Triển khai / lịch sử / quản trị audit | `HttpDeploymentApi, AccountFeatureApi` |
| `GET /projects/{project_id}/history.csv` | Android | Công cụ phát hành → Xuất lịch sử CSV | `DefaultBackendToolsRepository` |
| `GET /audit-events` | Android | Triển khai / lịch sử / quản trị audit | `HttpDeploymentApi, AccountFeatureApi` |
| `GET /projects/{project_id}/apk-policy` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `PUT /projects/{project_id}/apk-policy` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `GET /projects/{project_id}/environments` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `POST /projects/{project_id}/environments` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `GET /environments/{environment_id}/devices` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `POST /environments/{environment_id}/devices` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `POST /devices/{device_id}/runner` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `GET /runners` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `POST /runners` | Android | Công cụ phát hành → Tạo runner | `DefaultBackendToolsRepository` |
| `POST /runners/{runner_id}/disable` | Android | Công cụ phát hành → Vô hiệu hóa runner | `DefaultBackendToolsRepository` |
| `POST /runners/{runner_id}/rotate-token` | Android | Công cụ phát hành → Đổi token runner | `DefaultBackendToolsRepository` |
| `POST /artifacts` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `GET /artifacts` | Android | Kho APK / quản trị môi trường, thiết bị, runner | `HttpReleaseApi, AccountFeatureApi` |
| `GET /artifacts/{artifact_id}` | Android | Công cụ phát hành → Chi tiết tệp APK | `DefaultBackendToolsRepository` |
| `GET /artifacts/{artifact_id}/download` | Android | Công cụ phát hành → Tải APK + kiểm tra SHA-256 | `DefaultBackendToolsRepository` |
| `PUT /me/profile` | Android | Hồ sơ / ảnh cá nhân | `AccountFeatureApi` |
| `PUT /me/profile/photo` | Android | Hồ sơ / ảnh cá nhân | `AccountFeatureApi` |
| `GET /me/profile/photo` | Android | Hồ sơ / ảnh cá nhân | `AccountFeatureApi` |
| `GET /cards/{card_id}/profile/photo` | Android | Công cụ phát hành → Ảnh theo thẻ | `DefaultBackendToolsRepository` |
| `GET /me/quota` | Android | Công cụ phát hành → Hạn mức của tôi | `DefaultBackendToolsRepository` |
| `GET /cards/{card_id}/quota` | Android | Hạn mức / khoản cấp / ledger | `HttpQuotaApi` |
| `POST /cards/{card_id}/quota-grants` | Android | Hạn mức / khoản cấp / ledger | `HttpQuotaApi` |
| `GET /cards/{card_id}/quota-grants` | Android | Hạn mức / khoản cấp / ledger | `HttpQuotaApi` |
| `POST /quota-grants/{grant_id}/cancel` | Android | Hạn mức / khoản cấp / ledger | `HttpQuotaApi` |
| `POST /quota-grants/{grant_id}/claim` | Android | Công cụ phát hành → Xuất phiếu tiếp nhận | `DefaultBackendToolsRepository` |
| `POST /quota-grants/{grant_id}/complete` | Android | Công cụ phát hành → Nộp biên nhận tiếp nhận | `DefaultBackendToolsRepository` |
| `GET /me/quota-transactions` | Android | Hạn mức / khoản cấp / ledger | `HttpQuotaApi` |
| `GET /cards/{card_id}/quota-transactions` | Android | Hạn mức / khoản cấp / ledger | `HttpQuotaApi` |
| `GET /projects/{project_id}/quota-transactions` | Android | Công cụ phát hành → Ledger công khai theo dự án | `DefaultBackendToolsRepository` |
| `POST /signing-challenges/{challenge_id}/quota-reconcile` | Android | Công cụ phát hành → Đối soát lượt ký | `DefaultBackendToolsRepository` |
| `GET /quota-reconciliation` | Android | Hạn mức / khoản cấp / ledger | `HttpQuotaApi` |
| `POST /quota-reconciliation/confirm` | Android | Công cụ phát hành → Xác nhận đối soát sau khôi phục | `DefaultBackendToolsRepository` |
| `GET /projects/{project_id}/approval-policy` | Android | Chính sách / freeze / nhóm duyệt | `AccountFeatureApi, HttpReleaseApi, HttpApprovalApi` |
| `PUT /projects/{project_id}/approval-policy` | Android | Chính sách / freeze / nhóm duyệt | `AccountFeatureApi, HttpReleaseApi, HttpApprovalApi` |
| `GET /projects/{project_id}/release-control` | Android | Chính sách / freeze / nhóm duyệt | `AccountFeatureApi, HttpReleaseApi, HttpApprovalApi` |
| `POST /projects/{project_id}/freeze` | Android | Chính sách / freeze / nhóm duyệt | `AccountFeatureApi, HttpReleaseApi, HttpApprovalApi` |
| `POST /projects/{project_id}/unfreeze` | Android | Chính sách / freeze / nhóm duyệt | `AccountFeatureApi, HttpReleaseApi, HttpApprovalApi` |
| `GET /release-requests/{request_id}/approval-group` | Android | Chính sách / freeze / nhóm duyệt | `AccountFeatureApi, HttpReleaseApi, HttpApprovalApi` |
| `GET /release-requests` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `GET /release-requests/{request_id}` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `POST /release-requests` | Tương đương v2 | Cùng nghiệp vụ qua `/v2/release-requests`; giữ quorum 1–2 người duyệt | `HttpReleaseApi / HttpDeploymentApi` |
| `POST /v2/release-requests` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `POST /rollback-requests` | Tương đương v2 | Cùng nghiệp vụ qua `/v2/rollback-requests`; giữ quorum 1–2 người duyệt | `HttpReleaseApi / HttpDeploymentApi` |
| `POST /v2/rollback-requests` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `PUT /release-requests/{request_id}` | Tương đương v2 | Cùng nghiệp vụ qua `/v2/release-requests/{request_id}`; giữ quorum 1–2 người duyệt | `HttpReleaseApi / HttpDeploymentApi` |
| `PUT /v2/release-requests/{request_id}` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `POST /release-requests/{request_id}/submit` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `POST /release-requests/{request_id}/withdraw` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `POST /release-requests/{request_id}/reject` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `POST /release-requests/{request_id}/resubmit` | Android | Yêu cầu / nháp / vòng duyệt / rollback | `HttpReleaseApi, HttpDeploymentApi` |
| `GET /release-requests/{request_id}/comparison` | Android | So sánh / kiểm chứng | `HttpApprovalApi` |
| `GET /release-requests/{request_id}/verification` | Android | So sánh / kiểm chứng | `HttpApprovalApi` |
| `POST /release-requests/{request_id}/verification-tests` | Android | Công cụ phát hành → Kiểm tra APK thử nghiệm (Debug, backend dev/lab) | `DefaultBackendToolsRepository` |
