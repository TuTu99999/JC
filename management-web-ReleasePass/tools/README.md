# Công cụ mô phỏng ReleasePass

Chạy các lệnh từ `backend/` với API dev đang chạy và dữ liệu đã được tạo bằng
`uv run python -m app.cli seed-dev`. Xem cách cấu hình APK policy và runner trong
[README gốc](../README.md).

## Card simulator

Enroll thẻ cho `appr1` bằng phiên Admin. Sau khi Admin cấp quota, `appr1` nhận
quota bằng phiên của mình. `dev1` tải APK, tạo yêu cầu và gửi duyệt cho `appr1`.

```powershell
uv run python ../tools/card_sim --user admin enroll <appr1-user-id>
uv run python ../tools/card_sim --user appr1 claim-grant <grant-id>
uv run python ../tools/card_sim --user appr1 sign-request <request-id> <card-id>
```

`sign-request` xác nhận bản so sánh APK rồi tạo và ký challenge trong cùng phiên.
`change-pin <card-id>` mô phỏng sự kiện đổi PIN. Trạng thái thẻ giả lập nằm trong
`card_sim/.cards/`.

## Runner simulator

Dùng phiên `appr1` gọi `POST /deployments/prepare` với `approval_id` và
`runner_id`. Lưu token runner đã được Admin cấp vào file riêng và dùng ID job trả về.

```powershell
uv run python ../tools/runner_sim run <deployment-id> --runner-token-file <path> --approver-user appr1
```

Runner tải APK, đối chiếu SHA-256, commit với cả hai token rồi gửi kết quả mô phỏng.
`--simulate failed`, `--simulate timeout` và `--simulate tampered` lần lượt thử
lỗi cài, mất báo cáo và sai SHA-256.

Bản sửa lệnh nhận quota và cờ runner nằm trong
[bản vá simulator](../docs/simulators-3-roles.patch). Áp dụng từ gốc repo bằng
`git apply docs/simulators-3-roles.patch` khi thư mục hai simulator có quyền ghi.
