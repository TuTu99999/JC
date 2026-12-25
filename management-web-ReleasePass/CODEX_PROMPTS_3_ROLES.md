# Prompt giao việc cho Codex — ReleasePass 3 vai trò (backend + web)

Tài liệu nguồn (đã có trong repo):

- `docs/ROLE_SPEC_3.md` — quyền, luật chặn, API mới, seed, hợp đồng frame bridge. **Ưu tiên cao nhất.**
- `docs/WEB_ARCHITECTURE_3_ROLES.md` — chức năng, màn hình, quy chuẩn UI/UX (mục 7–8).
- `AGENTS.md`, `backend/AGENTS.md`, `web/AGENTS.md` — quy tắc kỹ thuật.

## Chia việc Codex / Claude

| Ai | Việc |
|---|---|
| **Codex** | Toàn bộ code và test theo từng prompt bên dưới: migration, API, quyền, test pytest; web: quyền/menu, design system, các màn, mock MSW, Vitest/Playwright |
| **Claude** | Soạn đặc tả và quyết định (`ROLE_SPEC_3.md`, `CONTRACT_DECISIONS.md`); **review sau mỗi prompt** (diff so với đặc tả, lỗ hổng quyền, PIN/token rò rỉ, test thiếu); review giao diện bằng trình duyệt ở các mốc W2/W4/W6/W7/W9; trả lời khi Codex dừng vì đặc tả không rõ; sửa nhỏ sau review; nghiệm thu cuối |

Lý do: phần viết code nhiều và lặp (endpoint, màn hình, test) giao Codex; phần cần phán đoán (quyết định quyền, bảo mật, đối chiếu đặc tả, chất lượng UI) để Claude, chỉ đọc diff nên tốn ít token.

## Cách dùng

1. Tạo nhánh một lần: `git checkout -b three-roles` (đã tạo). Bật DB: `docker compose up -d --wait db`. Chạy Codex ở **thư mục gốc repo**.
2. Chạy **từng prompt một**, đúng thứ tự, bằng script (đã cấu hình sandbox cho uv/npm/DB):
   `powershell -ExecutionPolicy Bypass -File scripts/codex-prompt.ps1 -Name BE1`
   Mức reasoning: mặc định `low`; thêm `-Effort high` cho prompt nặng về quyền/bảo mật: **BE2, BE4, W4, W6**.
   Log và kết luận của Codex nằm trong `.cache/codex/`. Nếu dán tay vào Codex tương tác, cần cùng cấu hình: `UV_CACHE_DIR=.cache/uv`, `sandbox_workspace_write.network_access=true`, `sandbox_workspace_write.writable_roots=["%APPDATA%/uv/python"]`. Codex chỉ báo xong khi lint/typecheck/test pass và báo kết quả thật.
3. Sau mỗi prompt: nhắn Claude **"review BE1"** (hoặc tên prompt). Claude đọc `git diff`, chạy test, trả danh sách lỗi.
   - Có lỗi lớn → dán danh sách lỗi cho Codex kèm câu: `Sửa các điểm review sau, giữ nguyên phạm vi prompt <tên>:`.
   - Lỗi nhỏ → Claude sửa trực tiếp.
4. Review đạt → commit (`git add -A && git commit -m "<tên prompt>: ..."`) rồi sang prompt sau. Commit theo từng prompt giúp review diff gọn.
5. Codex gặp điểm đặc tả không nói rõ: **dừng, ghi câu hỏi vào `docs/CONTRACT_DECISIONS.md` mục "Câu hỏi mở"**, không tự đoán phần quyền/bảo mật. Mang câu hỏi đến Claude.

## Thứ tự và phụ thuộc

| Bước | Backend | Web (song song được) |
|---|---|---|
| 1 | BE0 → BE1 → BE2 | W2 (design system, chạy trên mock — không phụ thuộc backend) |
| 2 | BE3 | W1 (sau khi BE2 xuất OpenAPI) |
| 3 | BE4 | W3, W4 |
| 4 | BE5 | W5, W6, W7 |
| 5 | — | W8, W9 |

Không chạy hai prompt Codex sửa cùng thư mục cùng lúc. Prompt backend và web chạy song song được vì khác thư mục, nhưng web chỉ dùng API mới sau khi backend đã xuất OpenAPI.

---

## BE0 — Mốc xuất phát và ghi quyết định

```
Đọc AGENTS.md, backend/AGENTS.md, docs/ROLE_SPEC_3.md (toàn bộ), docs/CONTRACT_DECISIONS.md.

Chỉ sửa docs/. Không sửa code.

1. Chạy trong backend/: uv sync, alembic upgrade head (DB theo backend/.env), ruff check ., mypy app, pytest. Chạy trong web/: npm install, npm run lint, npm run typecheck, npm test. Ghi kết quả thật (số test pass/fail, lỗi nếu có) vào docs/PROGRESS.md mục mới "3 role — mốc xuất phát". Nếu DB không chạy được: DỪNG và báo, không tự dựng DB.
2. Thêm vào docs/CONTRACT_DECISIONS.md mục "3 role" liệt kê ngắn mọi điểm [QĐ] trong docs/ROLE_SPEC_3.md (mục, quyết định, tham chiếu), và mục "Câu hỏi mở" (để trống).
3. Liệt kê trong docs/PROGRESS.md mọi chỗ code còn dùng Role.OPERATOR / Role.AUDITOR / 'OPERATOR' / 'AUDITOR' ở backend/, web/src, tools/ (file:dòng). Không sửa.

Kết thúc: báo kết quả thật của bước 1 và danh sách bước 3.
```

---

## BE1 — Mô hình 3 role, migration, seed

```
Đọc docs/ROLE_SPEC_3.md mục 1, 4, 9; backend/AGENTS.md mục 4, 5, 9, 10.

Chỉ sửa backend/ và tools/ (nếu tools dùng tài khoản op1/aud1).

1. app/models/accounts.py: Role chỉ còn DEVELOPER, APPROVER.
2. Migration mới 0013_three_roles đúng mục 4 của ROLE_SPEC_3: chuyển OPERATOR→APPROVER (bỏ qua nếu trùng), xóa AUDITOR kèm ghi audit_events "membership.legacy_role_removed" (dùng service audit hiện có hoặc cùng định dạng mã hóa), đổi enum Postgres project_role sang kiểu mới chỉ 2 giá trị. Docstring ghi rõ downgrade không khôi phục dữ liệu.
3. Schema membership: POST /projects/{id}/members với role khác → 422 VALIDATION_ERROR.
4. app/cli.py seed-dev đúng bảng mục 9 (thêm dev_appr, bỏ op1/aud1). Cập nhật tools/card_sim, tools/runner_sim nếu đang đăng nhập bằng op1 (đổi sang appr1).
5. Chưa đổi guard triển khai (để BE2). Tạm thời các chỗ require_project_role(..., Role.OPERATOR) đổi sang Role.APPROVER để code chạy được, đánh dấu comment "# BE2: move to policy module".
6. Test: migration chạy trên DB có dữ liệu OPERATOR/AUDITOR mẫu → kết quả đúng mục 4 (viết test riêng tạo dữ liệu bằng SQL trước khi upgrade lên head, hoặc test hàm chuyển dữ liệu tách riêng); gán role "OPERATOR" → 422; seed-dev tạo đúng tài khoản. Sửa các test cũ đang dùng OPERATOR/AUDITOR cho khớp mô hình mới, KHÔNG xóa test chặn nghiệp vụ.

Kết thúc: ruff, mypy, pytest, export_openapi; cập nhật docs/PROGRESS.md. Báo kết quả thật.
```

---

## BE2 — Tầng quyền tập trung và test ma trận

```
Đọc docs/ROLE_SPEC_3.md mục 2, 3, 5, 7, 10; backend/AGENTS.md mục 6, 9.

Chỉ sửa backend/.

1. Tạo app/security/policy.py: định nghĩa enum Action (mã ở ROLE_SPEC_3 mục 7) và các hàm require_* dùng chung, ví dụ require_capability(db, user, project_id, action), require_not_requester(user, release, code), require_preparer(user, job). Router KHÔNG tự viết logic quyền; thay mọi require_project_role rải rác bằng policy. Giữ security/permissions.py làm lớp thấp hoặc gộp vào policy, miễn chỉ có một nguồn.
2. Thêm mã lỗi SELF_DEPLOY_FORBIDDEN, PREPARER_MISMATCH vào errors.py (và các mã khác ở mục 5 khi BE3 cần; thêm luôn cho đủ enum).
3. Triển khai đúng mục 3.4 và 3.5: prepare (v1 và v2) cần APPROVER, không phải requester, kiểm lại trong transaction có khóa; commit runner cần đúng preparer còn APPROVER và active. Admin thuần không prepare/run/sign/claim/upload.
4. GET /me: thêm projects[] {project_id, project_name, roles[], capabilities[]} và system_capabilities[] cho Admin, đúng mục 6–7. Giữ field memberships cũ để web hiện tại không vỡ.
5. Test ma trận: tests/test_permission_matrix.py, parametrize (tài khoản seed × endpoint mutation) → mã HTTP mong đợi theo bảng mục 2. Phủ tối thiểu: members, apk-policy, environments, devices, runners, artifacts upload/archive (archive sẽ có ở BE3 — đánh dấu xfail có lý do nếu chưa có), release create/update/submit/withdraw/reject, signing-challenges, prepare v1/v2, runner commit, emergency-revoke, mark-unknown, cards enrollment/revoke, quota-grants create/cancel/claim, audit-events. Thêm test kịch bản 1–5 của mục 10.
6. Chạy lại toàn bộ test cũ (approvals, quorum, freeze, quota...) — phải pass.

Kết thúc: ruff, mypy, pytest, export_openapi; cập nhật PROGRESS.md. Báo kết quả thật.
```

---

## BE3 — API bổ sung: tài khoản, APK, danh sách

```
Đọc docs/ROLE_SPEC_3.md mục 5, 6; backend/AGENTS.md mục 5 (idempotency, revision, audit, thời gian epoch giây, số lớn dạng string).

Chỉ sửa backend/.

Làm các API sau, dùng policy.py cho quyền, mutation có Idempotency-Key và audit:
1. POST /auth/change-password: kiểm mật khẩu hiện tại (sai → 400 PASSWORD_INVALID), tối thiểu 10 ký tự, khác cũ; argon2; thu hồi các phiên khác, giữ phiên hiện tại. Áp rate limit giống login cho lần nhập sai.
2. GET /users/{user_id} (Admin): user + memberships (tên dự án) + has_active_card. GET /users thêm query, active, limit, offset; nếu đổi shape response thì làm ở /v2/users và giữ /users cũ.
3. Artifact: GET /projects/{id}/artifacts?include_archived&limit&offset (thêm route mới nếu route cũ là /artifacts?project_id=, giữ route cũ). Migration thêm archived_at, archived_by, archive_reason. POST /artifacts/{id}/archive và /restore {reason}: Admin hoặc uploader còn DEVELOPER; APK đang gắn yêu cầu chưa kết thúc → 409 ARTIFACT_IN_USE; tạo/sửa yêu cầu với APK đã archive → 409 ARTIFACT_ARCHIVED. Không xóa file.
4. GET /release-requests thêm status (nhiều giá trị), assigned_to_me, mine, q (package/version), limit, offset; trả total. Nếu đổi shape → /v2/release-requests (GET) và giữ route cũ.
5. GET /deployments?project_id&prepared_by_me&status&limit&offset: thành viên/Admin; mỗi dòng có tên thiết bị, artifact label (package, version_name, version_code), prepared_by username, status, thời gian.
6. Test HTTP cho từng API: quyền (403 người ngoài dự án), lọc/phân trang, idempotency replay, audit có ghi, archive/restore và 2 mã lỗi mới.

Kết thúc: ruff, mypy, pytest, export_openapi; cập nhật PROGRESS.md. Báo kết quả thật.
```

---

## BE4 — Thẻ, hồ sơ có đồng ý PIN, hạn mức, work-summary

```
Đọc docs/ROLE_SPEC_3.md mục 3.7, 6, 8; backend/AGENTS.md mục 7 (descriptor, chữ ký thẻ, challenge) và mục 8 (card_sim).

Chỉ sửa backend/ và tools/card_sim.

1. GET /cards thêm owner_query, status; mỗi thẻ trả owner_username, owner_display_name.
2. Phiên sửa hồ sơ (mục 3.7): bảng profile_changes (id, card_id, created_by, fields mới, photo mới tùy chọn, content_hash, nonce, status PENDING|COMPLETED|EXPIRED|CANCELLED, expires_at = +10 phút, completed_at). POST /cards/{card_id}/profile-changes (Admin, K): không cho đổi mã nhân viên; ảnh dùng cùng giới hạn/tối ưu như luồng profile hiện có. GET /profile-changes/{id} (Admin tạo hoặc chủ thẻ). POST /profile-changes/{id}/complete (chủ thẻ đăng nhập, K): nhận chữ ký thẻ trên descriptor domain "releasepass.profile_change.v1" (định dạng chuẩn hóa như descriptor quyết định, gồm card_id, key_version, content_hash, nonce, expires_at, owner_user_id); xác minh bằng public key thẻ + sign_counter tăng; áp dụng thay đổi trong cùng transaction; sai/hết hạn/dùng lại → 409 PROFILE_CHANGE_INVALID. Ghi quyết định định dạng vào CONTRACT_DECISIONS.md.
3. GET /quota-grants?status&card_id&limit&offset (Admin) và GET /me/quota-grants?status (chủ thẻ): grant kèm owner, số lượt, lý do, hạn nhận, trạng thái, người tạo.
4. GET /projects/{id}/work-summary: số liệu đúng phạm vi người gọi theo ROLE_SPEC_3 mục 6; tính bằng truy vấn COUNT ở DB, không đếm từ một trang.
5. tools/card_sim: thêm lệnh confirm-profile-change <id> và cập nhật lệnh cũ nếu API đổi.
6. Test HTTP: quyền từng API, Admin không complete thay chủ thẻ, chủ thẻ sai → 403, replay complete → 409, hết hạn → 409, mã nhân viên không đổi được, work-summary đúng phạm vi (dev1 không thấy số của P2).

Kết thúc: ruff, mypy, pytest, export_openapi; cập nhật PROGRESS.md. Báo kết quả thật.
```

---

## BE5 — Nghiệm thu backend và công cụ giả lập

```
Đọc docs/ROLE_SPEC_3.md mục 10; docs/WEB_ARCHITECTURE_3_ROLES.md mục 6; backend/AGENTS.md mục 8, 9.

Chỉ sửa backend/tests, tools/, docs/.

1. Viết lại tests/test_acceptance.py theo 6 kịch bản backend của WEB_ARCHITECTURE_3_ROLES mục 6 (1–6), chạy end-to-end qua HTTP với card_sim/runner_sim logic ở mức test (không import tools vào app). Gồm: hai dự án hai role, dev bị 403 khi gọi trực tiếp, approver ký rồi prepare/run tới SUCCEEDED, requester kiêm approver bị chặn, admin thuần bị chặn ký/cài, quota nhận riêng + đổi PIN giữ dữ liệu, revoke/freeze/quorum/hết hạn/đổi APK/replay/phiên hết hạn/409 revision/UNKNOWN.
2. Test đồng thời còn pass: commit vs freeze, hai commit cùng approval, hai lần ký cùng counter, hai lần chi hạn mức khi số dư 1.
3. tools/card_sim, tools/runner_sim: chạy được trọn luồng với seed mới (appr1 ký + prepare + run). Đổi cờ `--operator-user` của runner_sim thành `--approver-user` (giữ `--operator-user` làm alias ẩn), đổi tên biến `operator*` trong scripts/e2e_happy_path.py và backend/tests/test_approvals.py thành `approver*`/`deployer*`. Cập nhật README gốc, backend/README.md và README trong tools.
4. Rà soát: grep không còn OPERATOR/AUDITOR trong backend/app, tools/ (trừ migration 0013 và test migration).
5. docs/PROGRESS.md: bảng kịch bản → test tương ứng → kết quả.

Kết thúc: ruff, mypy, pytest, export_openapi. Báo kết quả thật.
```

---

## W1 — Nối hợp đồng mới, quyền 3 role, menu

```
Đọc web/AGENTS.md, docs/ROLE_SPEC_3.md mục 1, 2, 7, 9; docs/WEB_ARCHITECTURE_3_ROLES.md mục 2, 4, 8.2.2.

Chỉ sửa web/. Điều kiện: contracts/backend.openapi.json đã có /me.projects[].capabilities (sau BE2).

1. npm run gen:api. Sửa lỗi typecheck do hợp đồng đổi. Type Role chỉ còn DEVELOPER | APPROVER; bỏ mọi tham chiếu OPERATOR/AUDITOR.
2. src/auth/permissions.ts: dựng quyền từ /me.projects[].capabilities + system_capabilities; giữ các hàm theo đối tượng (chủ yêu cầu, trạng thái, được chỉ định, không phải requester, đúng preparer) vì capability không đủ. canPrepare/canRun dùng deployment.prepare/run_own và luật không-phải-requester.
3. src/navigation/menu.ts: hàm thuần buildMenu(me, currentProjectId) trả nhóm menu đúng bảng 8.2.2: Chung / Quản trị / Phát hành / Thẻ cá nhân / Tra cứu; hợp quyền theo dự án đang chọn; mỗi route chỉ một lần; Admin thuần không có Phát hành/Thẻ cá nhân; Đổi PIN và Biên nhận là mục con trong Thẻ của tôi. WorkspaceLayout dùng buildMenu (chưa đổi giao diện — W2 làm).
4. Project switcher: hiển thị tên dự án + vai trò ở dự án đó; đổi dự án → invalidate query theo projectId và hủy ngữ cảnh ký/chọn APK. Admin thấy nhãn "Toàn hệ thống" ở trang quản trị.
5. Form gán quyền (admin/projects): chỉ 2 lựa chọn Developer/Approver, tiêu đề ghi tên dự án đích.
6. Mock MSW: seed đúng ROLE_SPEC_3 mục 9; /me trả capabilities; handler prepare/run/sign trả đúng 403 SELF_APPROVAL_FORBIDDEN / SELF_DEPLOY_FORBIDDEN / PREPARER_MISMATCH như backend.
7. Test Vitest: buildMenu cho admin, dev1, appr1, dev_appr, multi1 (P1 và P2), admin_appr — snapshot nhóm/route; permissions cho các luật chặn.

Kết thúc: npm run lint, typecheck, test, build. Cập nhật docs/PROGRESS.md mục Web. Báo kết quả thật.
```

---

## W2 — Design system và khung trang

```
Đọc docs/WEB_ARCHITECTURE_3_ROLES.md mục 7 (toàn bộ) và 8.1, 8.2; web/AGENTS.md.

Chỉ sửa web/. Không đổi logic dữ liệu/quyền. Chạy được trên mock (npm run dev:mock).

1. Token: thay theme hiện tại bằng đúng bảng màu 7.3 (CSS variables + Tailwind theme), chữ/khoảng cách/bo góc 7.4, font Be Vietnam Pro. Focus ring 3px offset 2px (#1D4ED8, trên sidebar #5EEAD4). Tôn trọng prefers-reduced-motion.
2. Khung trang 8.2.1–8.2.3: sidebar #0F172A 240px; 768–1199px thu 72px có tooltip/nhãn truy cập hoặc drawer; <768px header gọn + drawer. Header 72px: project switcher, badge vai trò, menu tài khoản (thông tin, đổi mật khẩu, đăng xuất). Nội dung max 1440px, padding 24–32px. Không cuộn ngang toàn trang.
3. Component dùng chung trong src/components/ui/ (mỗi cái có các trạng thái normal/focus/loading/disabled/error/empty/success): Button (primary/secondary/danger/ghost, loading label), PageHeader, StatusBadge (chữ + icon + màu, map trạng thái 7.7), PersonLabel, ArtifactLabel, CardSummary, CopyId (rút gọn + copy + đọc đầy đủ), EvidencePanel, Timeline, EmptyState, InlineFeedback (aria-live), ConfirmDialog (đối tượng + hậu quả + lý do tùy chọn, trả focus), Drawer, Tabs, DataTable (sắp xếp/phân trang, chuyển thành list < 768px), Field (nhãn trên, lỗi dưới, mô tả định dạng), ErrorDetails (mã lỗi + correlation ID copy), Skeleton.
4. Trạng thái toàn màn hình 7.9: PageState cho đang tải/tải lại/trống/mất backend (chỉ xem, khóa mutation)/hết phiên/không quyền/bảo trì; chip "Dịch vụ thẻ" (backend, bridge, đầu đọc tách biệt — tạm lấy từ mock).
5. Trang /dev/ui (chỉ khi import.meta.env.DEV) liệt kê toàn bộ component và trạng thái, dữ liệu gắn nhãn "minh họa".
6. Áp khung mới cho trang hiện có (chưa thiết kế lại nội dung từng trang). Xóa CSS/theme cũ không còn dùng.
7. Test: Vitest cho Button/ConfirmDialog/CopyId/DataTable (bàn phím, aria); Playwright accessibility.spec cập nhật: tương phản, focus, sidebar ở 1440/1280/768/390.

Kết thúc: lint, typecheck, test, build, test:e2e. Báo kết quả thật.
```

---

## W3 — Màn Admin: người dùng, dự án, hạn mức, cấu hình, audit

```
Đọc docs/WEB_ARCHITECTURE_3_ROLES.md mục 8.3 (Admin), 8.4 W-A01, W-A02, W-A04, W-A05; mục 7.6; docs/ROLE_SPEC_3.md mục 6.

Chỉ sửa web/. Dùng component W2. API chỉ lấy từ OpenAPI; API chưa có → hiển thị trạng thái "chưa hỗ trợ", không tạo endpoint giả.

1. W-A01 /admin/users: bảng có tìm/lọc/phân trang; drawer tạo tài khoản (560–640px); sau tạo có CTA "Gán vào dự án"; chi tiết tài khoản (GET /users/{id}) với membership thêm/gỡ có xác nhận đúng dự án; khóa/mở tài khoản, không cho tự khóa (ẩn nút + backend vẫn chặn).
2. W-A02 /admin/projects: bảng dự án; chi tiết với tabs Tổng quan · Thành viên · Chính sách APK · Phát hành · Thiết bị. Thành viên: chọn tài khoản theo tên, chỉ Developer/Approver, kết quả ngay trong hàng. Phát hành: tách Chính sách duyệt và Khóa phát hành (dialog có lý do, không dùng switch). Route con hoặc tab-state theo URL; /admin/projects/:id/release-control redirect về tab Phát hành.
3. W-A04 /admin/quota-grants: chọn chủ thẻ ACTIVE theo tên (Card ID phụ), số lượt, lý do, "Hạn nhận · giờ Việt Nam" (date-time picker, gửi epoch giây); dòng nhắc "Số dư chỉ tăng sau khi chủ thẻ ký nhận"; bảng khoản cấp (GET /quota-grants) với hủy khoản chưa nhận.
4. W-A05 /admin/environments: theo dự án đang chọn; môi trường, thiết bị (tên + serial phụ), runner/binding; token runner chỉ hiện một lần trong dialog có nút copy và cảnh báo. /admin/audit: timeline lọc thời gian/actor/action/dự án, chi tiết chỉ đọc.
5. Dashboard Admin (8.3): việc cần xử lý từ dữ liệu thật (work-summary nếu có, không thì danh sách), tối đa 3–4 chỉ số có link.
6. Mỗi form: pending/lỗi gần nút/thành công trong form/correlation ID; Idempotency-Key giữ nguyên khi retry cùng ý định.
7. Mock + test: Vitest cho form chính; Playwright admin.spec: tạo tài khoản → gán Approver ở P2 → kiểm menu user đó; tạo khoản cấp.

Kết thúc: lint, typecheck, test, build, test:e2e. Báo kết quả thật.
```

---

## W4 — Quản lý thẻ, wizard cấp thẻ, frame bridge

```
Đọc docs/ROLE_SPEC_3.md mục 3.7, 8; docs/WEB_ARCHITECTURE_3_ROLES.md mục 1, 4, 7.7, 7.8, 8.4 W-A03.

Chỉ sửa web/.

1. src/bridge/BridgeFrame.tsx: nhúng iframe theo URL mục 8 (base URL từ env VITE_BRIDGE_ORIGIN, mặc định http://127.0.0.1:8766), sandbox tối thiểu cần thiết, lắng nghe postMessage CHỈ từ đúng origin và type "releasepass.bridge" version 1; trả trạng thái qua callback. Không bao giờ đưa PIN/token/hồ sơ lên URL. Khi completed/unknown → gọi lại API backend để đọc trạng thái thật. Bridge không phản hồi → trạng thái "Dịch vụ thẻ offline", chỉ chặn thao tác cần thẻ.
2. Mock: route /mock-bridge/frame/:flow phục vụ trang HTML giả (cùng origin mock cấu hình qua VITE_BRIDGE_ORIGIN khi dev:mock) phát message đúng giao thức, có nút mô phỏng completed/cancelled/failed/unknown và "sai chủ thẻ". Trang giả ghi rõ "Bridge giả lập — chỉ dùng dev".
3. W-A03 /admin/cards: bảng chủ thẻ/trạng thái/hạn PIN-khóa/tên ảnh Oracle nếu biết, "Xem chi tiết" mở Drawer phải với tabs Thông tin · Hồ sơ & ảnh · Chính sách · Lịch sử; vùng nguy hiểm "Thu hồi thẻ" (ConfirmDialog, tách "Backend đã thu hồi" và "Đã ghi thu hồi xuống thẻ").
4. Wizard /admin/cards/new 5 bước đúng bảng W-A03 (Chủ thẻ → Thẻ giả lập → Hồ sơ → PIN & cấp thẻ → Kết quả). Bước 2 và 4 dùng BridgeFrame (flow connect/enroll). Thẻ đã cấp: khóa cấp đè, chỉ đường tới chi tiết. Kết quả cấp thẻ và ảnh tách riêng ("Đã cấp thẻ; chưa lưu được ảnh" + "Cập nhật ảnh").
5. Sửa hồ sơ/ảnh (tab Hồ sơ & ảnh): form trường cho phép, mã nhân viên read-only, preview khác biệt, tạo profile-change (BE4) rồi hướng dẫn chủ thẻ xác nhận PIN; theo dõi trạng thái bằng GET /profile-changes/{id}.
6. Test: Vitest BridgeFrame bỏ qua message sai origin/sai type, không render input PIN ở React; Playwright: wizard cấp thẻ trên mock tới kết quả; thẻ sai chủ bị khóa.

Kết thúc: lint, typecheck, test, build, test:e2e. Báo kết quả thật.
```

---

## W5 — Developer: kho APK, yêu cầu, chi tiết yêu cầu

```
Đọc docs/WEB_ARCHITECTURE_3_ROLES.md mục 8.3 (Developer), 8.5 W-D01..W-D03; docs/ROLE_SPEC_3.md mục 2 (dòng 5–7).

Chỉ sửa web/.

1. W-D01 /projects/:id/artifacts: bảng tên/version, package, dung lượng, người tải, thời gian, trạng thái; hash/chứng chỉ trong chi tiết (CopyId). Upload trong Drawer: chọn .apk, giới hạn 100 MiB, progress thật (XHR upload progress) hoặc "Đang tải"; lỗi cụ thể theo mã (unsigned/tampered/sai package/sai chứng chỉ/quá lớn/trùng → link artifact cũ); thành công có CTA "Tạo yêu cầu từ APK này". Archive/khôi phục ("Lưu trữ APK", nêu không xóa lịch sử) chỉ hiện cho Admin/uploader; lọc "Hiện bản đã lưu trữ".
2. W-D02 /projects/:id/requests: tabs/lọc trạng thái, tìm phiên bản/package, phân trang (API BE3). Tạo mới 3 bước: Chọn bản phát hành → Nơi triển khai & người duyệt (loại requester khỏi danh sách duyệt, đổi môi trường thì bỏ thiết bị không hợp lệ, không có thiết bị → empty state liên hệ Admin) → Kiểm tra & gửi ("Lưu bản nháp" phụ, "Gửi duyệt" chính). Rollback bắt đầu từ lịch sử thiết bị, prefill, badge "Quay lại phiên bản trước".
3. W-D03 /requests/:id dùng chung: header phiên bản/package, trạng thái, người tạo, thiết bị; tiến trình Tạo → Gửi duyệt → Ký duyệt → Triển khai → Kết quả; tabs Tổng quan · So sánh APK · Bằng chứng · Lịch sử; cột hoạt động mới nhất bên phải ≥1200px. Hành động theo vai trò (Developer sửa/rút/gửi lại; Approver "Xem và ký duyệt"; Admin hành động giám sát). /requests/:id/compare và /verification thành tab (giữ deep link).
4. 409 VERSION_CONFLICT: tải lại, yêu cầu xem lại, không giữ thay đổi cũ âm thầm.
5. Test: Vitest form tạo yêu cầu (loại requester, reset thiết bị); Playwright developer.spec: upload → tạo yêu cầu → gửi duyệt; rollback từ lịch sử; dev1 không thấy nút ký/prepare.

Kết thúc: lint, typecheck, test, build, test:e2e. Báo kết quả thật.
```

---

## W6 — Approver: hàng chờ duyệt và luồng review/ký

```
Đọc docs/WEB_ARCHITECTURE_3_ROLES.md mục 4 (dòng Ký), 7.7, 8.6 W-P01, W-P02; docs/ROLE_SPEC_3.md mục 3, 8.

Chỉ sửa web/.

1. W-P01 /approvals/inbox: GET /v2/release-requests?project_id=<id>&assigned_to_me=true (API bắt buộc project_id — gọi song song cho mỗi dự án user là APPROVER theo /me.projects, gộp và sắp theo thời gian chờ; ghi rõ dự án trên từng hàng); hàng có version, người gửi, thiết bị, thời gian chờ, cảnh báo, "Đã ký 1/2" khi chính sách hai người; CTA "Xem yêu cầu" (không ký từ hàng).
2. W-P02 màn ký (route /requests/:id/sign hoặc panel trong chi tiết): bố cục 8/4 cột desktop, xếp dọc mobile. 4 bước:
   a. Xem và so sánh: bảng so sánh có tô thay đổi (version/package/chứng chỉ/permission thêm-bớt/hash/baseline), checkbox "Tôi đã kiểm tra APK".
   b. Bản cần ký: tạo signing challenge (v1 hoặc v2 theo chính sách), tóm tắt action/version/thiết bị/request/revision/hiệu lực; lỗi nằm tại bước này; nút ký khóa khi chưa có descriptor, có lý do hiển thị.
   c. Thẻ & PIN: BridgeFrame flow "sign" với op=challenge_id; không có ô PIN trong React. Thẻ sai chủ → khóa, nêu tên chủ được phép biết. Thiếu hạn mức → link /my-quota.
   d. Kết quả: chỉ báo "Đã ký" khi backend xác minh (đọc lại approvals/approval-group); hiện vòng duyệt; CTA "Chuẩn bị triển khai" nếu đủ điều kiện.
   Đổi revision/APK/thiết bị/baseline hoặc challenge hết hạn → bỏ mọi xác nhận, quay lại bước a.
3. "Từ chối" là action phụ với dialog lý do; "Hủy lượt duyệt" (ký hủy qua BridgeFrame flow revoke-approval) chỉ hiện đúng chủ/trạng thái, ghi rõ không gỡ APK đã cài.
4. Mock: luồng ký đầy đủ qua bridge giả; mock trả SELF_APPROVAL_FORBIDDEN cho dev_appr.
5. Test: Playwright appr1 ký tới kết quả; challenge hết hạn reset bước; dev_appr không thấy nút ký trên yêu cầu của mình; Vitest checkbox không giữ sau đổi revision.

Kết thúc: lint, typecheck, test, build, test:e2e. Báo kết quả thật.
```

---

## W7 — Approver: Thẻ của tôi, hạn mức, triển khai

```
Đọc docs/WEB_ARCHITECTURE_3_ROLES.md mục 4, 7.7, 7.8, 8.3 (Approver), 8.6 W-P03..W-P05; docs/ROLE_SPEC_3.md mục 3.4–3.6, 8.

Chỉ sửa web/.

1. W-P03 /my-card: header chủ thẻ/ảnh/trạng thái + "Kết nối thẻ" (BridgeFrame connect); tabs Tổng quan · Hồ sơ · PIN & bảo mật · Biên nhận. Tổng quan 3 khối: Kết nối (dịch vụ thẻ, đầu đọc, ảnh đang chọn, chủ thẻ sau đọc), Thông tin cần dùng (trạng thái, lượt PIN còn lại từ API/bridge, cảnh báo hạn; Card ID/key version/fingerprint trong mở rộng "Thông tin kỹ thuật"), Liên kết nghiệp vụ. /my-card/pin = tab PIN (BridgeFrame change-pin; thành công: kết thúc phiên thẻ, "Kết nối lại bằng PIN mới"). /my-receipts = tab Biên nhận (số đang lưu x/32, archive, "Chờ đối soát"). /my-profile redirect tab Hồ sơ (chỉ đọc định danh, "Liên hệ Admin để sửa định danh/ảnh"; xác nhận profile-change chờ của mình qua BridgeFrame profile-consent).
2. W-P04 /my-quota: "Lượt còn lại" + "Đọc lại từ thẻ"; tabs Chờ nhận · Lịch sử (GET /me/quota-grants, quota-transactions). "Nhận N lượt" mở vùng cục bộ với khoản điền sẵn → BridgeFrame claim-quota → đọc lại số dư; không cộng số ở client; khoản hết hạn/đang đối soát không có nút nhận.
3. W-P05 /deployments: danh sách (GET /deployments, lọc "Do tôi chuẩn bị"); chi tiết /deployments/:id 4 vùng: Bản sẽ cài · Kiểm chứng (từng điều kiện từ backend + thời điểm) · Xác nhận (CTA "Triển khai lên <tên thiết bị>", chỉ đúng preparer còn Approver) · Tiến trình (PREPARED/STARTED/SUCCEEDED/FAILED/UNKNOWN thật, poll). Prepare từ yêu cầu đủ duyệt giữ context. UNKNOWN: banner "Chưa xác định kết quả", "Kiểm tra lại trạng thái"; không có nút cài lại/đánh dấu thành công. Admin chỉ thấy "Đánh dấu không rõ kết quả" đúng trạng thái.
4. Dashboard Approver (8.3): hàng chờ được giao, thẻ hiện tại, lượt ký còn lại, lượt đã duyệt chờ triển khai.
5. Test: Playwright approver nhận hạn mức → ký → prepare → run (runner giả trong mock) → SUCCEEDED; UNKNOWN hiển thị đúng; dev_appr không prepare được yêu cầu của mình; admin không thấy Thẻ của tôi.

Kết thúc: lint, typecheck, test, build, test:e2e. Báo kết quả thật.
```

---

## W8 — Dashboard Developer, lịch sử, bằng chứng, đổi mật khẩu

```
Đọc docs/WEB_ARCHITECTURE_3_ROLES.md mục 3 (/change-password), 8.3, 8.7; docs/ROLE_SPEC_3.md mục 6.

Chỉ sửa web/.

1. /change-password (và mục trong menu tài khoản): mật khẩu hiện tại/mới/xác nhận, che mặc định + nút hiện tạm có nhãn, lỗi PASSWORD_INVALID gần ô, thành công thông báo các phiên khác đã bị đăng xuất.
2. Dashboard Developer và hoàn thiện dashboard chung: dùng work-summary; mỗi chỉ số link tới danh sách gốc; không tính tổng từ trang phân trang.
3. /projects/:id/history: lọc thiết bị/action/thời gian; timeline yêu cầu → approval → deployment; CSV đúng phạm vi; nút "Tạo rollback" chỉ Developer.
4. Bằng chứng (tab trong chi tiết yêu cầu + trang verification): tách SHA-256 APK, chứng chỉ Android, public key thẻ, chữ ký phê duyệt; phân biệt "Chữ ký hợp lệ" với "Đủ điều kiện triển khai"; raw JSON trong "Chi tiết kỹ thuật".
5. APDU: không có API backend → mục Chẩn đoán của Admin chỉ hiển thị link tới monitor của bridge (VITE_BRIDGE_ORIGIN) với ghi chú; không dựng monitor giả.
6. Test Vitest/Playwright cho đổi mật khẩu, history filter, CSV link, tách badge chữ ký/đủ điều kiện.

Kết thúc: lint, typecheck, test, build, test:e2e. Báo kết quả thật.
```

---

## W9 — Nghiệm thu web

```
Đọc docs/WEB_ARCHITECTURE_3_ROLES.md mục 6, 7.10, 7.11, 8.9; docs/ROLE_SPEC_3.md mục 10.

Chỉ sửa web/ (test, sửa lỗi nhỏ phát hiện khi nghiệm thu) và docs/PROGRESS.md.

1. Playwright trên mock: một spec cho mỗi mục 1–6 của WEB_ARCHITECTURE_3_ROLES mục 6 và 8.9 mục 4–6 (kịch bản tài khoản → membership → ảnh trống → cấp thẻ → đăng nhập chủ → kết nối → PIN; thẻ đã cấp/sai chủ/khóa PIN; nhận hạn mức; ký; triển khai; rollback; menu đúng từng role, multi-role không lặp).
2. e2e-real (playwright.real.config.ts) chạy với backend thật + card_sim/runner_sim: luồng appr1 ký → prepare → run → SUCCEEDED; dev1 gọi API cấm → 403.
3. Kiểm 1440/1280/768/390px và zoom 200% cho mọi route chính: không tràn ngang, nút không bị che. Kiểm bàn phím, focus trả về đúng chỗ sau dialog/drawer, aria-live cho phản hồi.
4. Rà soát bảo mật: grep bundle production không có PIN input ngoài BridgeFrame, không lưu token ở localStorage/sessionStorage/URL, postMessage kiểm origin.
5. Xóa code/route/mock cũ không còn dùng (features/extended, HandoffPanel, HandoffSimulator...) nếu đã thay thế; không xóa test chặn nghiệp vụ.
6. docs/PROGRESS.md: bảng kịch bản → spec → kết quả; danh sách việc còn mở (E2E Oracle/PCSC thật, runner/ADB thật).

Kết thúc: lint, typecheck, test, build, test:e2e, test:e2e:real (nếu backend chạy được). Báo kết quả thật.
```

---

## Prompt sửa sau review (dùng lại)

```
Sửa các điểm review sau, giữ nguyên phạm vi prompt <TÊN PROMPT>. Không làm thêm tính năng ngoài danh sách. Với mỗi điểm: sửa, thêm/điều chỉnh test chứng minh đã sửa. Kết thúc chạy đủ lint/typecheck/test của thư mục đã sửa và báo kết quả thật từng điểm.

<dán danh sách lỗi Claude trả về>
```
