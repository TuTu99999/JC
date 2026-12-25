# AGENTS.md — Quy tắc cho Codex khi xây web ReleasePass

Quy tắc cho mọi thay đổi trong `web/`. Tài liệu nghiệp vụ gốc là `../WEB_ARCHITECTURE.md`; khi file này và tài liệu gốc mâu thuẫn, **tài liệu gốc thắng**, và ghi mâu thuẫn vào `../docs/CONTRACT_DECISIONS.md`.

## 1. Phạm vi

- Chỉ sửa trong `web/`. Không sửa `backend/`, `tools/`, `contracts/`.
- Backend nằm ở `../backend`, chạy tại `http://127.0.0.1:8000`. **Đợt 3 vai trò:** web nhúng frame cục bộ của bridge (`http://127.0.0.1:8766`) cho thao tác thẻ/PIN theo `../docs/ROLE_SPEC_3.md` mục 8, chỉ qua component `src/bridge/BridgeFrame.tsx`. React không nhận PIN/token, không gọi API bridge bằng fetch, chỉ nhận postMessage đã kiểm origin rồi đọc lại trạng thái từ backend. Khi dev, dùng frame giả trong mock MSW; phía backend vẫn giả lập bằng `tools/card_sim` và `tools/runner_sim`. (Quy tắc cũ "handoff sang app, không gọi bridge 8765" bị thay thế.)
- **Nguồn sự thật của schema là `../contracts/backend.openapi.json`.** Sinh type bằng `openapi-typescript` vào `src/types/generated/` (`npm run gen:api`). Không tự viết type tay cho endpoint đã có trong OpenAPI. Endpoint chưa có trong OpenAPI → đặt trong `src/api/endpoints/extended/`, đánh dấu `// ASSUMPTION:`, liệt kê trong `docs/API_ASSUMPTIONS.md` và mock bằng MSW.
- **Khi chưa có backend** (chưa có file OpenAPI): `docs/API_ASSUMPTIONS.md` là hợp đồng tạm cho toàn bộ API; type viết tay trong `src/types/api.ts` / `src/types/extended.ts`; mọi màn hình chạy trên mock MSW. Mọi field mới hoặc thay đổi field phải cập nhật API_ASSUMPTIONS.md trước, vì backend sẽ được xây theo file này. Mock phải làm đúng các ràng buộc phía server (quyền, trạng thái, idempotency, revision) để không che giấu lỗi.

## 2. Tech stack (cố định, không tự đổi)

- Vite + React 18 + TypeScript `strict: true`
- React Router v6 (route đúng như bảng mục 3)
- TanStack Query v5 cho fetch, cache, polling
- React Hook Form + Zod cho form và validate
- Tailwind CSS + shadcn/ui; icon `lucide-react`
- MSW (Mock Service Worker) cho mock API
- Vitest + Testing Library cho unit/component test; Playwright cho E2E trên mock
- Package manager: `npm`

Giao diện tiếng Việt. Mã nguồn, tên biến, commit message bằng tiếng Anh.

## 3. Cấu trúc thư mục

```
src/
  api/            # http client, error mapping, idempotency, từng module endpoint
    client.ts
    errors.ts
    idempotency.ts
    endpoints/    # auth.ts, projects.ts, artifacts.ts, requests.ts, deployments.ts, cards.ts, admin.ts, extended/*.ts
  types/          # domain types (hoặc generated/ khi có OpenAPI)
  auth/           # AuthProvider (token chỉ trong memory), useMe, permission helpers
  features/       # mỗi màn hình một thư mục: components, hooks, tests
  components/     # UI dùng chung: StatusBadge, CopyField, HandoffPanel, ErrorBanner, FrozenBanner, ...
  mocks/          # MSW handlers + seed data + mock state machine
  lib/            # format thời gian epoch, BigInt helpers, poll helpers
  routes.tsx
docs/
  API_ASSUMPTIONS.md   # chỉ các endpoint CHƯA có trong OpenAPI
```

## 4. Lệnh

- `npm run dev` — chạy với backend thật qua Vite proxy (`/api` → `http://127.0.0.1:8000`)
- `npm run dev:mock` — chạy với MSW (`VITE_API_MODE=mock`)
- `npm run lint`, `npm run typecheck`, `npm run test`, `npm run test:e2e`, `npm run build`

Trước khi báo xong bất kỳ task nào: `lint`, `typecheck`, `test`, `build` phải pass. Báo kết quả thật, kể cả khi fail.

## 5. Quy tắc bắt buộc (bất biến bảo mật & nghiệp vụ)

1. **Token**: `Authorization: Bearer <token>` lưu **chỉ trong memory** (React state/module variable). Không localStorage, sessionStorage, cookie, URL, log. Reload trang = đăng nhập lại. Không có refresh token.
2. **Không PIN trên web.** Không có ô nhập PIN, không gọi bridge, không gửi `X-Bridge-Token`, không đụng runner token, không gọi `/runner/jobs/...`.
3. **Idempotency-Key** (endpoint đánh dấu `K`): mỗi *ý định* của người dùng sinh 1 key (UUID). Retry do mất phản hồi dùng **cùng key + cùng body**. Ý định mới → key mới. Viết helper `useIdempotentMutation`.
4. **Revision / expected_version**: luôn gửi revision hiện tại. Lỗi `409 VERSION_CONFLICT` → refetch và báo người dùng, không ghi đè mù.
5. **Số lớn**: `sign_counter`, `version_code`, số dư hạn mức, counter là **string** trong type; so sánh bằng `BigInt`. Không ép `Number`.
6. **Thời gian**: backend trả epoch **giây**; nhân 1000 khi hiển thị. Hiển thị theo giờ Việt Nam.
7. **Không tự tính hash/descriptor/permission APK** ở frontend. Hash lấy từ backend; form không có ô nhập hash.
8. **Ẩn nút chỉ là UX.** Quyền tính từ `GET /me` (`system_capabilities`, `projects[].capabilities`) qua một module duy nhất `src/auth/permissions.ts`. Mọi nút gọi mutation đều qua helper này; không rải logic quyền trong component.
9. **Admin không tự có role dự án.** `is_admin` không suy ra DEVELOPER/APPROVER. Admin muốn upload/duyệt/cài phải có membership tương ứng (xem ma trận mục 2).
10. **Requester không được là approver** của cùng request: loại khỏi danh sách chọn approver.
11. **Không giả thành công.** Trạng thái chỉ đổi khi backend trả về. Không có nút "đánh dấu SUCCEEDED", không bypass freeze/quorum/verification.
12. **Polling** 5–15 giây chỉ khi tab visible (`refetchIntervalInBackground: false`); dừng khi logout hoặc nhận 401/403.
13. **Lỗi**: map theo bảng mục 7 (401 → về `/login`; 403; 409; 422 → gắn lỗi vào field; 429 → đếm ngược, không tự login lại; 503 `BACKUP_IN_PROGRESS` → banner, khóa mutation, đọc `Retry-After`). Luôn hiển thị `X-Correlation-ID` trong chi tiết lỗi, có nút copy. Không log body chứa password.
14. **Upload APK**: `Content-Type: application/octet-stream`, body là raw file, query `project_id`, tối đa 100 MiB (check client-side trước khi gửi), có progress.

## 6. Mock và tính năng mở rộng (mục 8, 10–15)

- API mở rộng (mục 8, 13) nào chưa có trong OpenAPI thì gom vào `src/api/endpoints/extended/` và mock trong `src/mocks/`. Khi backend đã có endpoint đó trong OpenAPI, chuyển sang type generated và bật flag ở chế độ backend thật.
- Mỗi nhóm tính năng mở rộng có feature flag trong `src/config/features.ts`:
  `members, profileV3, quota, quotaGrants, apkCompare, verification, dualApproval, releaseFreeze, runnerList`.
  Mặc định **bật khi `VITE_API_MODE=mock`, tắt khi chạy backend thật**.
- Flag tắt → màn hình hiển thị trạng thái "Chức năng cần backend hỗ trợ (chưa có API)", không gọi API, không hiện số liệu giả.
- Riêng chọn approver khi chưa có `GET /projects/{id}/members`: ở chế độ backend thật, cho nhập `approver_id` (UUID) thủ công kèm cảnh báo; có flag `members` thì dùng dropdown.
- Mock phải mô phỏng đúng state machine (request, approval, job, grant, freeze) và các lỗi nghiệp vụ để test được luồng chặn.

## 7. Cách làm việc

- Sau mỗi thay đổi đáng kể, cập nhật `../docs/PROGRESS.md` mục Web (đã làm, chưa làm, giả định mới).
- Viết test cho permission helper, idempotency, error mapping, BigInt/time format và mỗi luồng chặn quan trọng.
- Không thêm thư viện ngoài danh sách mục 2 nếu không ghi lý do vào `docs/PROGRESS.md`.
- Không xóa/sửa `../WEB_ARCHITECTURE.md`.
- Mọi lệnh npm chạy trong `web/` (ví dụ `cd web && npm run test`).
