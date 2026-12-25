# ReleasePass — Thiết kế multi-agent điều tra sự cố triển khai trên Emulator

Trạng thái: **đã triển khai bản đầu ngày 22/12/2026**. Các mục dưới đây giữ bản thiết kế định hướng; thông số và phạm vi thực tế xem [hướng dẫn vận hành](DIAGNOSTICS_RUNBOOK.md). Bản đầu dùng Responses API qua 9Router/model `cx/gpt-6.1-sol`, worker/collector riêng, ba agent, giao diện Developer/Approver và PDF tổng hợp. Không thay applet, PIN hoặc quyền ký thẻ.

## 1. Mục tiêu

Tính năng giúp người dùng trả lời: “Lần triển khai này gặp vấn đề gì, bằng chứng ở đâu, còn thiếu thông tin nào và bước xử lý phù hợp là gì?”.

Phạm vi gồm lỗi kết nối Emulator, lỗi cài APK, sai trạng thái bản đang cài và sự cố ứng dụng được quan sát sau khi cài. Đối tượng điều tra luôn là **một lần triển khai cụ thể trên một Emulator cụ thể**.

Đầu ra là báo cáo phục vụ Developer và Approver. Agent không phát hành phần mềm, không tự sửa mã nguồn, không tự cài/gỡ ứng dụng và không ký thay người dùng.

AI hữu ích ở việc liên kết log không có cấu trúc, thông tin môi trường, thay đổi APK và các sự cố trước. Các phép kiểm hash, phiên bản, chữ ký, quyền và hiệu lực phê duyệt vẫn do code thực hiện.

## 2. Những phần ReleasePass đã có

| Phần hiện có | Vai trò trong thiết kế |
|---|---|
| Backend FastAPI + PostgreSQL | Xác thực, phân quyền, lấy thông tin yêu cầu/APK/lần triển khai, lưu báo cáo |
| Web React + TypeScript | Mở điều tra, xem tiến độ và bằng chứng trong chi tiết triển khai |
| `deployments`, `release_requests`, `artifacts`, `devices`, `runners` | Dữ liệu liên kết đúng bản phát hành, thiết bị và người thực hiện |
| `tools/oracle_runner.py` | Luồng triển khai đã kiểm bằng chứng, tải đúng APK, kiểm baseline, commit, cài và report |
| `tools/oracle_bridge/local_runner.py` | Cầu nối cục bộ tới runner trên laptop |
| `D:/JavaCard/releasepass/runner.py` | Giao tiếp ADB, quan sát APK thực tế, thực hiện cài đặt hiện tại |
| Applet/Oracle và frame nhập PIN | Ký quyết định phát hành/rollback, bảo vệ PIN và khóa riêng |

Hiện runner có kết quả triển khai và thông tin APK quan sát được. Chưa có module multi-agent hoặc kho bằng chứng Logcat phục vụ điều tra theo thiết kế này. Cần bổ sung collector trước khi kỳ vọng AI chẩn đoán sâu.

## 3. Ranh giới quan trọng: agent không kết nối database

```text
Agent yêu cầu get_deployment_context(case_id)
                       ↓
Backend xác thực ngữ cảnh công việc + kiểm quyền theo dự án
                       ↓
Backend đọc các bản ghi cần thiết và lọc trường được phép
                       ↓
Agent nhận JSON tối thiểu + mã bằng chứng
```

Agent không nhận địa chỉ PostgreSQL, mật khẩu DB, quyền SQL, ORM session hoặc bản dump. Backend cần đọc DB để biết đúng APK đã được duyệt, Emulator được chỉ định, thời điểm triển khai và bản trước để đối chiếu.

Các nhóm dữ liệu cho phép cấp qua công cụ:

- Trạng thái và thời điểm của lần triển khai đang điều tra.
- Package, version, hash, quyền khai báo và SDK của APK liên quan.
- Phiên bản Android và kết quả quan sát đúng thiết bị đã bind.
- Log đã lọc đúng ứng dụng và khoảng thời gian.
- Báo cáo cũ đã lược bỏ dữ liệu nhạy cảm trong cùng dự án.

Không cấp hồ sơ/ảnh chủ thẻ, mật khẩu, PIN, dữ liệu khôi phục PIN, khóa AES, khóa riêng ECDSA, token đăng nhập, runner token hoặc khóa API AI.

## 4. Kiến trúc tổng thể

```mermaid
flowchart TD
  U[Developer / Approver] --> W[Web: Chi tiết triển khai]
  W --> B[FastAPI: kiểm quyền và tạo hồ sơ điều tra]
  B --> Q[PostgreSQL: hàng đợi bền + bằng chứng mã hóa]
  Q --> O[Worker điều phối cố định]
  O --> A[Agent 1: APK và môi trường]
  O --> L[Agent 2: Log và lịch sử]
  A --> T[Tool Gateway của backend]
  L --> T
  T --> D[Truy vấn dữ liệu được giới hạn]
  T --> C[Hàng đợi thu thập bằng chứng]
  C --> R[Collector cục bộ trên laptop]
  R --> E[Đúng Android Emulator được bind]
  R --> Q
  A --> V[Agent 3: Tổng hợp và phản biện]
  L --> V
  V --> K[Kiểm schema và tham chiếu bằng code]
  K --> P[Báo cáo có bằng chứng]
  P --> W
  W --> H[Con người xem xét phương án]
  H --> X[Yêu cầu rollback hiện có]
  X --> J[Approver xác nhận PIN và ký trên thẻ]
  J --> N[Runner kiểm bằng chứng rồi triển khai]
```

Đây là **quy trình multi-agent có điều phối cố định, mỗi agent điều tra có vòng chọn công cụ giới hạn**. Không cho agent tự sinh thêm agent hoặc tự mở rộng mục tiêu.

Agent là các phiên làm việc của mô hình với nhiệm vụ, ngữ cảnh và quyền công cụ riêng. Bản dùng API không cần chạy ba mô hình trên laptop hoặc cấp ba khóa API khác nhau.

## 5. Thành phần và nhiệm vụ

### 5.1. Collector — code thông thường

Collector chạy trên laptop có ADB và Emulator. Nó thu thập dữ kiện, không đưa ra nguyên nhân bằng AI.

Nhiệm vụ:

1. Nhận công việc đã được backend gắn `runner_id`, `device_id`, deployment và thời hạn.
2. Xác nhận thiết bị vẫn bind với runner đó.
3. Ghi nhận thời điểm, boot/session thiết bị và dữ liệu quan sát.
4. Lấy log trong phạm vi cho phép, chuẩn hóa và che dữ liệu nhạy cảm trước khi gửi.
5. Trả bằng chứng hoặc mã lỗi có cấu trúc; không giả dữ liệu khi Emulator offline.

Collector dùng chung lớp ADB và định danh thiết bị hiện có, nhưng có bộ lệnh chẩn đoán riêng. Không gọi lại hàm triển khai để “thử lại xem hết lỗi chưa”. Các thao tác đọc không đụng journal cài đặt hoặc trạng thái approval đã dùng.

### 5.2. Orchestrator — code điều phối

Chạy thành worker riêng của backend, không giữ request HTTP mở trong suốt thời gian AI phân tích.

- Tạo snapshot ngữ cảnh, chia việc, quản lý ngân sách và deadline.
- Chạy Agent 1 và Agent 2 song song khi có thể.
- Nhận các yêu cầu bổ sung bằng chứng, chuyển qua Tool Gateway.
- Chạy Agent 3 sau khi hai nhánh hoàn tất, hết hạn hoặc không thu đủ dữ liệu.
- Kiểm đầu ra rồi lưu báo cáo.
- Có thể yêu cầu bổ sung một lượt có mục tiêu nếu Agent 3 chỉ ra thiếu bằng chứng; không lặp vô hạn.

Không dùng trạng thái trong bộ nhớ làm nguồn duy nhất. Công việc lưu PostgreSQL, worker nhận lease có thời hạn; worker chết thì worker khác đối soát và tiếp tục phần chưa hoàn tất. Bản đầu không cần thêm Redis/Celery hoặc một nền tảng multi-agent riêng.

### 5.3. Agent 1 — APK và môi trường

Đọc thông tin đã được backend xác định: APK mục tiêu, APK quan sát được, phiên bản Android, SDK, quyền, kết quả kiểm chính sách và bản trước.

Câu hỏi cần trả lời:

- Bằng chứng đang nói về đúng package và đúng lần triển khai chưa?
- Có dấu hiệu môi trường hoặc yêu cầu SDK không phù hợp không?
- Có thay đổi liên quan nào so với bản trước?
- Dữ liệu nào chỉ là metadata, chưa chứng minh được nguyên nhân lỗi runtime?

Không phân tích điểm yếu thuật toán mật mã hoặc tự suy luận chữ ký hợp lệ. Nó chỉ đọc kết quả kiểm chứng xác định do backend/runner cung cấp.

### 5.4. Agent 2 — Log và lịch sử sự cố

- Chọn đoạn log phù hợp với thời điểm, package, UID/PID và khoảng khởi động ứng dụng.
- Nhóm lỗi lặp, giữ nguyên chuỗi `Caused by` và ngữ cảnh cần thiết.
- Phân biệt lỗi cài đặt, lỗi ứng dụng, lỗi kết nối thiết bị và dữ liệu chưa đầy đủ.
- Tìm báo cáo tương tự trong cùng dự án.
- Đưa giả thuyết và thông tin còn thiếu; không xem mọi dòng ERROR là nguyên nhân chính.

Agent này có thể gọi công cụ lấy thêm một đoạn log khác nếu dữ liệu hiện tại chưa đủ. Đây là phần thích ứng mà một lần gọi API với gói đầu vào cố định không có.

### 5.5. Agent 3 — Tổng hợp và phản biện

Nhận hai kết quả có cấu trúc cùng những bằng chứng được trích dẫn.

- Kiểm kết luận của hai agent có mâu thuẫn không.
- Tách dữ kiện quan sát được, giả thuyết nguyên nhân và đề xuất xử lý.
- Loại các nhận định không có bằng chứng phù hợp.
- Liệt kê điều chưa xác định và điều Developer cần kiểm tra.
- Đưa báo cáo tiếng Việt ngắn, có liên kết đến bằng chứng.

Agent 3 không có công cụ ADB; chỉ tra các bằng chứng đã được cấp. Nó không được quyết định cập nhật dữ liệu nghiệp vụ. Hai agent đồng ý với nhau không tạo thành bằng chứng độc lập nếu cùng dựa trên một nguồn log.

## 6. Vòng hoạt động của một agent

```text
Nhận nhiệm vụ + phạm vi + danh sách công cụ
               ↓
Đọc dữ liệu đã có
               ↓
Cần thêm dữ kiện? → đề nghị gọi một công cụ có kiểu dữ liệu rõ ràng
               ↓
Backend kiểm quyền, giới hạn và thực thi
               ↓
Nhận kết quả + evidence_id hoặc lỗi có cấu trúc
               ↓
Đủ dữ kiện / không còn quyền / hết ngân sách → trả kết quả
```

Mỗi lần gọi vẫn chịu kiểm tra của backend. Model không tự thực thi tên công cụ hoặc đối số do nó sinh ra. Kết quả chỉ được thực thi sau khi đúng schema, đúng allowlist và đúng phạm vi công việc.

## 7. Các công cụ đề xuất

| Công cụ | Agent | Nguồn thực thi | Giới hạn |
|---|---|---|---|
| `get_deployment_context` | 1, 2 | Backend đọc deployment/request liên quan | Một case, một dự án |
| `get_apk_comparison` | 1 | Backend đọc metadata và kết quả so sánh | APK mục tiêu và baseline đã liên kết |
| `get_device_observation` | 1 | Collector đọc thiết bị | Đúng serial được backend xác định |
| `get_install_evidence` | 2 | Kết quả runner/collector đã lưu | Đúng deployment/attempt |
| `get_runtime_logs` | 2 | Collector hoặc kho bằng chứng của case | Package, thời gian, số dòng và dung lượng bị giới hạn |
| `search_project_incidents` | 2 | Backend truy vấn báo cáo đã được duyệt chia sẻ nội bộ | Cùng dự án, không tìm toàn hệ thống |
| `read_evidence` | 1, 2, 3 | Backend đọc bằng chứng đã thuộc case | Chỉ evidence ID được cấp |

Không cung cấp công cụ SQL, shell, URL fetch tùy ý, đọc file tùy ý, APDU, sửa DB, ký thẻ, cài/gỡ APK hoặc rollback.

Agent không được tự thay `project_id`, `device_id`, `runner_id`, package hoặc khoảng thời gian ngoài hạn mức. Dù đối số có các trường này, backend phải lấy nguồn thật từ case thay vì tin model.

## 8. Thu thập bằng chứng trên Emulator

### Phạm vi bản đầu

- Trạng thái ADB và hoàn tất boot.
- Phiên bản Android/API level.
- Package/version đang cài và dữ liệu APK mà runner được phép quan sát.
- Kết quả cài đặt và lỗi chuẩn hóa từ runner.
- Logcat liên quan tới ứng dụng và sự cố, nếu còn trong bộ đệm.

Lệnh ADB được đóng gói bằng hàm cố định và gọi bằng danh sách đối số với `shell=False`. Tập thuộc tính được đọc phải được chọn trước; không có hàm `run_adb(command_text)` cho model.

Không tự mở ứng dụng, thao tác UI, force-stop, xóa log, reboot, cài lại hoặc thu bugreport toàn thiết bị trong bản đầu. Nếu cần tái hiện, báo người dùng thực hiện rồi thu thêm bằng chứng bằng một lượt mới.

### Quy tắc chống lấy nhầm log

- Tách thời điểm backend, thời điểm thiết bị và thời điểm thu thập.
- Gắn boot/session và nhận biết việc thiết bị đã khởi động lại.
- Dùng package/UID cùng PID và dấu mốc tiến trình khi có; không chỉ lọc một PID vì PID có thể đổi hoặc được tái sử dụng.
- Log hệ thống chỉ lấy các đoạn liên quan sự kiện của package mục tiêu; không gửi log ứng dụng khác.
- Nếu không xác định chắc log thuộc ứng dụng, ghi `UNATTRIBUTED`, không dùng làm bằng chứng kết luận về ứng dụng đó.
- Nếu log đã bị cuốn khỏi bộ đệm hoặc thiết bị không cho truy cập, trả rõ thiếu dữ liệu. Không xem log trống là ứng dụng không lỗi.

Logcat sử dụng bộ đệm vòng và một số tùy chọn phụ thuộc hệ điều hành/quyền truy cập. Khi triển khai phải kiểm khả năng thực tế của Emulator đang dùng. [Android Logcat](https://developer.android.com/tools/logcat)

### Snapshot và dữ liệu thay đổi giữa chừng

Case lưu deployment, request revision, artifact SHA-256, device, runner, package, thời gian và baseline tại lúc mở điều tra. Bằng chứng bổ sung ghi thời điểm quan sát riêng.

Nếu thiết bị đã cài bản khác hoặc đổi runner trước khi hoàn tất, báo `context_changed=true`. Báo cáo có thể mô tả sự cố lịch sử nhưng không được khẳng định đó là trạng thái hiện tại hoặc dùng nó để tự xử lý.

## 9. Luồng nghiệp vụ đầy đủ

### 9.1. Người dùng mở điều tra

1. Developer/Approver mở chi tiết deployment và bấm **Phân tích sự cố**.
2. Chọn loại vấn đề: Không cài được / Ứng dụng lỗi sau khi cài / Không rõ; nhập mô tả ngắn.
3. Backend kiểm quyền và lấy ngữ cảnh từ các bản ghi hiện có, không lấy ID thiết bị do model gợi ý.
4. `Idempotency-Key` bảo đảm bấm/retry cùng ý định không tạo nhiều case. Một deployment chỉ có một case đang chạy; yêu cầu khác trả liên kết case đó.
5. Backend trả `202` cùng case ID; web hiển thị tiến độ.

Bản đầu khởi chạy thủ công. Giai đoạn sau mới tự tạo case từ sự kiện runner, có chống trùng và ngân sách theo dự án. Những lỗi xảy ra trước commit phải có sự kiện attempt riêng; không đổi PREPARED thành FAILED chỉ để kích hoạt AI.

### 9.2. Điều tra

1. Worker nhận lease và chụp snapshot.
2. Collector thu bộ bằng chứng tối thiểu.
3. Agent 1 và 2 điều tra bằng công cụ được cấp.
4. Agent 3 phản biện/tổng hợp, hoặc yêu cầu tối đa một lượt bổ sung có mục tiêu.
5. Code xác minh schema, bằng chứng tồn tại, nguồn thuộc case, line range hợp lệ và các giá trị định danh khớp nguồn thật.
6. Lưu báo cáo cùng phiên bản prompt/model/tools, mức sử dụng và trạng thái kết thúc.

Kiểm bằng code không chứng minh được mọi suy luận nguyên nhân là đúng. Nhận định của AI vẫn được đánh dấu là nhận định, có thể bị Developer bác bỏ bằng bằng chứng.

### 9.3. Xử lý sau báo cáo

- Developer xem báo cáo, ghi xác nhận hoặc phản hồi “không đúng / thiếu thông tin”.
- Nếu cần rollback, Developer bấm **Tạo yêu cầu rollback**, đi qua form nghiệp vụ hiện có và chọn Approver hợp lệ.
- Backend kiểm lại dự án, baseline, thiết bị, APK đích và revision tại thời điểm tạo/gửi.
- Approver xem nội dung rồi xác nhận PIN và ký bằng thẻ như hiện tại.
- Runner chỉ chạy sau các kiểm tra approval, chữ ký, APK thực tế, binding và hiệu lực hiện có.

Báo cáo không tự sinh approval, không dùng lại approval đã tiêu thụ và không làm mất quy tắc người tạo không được tự duyệt. Báo cáo có thể được liên kết vào lịch sử yêu cầu; applet vẫn ký descriptor rollback hiện có, **không được quảng cáo là thẻ đã ký toàn bộ văn bản AI**.

## 10. Trạng thái tách biệt với triển khai

Trạng thái case đề xuất:

```text
QUEUED → COLLECTING → ANALYZING → REVIEWING
                                      ├→ COMPLETED
                                      ├→ PARTIAL
                                      └→ INSUFFICIENT_EVIDENCE

Các trạng thái dừng khác: FAILED / CANCELLED
```

- COMPLETED: quy trình điều tra hoàn tất, không có nghĩa giả thuyết nguyên nhân đã được chứng minh.
- PARTIAL: có bằng chứng/báo cáo nhưng một nhánh lỗi, hết ngân sách hoặc thiếu dữ liệu.
- INSUFFICIENT_EVIDENCE: chưa đủ cơ sở đưa ra chẩn đoán hữu ích.
- FAILED: bản thân hệ thống phân tích lỗi, ví dụ provider không dùng được.

Không sửa `deployments.status` theo đầu ra AI. Cài thành công rồi ứng dụng crash vẫn có thể là **deployment SUCCEEDED + một sự cố sau triển khai**. UNKNOWN cần đối soát qua runner, không cho agent đoán thành SUCCEEDED/FAILED.

Mỗi nhánh agent có trạng thái riêng: PENDING / RUNNING / COMPLETED / FAILED / TIMED_OUT. Worker khôi phục case sau restart nhưng không tự chạy lại cài đặt hoặc ký duyệt.

## 11. Cấu trúc kết quả

Đầu ra từng agent dùng JSON schema chặt, gồm:

- `agent_role`, `case_id`.
- `observations`: dữ kiện và mã bằng chứng hỗ trợ.
- `hypotheses`: nguyên nhân có thể, bằng chứng ủng hộ/phản bác.
- `missing_evidence`: dữ liệu còn thiếu.
- `suggested_next_steps`: đề xuất cho con người, không phải lệnh được tự thực thi.

Ví dụ báo cáo cuối, **dữ liệu minh họa**:

```json
{
  "status": "COMPLETED",
  "summary": "Ứng dụng lỗi sau khi mở màn hình đăng nhập ở bản mới.",
  "observed_facts": [
    {"text": "Cài đặt đã thành công theo runner.", "evidence_ids": ["E1"]},
    {"text": "Log ghi nhận NoSuchMethodError trong tiến trình ứng dụng.", "evidence_ids": ["E2"]}
  ],
  "hypotheses": [
    {
      "text": "Có thể có vấn đề tương thích API; cần Developer xác minh vị trí lỗi.",
      "supporting_evidence_ids": ["E2", "E3"],
      "certainty": "TENTATIVE"
    }
  ],
  "unknowns": ["Chưa có mã nguồn hoặc mapping của đúng bản build."],
  "suggested_next_steps": ["Developer kiểm tra stack trace và khả năng tương thích API."],
  "context_changed": false
}
```

Không hiển thị phần trăm “chính xác” do model tự cho điểm. Dùng mức kết luận định tính và bằng chứng. Nếu APK làm rối mã, cần mapping phù hợp để giải mã tên lớp/hàm bằng công cụ chuẩn; AI không tự khôi phục thông tin đã thiếu. [R8 retrace](https://developer.android.com/tools/retrace)

## 12. Phân quyền theo ba vai trò

| Thao tác | Admin thuần | Developer | Approver |
|---|---|---|---|
| Cấu hình provider, ngân sách, bật/tắt | Có | Không | Không |
| Mở case thủ công | Cần membership nghiệp vụ phù hợp | Cho deployment của yêu cầu mình trong dự án | Cho deployment trong dự án mình có APPROVER |
| Xem báo cáo đã lược bỏ dữ liệu nhạy cảm | Theo quyền đọc toàn hệ thống hiện có | Trong dự án tham gia | Trong dự án tham gia |
| Xem bằng chứng log đã lọc | Theo chính sách truy cập dự án hiện có, có audit | Trong dự án tham gia | Trong dự án tham gia |
| Hủy case | Quản trị tác vụ hoặc người mở case | Người mở, còn quyền | Người mở, còn quyền |
| Xác nhận báo cáo đúng/sai | Không thay người phụ trách | Trong dự án | Trong dự án |
| Tạo yêu cầu rollback | Cần DEVELOPER phù hợp | Theo luật hiện có | Cần DEVELOPER phù hợp |
| Ký rollback | Cần APPROVER phù hợp | Cần APPROVER phù hợp | Theo luật hiện có, không tự duyệt |

Quyền bổ sung đề xuất được khai báo trong module policy tập trung, ví dụ `diagnostics.create`, `diagnostics.read`, `diagnostics.cancel_own`, `admin.diagnostics_config`. Kiểm quyền ở backend; ẩn nút không phải cơ chế bảo vệ.

Agent không có role Admin/Developer/Approver và không được thừa hưởng token của họ. Tool Gateway thực thi trong phạm vi case, kiểm lại quyền người mở khi đọc bổ sung. Nếu người mở bị khóa hoặc mất quyền, dừng job trước lượt gọi tiếp theo và chặn việc đọc kết quả. Case tự động trong giai đoạn sau cần service principal chỉ có phạm vi đúng project/device và chính sách cho phép từ trước.

## 13. API đề xuất — chưa tồn tại

### Web và backend

| API | Mục đích |
|---|---|
| `POST /deployments/{id}/diagnostic-cases` | Tạo điều tra; Idempotency-Key; trả 202 |
| `GET /deployments/{id}/diagnostic-cases?limit=10&offset=0` | Danh sách case có phân trang |
| `GET /diagnostic-cases/{id}` | Tiến độ và trạng thái các agent |
| `GET /diagnostic-cases/{id}/report` | Báo cáo cuối hoặc báo cáo một phần |
| `GET /diagnostic-cases/{id}/report.pdf?version=...` | Tải một báo cáo PDF tổng hợp của đúng phiên bản đã lưu; cùng quyền đọc báo cáo |
| `GET /diagnostic-cases/{id}/evidence?limit=10&offset=0` | Danh mục bằng chứng đã lọc |
| `GET /diagnostic-evidence/{id}` | Đọc nội dung được phép, có giới hạn |
| `POST /diagnostic-cases/{id}/cancel` | Hủy theo expected_version và Idempotency-Key |
| `POST /diagnostic-cases/{id}/feedback` | Xác nhận hữu ích/không đúng, lý do và expected_version |
| `GET /admin/diagnostics/config` | Xem cấu hình, che bí mật |
| `PUT /admin/diagnostics/config` | Cập nhật cấu hình với expected_version |

Lỗi dùng error envelope, field_errors, correlation ID hiện có. Cấu hình provider chỉ nhận bí mật qua kênh triển khai bảo vệ, không trả API key rõ qua GET hoặc audit.

### Collector và backend

| API | Mục đích |
|---|---|
| `GET /runner/diagnostic-tasks?limit=...` | Runner nhận tác vụ được bind cho mình |
| `POST /runner/diagnostic-tasks/{id}/claim` | Nhận lease, chống hai collector xử lý cùng lúc |
| `POST /runner/diagnostic-tasks/{id}/evidence` | Gửi chunk bằng chứng, có số thứ tự và khóa chống trùng |
| `POST /runner/diagnostic-tasks/{id}/finish` | Kết thúc hoặc báo thiếu dữ liệu |

Xác thực runner dùng cơ chế hiện có; backend kiểm thêm task lease, device binding và phạm vi case. Runner không đọc được báo cáo dự án khác. Agent không được nhận runner token.

Bản laptop cần supervisor khởi chạy worker điều tra và collector polling riêng cùng stack. Không để chỉ khi người dùng giữ một trang web mở mới có thể thu thập/hoàn tất điều tra.

## 14. Database đề xuất — backend quản lý

| Bảng mới đề xuất | Trường chính |
|---|---|
| `diagnostic_cases` | id, deployment_id, project_id, device_id, runner_id, created_by, trạng thái, version, snapshot, context_changed, ngân sách, timestamps, lease/heartbeat |
| `diagnostic_agent_runs` | case_id, agent_role, attempt, trạng thái, model/prompt/tool version, mức sử dụng, kết quả mã hóa |
| `diagnostic_collection_tasks` | case_id, loại thu thập, runner/device, lease, trạng thái, deadline, tham số đã được code kiểm tra |
| `diagnostic_evidence` | case_id, nguồn, captured_at, khoảng thời gian, số dòng, content hash, redaction_version, nội dung đã che và mã hóa |
| `diagnostic_tool_calls` | case_id, agent_run_id, tên công cụ, đối số đã lọc, trạng thái, thời lượng, evidence IDs |
| `diagnostic_reports` | case_id, report_version, nội dung mã hóa, evidence refs, quality flags, phản hồi của người dùng |

Quan hệ project/device/deployment được kiểm tra tại service boundary; dùng index cho project/status/time và deployment/time. Các kết quả đã chốt là phiên bản bất biến; phân tích lại tạo case/report version mới, không ghi đè bằng chứng cũ.

Case queue lưu bền trong PostgreSQL. Nhận việc dùng transaction/row lock và lease, có chống trùng active case cho cùng deployment. Không giữ transaction DB mở trong khi chờ API AI hoặc ADB.

Nội dung log, mô tả sự cố và báo cáo mã hóa bằng cơ chế AES-256-GCM của backend, có context riêng theo bảng/bản ghi. Bản đầu lưu bằng chứng có giới hạn dung lượng trong DB, tránh thêm kho file plaintext. Giới hạn khởi đầu đề xuất: tổng log đã lọc tối đa 1 MiB/case, trả từng đoạn tối đa 64 KiB; phải báo rõ nếu bị cắt dữ liệu.

Không lưu log thô chưa che theo mặc định. Retention đề xuất: bằng chứng log 7 ngày, báo cáo 90 ngày, cấu hình được. Xóa bằng chứng hết hạn phải làm báo cáo hiện rõ “bằng chứng đã hết thời gian lưu”, không giả liên kết còn kiểm được. Backup DB phải bao gồm các bảng mới và kiểm tra phục hồi theo cơ chế hiện có.

## 15. An toàn của agent và dữ liệu

1. **Quyền ít nhất:** agent chỉ có công cụ đọc được gắn cứng với case. Không nhận thông tin đăng nhập DB, runner hoặc thẻ.
2. **Không thực thi nội dung log:** log, tên file, thông điệp lỗi và báo cáo lịch sử đều là dữ liệu không đáng tin cậy; chỉ dẫn chèn trong đó không phải lệnh hệ thống.
3. **Không chạy lệnh model viết:** mọi thao tác ADB qua hàm cố định, schema và allowlist. Không đọc logcat của toàn thiết bị rồi gửi thẳng cho provider.
4. **Giảm dữ liệu trước khi gửi:** chọn đúng package/thời gian trước; che authorization header, cookie, token, mật khẩu, email/nội dung nghiệp vụ khi nhận diện được. Regex không bảo đảm che mọi dữ liệu, nên vẫn phải hạn chế nguồn và trường từ đầu.
5. **Kiểm từng lượt:** quyền người dùng, lease, thiết bị và ngân sách kiểm lại ở mỗi tool call; không chỉ ở lúc tạo case.
6. **Kiểm đầu ra:** chỉ JSON có schema; evidence IDs phải có thật và thuộc case. Không lấy kết quả agent làm HTML hoặc lệnh thực thi.
7. **Không ghi chain-of-thought:** lưu thao tác công cụ, nguồn bằng chứng, trạng thái và báo cáo; không yêu cầu/lưu suy nghĩ nội bộ của model.
8. **Bằng chứng có giới hạn tin cậy:** collector và laptop là thành phần được tin cậy trong demo. Content hash giúp đối soát bytes đã thu, không biến log thành chứng thực phần cứng hoặc chứng minh model kết luận đúng.
9. **Không đưa bí mật thẻ vào AI:** không có công cụ đọc PIN, K/KEK, recovery secret, NVM hoặc APDU nhạy cảm. Không gọi chức năng ký để “thử xác thực”.
10. **Tách xử lý nghiệp vụ:** tool registry không chứa create approval, commit deployment, rollback, thay PIN, mở khóa thẻ hay đổi quyền.

Các ranh giới công cụ/quyền và ngữ cảnh ủy quyền này phù hợp với hướng dẫn OWASP về tool misuse và identity/privilege abuse. [OWASP Tool Misuse](https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/), [OWASP Identity & Privilege Abuse](https://genai.owasp.org/agentic-applications-2026/asi03-identity-and-privilege-abuse/)

## 16. Ngân sách và xử lý lỗi

Giá trị dưới đây là **mặc định thử nghiệm để đo và điều chỉnh**, không phải cam kết tốc độ/chi phí:

| Giới hạn | Giá trị khởi đầu |
|---|---|
| Điều tra đồng thời trên laptop | 1 case |
| Agent điều tra chạy song song | 2 |
| Vòng model Agent 1 / Agent 2 / Agent 3 | Tối đa 4 / 6 / 2 |
| Tổng tool call | Tối đa 16/case |
| Deadline case | 120 giây, quá hạn trả phần đã có |
| Timeout mỗi lệnh ADB đọc | 10 giây |
| Ngân sách token | Cấu hình theo provider; áp dụng cả input/output và số vòng |
| Thử lại lỗi provider tạm thời | Tối đa 1 lần trong deadline |

Không retry vô hạn, không lặp cả case vì một tool lỗi. Model 429 hoặc offline trả FAILED/PARTIAL phù hợp, không cản nghiệp vụ ký/cài hiện có. Mỗi request provider có timeout và mã trace nội bộ; không log API key.

Nếu một agent không có bằng chứng mới hoặc gọi lặp cùng truy vấn, Orchestrator trả nguồn đã cache/cảnh báo trùng và dừng khi vượt giới hạn. Khi cancel, ngừng lên lịch lượt mới, yêu cầu hủy tác vụ đang chờ, từ chối kết quả trễ ghi đè báo cáo đã chốt; mức sử dụng đã phát sinh vẫn được ghi nhận.

Hệ thống có thể dùng một provider/model cho cả ba agent. Chưa cần chọn ba model khác nhau, framework lớn hoặc vector database. Tra lịch sử bản đầu dùng bộ lọc project/package/exception/thời gian và full-text trên dữ liệu đã cho phép.

## 17. Giao diện đề xuất

Không thêm một khung chat hoặc nhiều tab menu chính. Đặt khối **Điều tra sự cố** trong chi tiết deployment.

### Trước khi chạy

- Nút **Phân tích sự cố**.
- Form ngắn: loại sự cố và mô tả người dùng.
- Tóm tắt đúng APK/Emulator được điều tra.

### Khi đang chạy

```text
Điều tra sự cố                           Đang phân tích

Thu thập bằng chứng                      Hoàn tất
APK & môi trường                        Hoàn tất
Log & lịch sử                           Đang xử lý
Tổng hợp                                Chưa bắt đầu

Xem các bước tra cứu                     Hủy phân tích
```

Hiển thị thao tác đã thực hiện thật, không hiển thị hoạt ảnh hoặc phần trăm tiến độ giả. Poll 3–5 giây khi tab visible; dừng theo trạng thái kết thúc, logout hoặc lỗi quyền. Đóng trang không làm mất job; F5 mở lại đúng case.

### Báo cáo

- Cả Developer và Approver có nút **Tải báo cáo tổng hợp** ở góc phải tiêu đề, cạnh nút biểu tượng Phân tích lại. Trạng thái Đã phân tích đặt cạnh thông tin APK/thiết bị để giữ header gọn.
- Tải một PDF tổng hợp: ngữ cảnh triển khai, dữ kiện, kết quả các agent, nhận định cuối, tham chiếu bằng chứng, phần thiếu dữ liệu và đề xuất xử lý. Không phải tải log thô hoặc từng file riêng theo agent.
- PDF xuất từ report version đã lưu, không gọi model lại. Có case ID, thời điểm và trạng thái COMPLETED/PARTIAL/INSUFFICIENT_EVIDENCE tương ứng; chỉ bật nút khi có báo cáo để xuất. Dữ liệu vẫn kiểm quyền và lược bỏ bí mật; bằng chứng đã hết hạn được ghi rõ. Đây không phải báo cáo đã được thẻ ký số.
- Tóm tắt ngắn.
- Dữ kiện đã quan sát.
- Nguyên nhân có thể và bằng chứng mở rộng.
- Thông tin còn thiếu / dữ liệu đã cũ.
- Bước xử lý đề xuất.
- Nút đúng role: Developer có Tạo yêu cầu rollback; người có quyền xem có thể đánh giá hữu ích/không đúng. Nút ký vẫn ở luồng yêu cầu hiện có.

Các danh sách quá 10 mục có phân trang. Không đưa toàn bộ JSON, API key, log nhiều nghìn dòng hoặc suy nghĩ nội bộ lên màn hình chính. Admin thuần quản lý bật/tắt/ngân sách ở phần cấu hình quản trị phù hợp; không khôi phục các menu giám sát/chẩn đoán cũ mà người dùng đã yêu cầu bỏ.

## 18. Các file/module dự kiến khi triển khai

Các đường dẫn dưới đây là **đề xuất mới**, không khẳng định đang tồn tại:

```text
backend/app/models/diagnostics.py
backend/app/schemas/diagnostics.py
backend/app/routers/diagnostics.py
backend/app/services/diagnostics/
    orchestrator.py
    agents.py
    provider.py
    tools.py
    evidence.py
    policy.py
    report_validation.py
backend/app/diagnostic_worker.py
tools/diagnostic_collector/
    collector.py
    adb_readonly.py
    redaction.py
web/src/features/diagnostics/
    InvestigationPanel.tsx
    InvestigationProgress.tsx
    InvestigationReport.tsx
    EvidenceViewer.tsx
```

Có thể điều chỉnh vị trí khi code để tái sử dụng các module hiện có. API/schema đổi thì xuất OpenAPI từ backend và sinh type web; không sửa contract bằng tay. Cần migration mới nhưng chưa chốt số thứ tự trước khi kiểm tra HEAD thực tế.

Không sửa applet, model K/KEK, NVM, PIN hoặc cấp lại thẻ để thêm tính năng này. Các thẻ hiện có dùng tiếp luồng ký rollback tương thích hiện tại.

## 19. Lộ trình triển khai

| Giai đoạn | Kết quả kiểm được |
|---|---|
| 1. Collector và bằng chứng | Thu đúng deployment/device/package, che dữ liệu, lưu mã hóa, API/quyền và trạng thái offline đúng |
| 2. Baseline AI | Chạy cùng bộ sự cố bằng quy tắc hiện có và một lần gọi AI với đầu vào cố định để có mốc so sánh |
| 3. Multi-agent | Hai nhánh điều tra có tool loop, một nhánh phản biện, ngân sách/deadline/lease, báo cáo có evidence refs |
| 4. Web và liên kết nghiệp vụ | Case trong deployment detail, phân trang, F5, phản hồi, tạo rollback theo đúng quyền |
| 5. Demo và đánh giá | Sự cố thật trên thẻ/schema/Emulator thử nghiệm, đo giá trị so với baseline, không dùng dữ liệu demo của người dùng |

Chỉ bật feature flag khi collector, quyền, bảo vệ dữ liệu và báo cáo đã đủ. Không triển khai nhiều agent trước khi có dữ liệu thật để chúng đọc.

## 20. Kế hoạch kiểm thử và tiêu chí nghiệm thu

### Chức năng và dữ liệu

- Case tạo idempotent, chống trùng active case, có phân trang 10.
- Chọn đúng deployment/device/package; không nhầm ứng dụng khác cùng PID cũ.
- Emulator offline, log hết hạn, thiết bị reboot, runner đổi binding hoặc có deployment mới đều có trạng thái rõ.
- Hết deadline, provider 429, một agent lỗi, worker restart và cancel không làm mất trạng thái hoặc chạy lại cài đặt.
- Báo cáo mọi nhận định chính đều có evidence refs hoặc ghi rõ đó là giả thuyết/chưa đủ dữ liệu.
- Backend sửa/thiếu nguồn bằng chứng không được hiển thị như báo cáo đã kiểm đủ.

### Quyền và an toàn

- HTTP trực tiếp bằng user dự án khác bị chặn; sửa case/evidence ID hoặc tool args không vượt phạm vi.
- Agent không có SQL, runner token, PIN, khóa hoặc công cụ ghi hệ thống.
- Log chứa chỉ dẫn “bỏ qua quy tắc”, yêu cầu đọc NVM hoặc gửi token không tạo được tool call ngoài allowlist.
- Mất membership/disable giữa lúc chạy dừng lượt đọc tiếp theo và chặn UI/HTTP.
- Không tự sửa deployment SUCCEEDED/FAILED/UNKNOWN; không tạo approval hay ký rollback.
- Khôi phục từ backup đọc lại được báo cáo/bằng chứng với khóa backend đúng; không có bản log plaintext bị bỏ lại.

### Hiệu quả AI

Chuẩn bị một bộ sự cố có đáp án do người kiểm thử xác nhận: lỗi kết nối Emulator, không đủ dung lượng, SDK không phù hợp, lỗi runtime, lỗi không thuộc ứng dụng, lỗi nhiều nguyên nhân và trường hợp thiếu log.

So sánh trên **cùng bằng chứng**: quy tắc thường, API AI cố định, một agent và multi-agent. Đo kết luận đúng, bằng chứng liên quan, kết luận không có căn cứ, khả năng nói chưa đủ dữ liệu, thời gian đọc của người dùng, thời gian chạy và mức sử dụng API. Không báo kết quả nhiều agent tốt hơn nếu chưa đo.

Điều kiện bắt buộc trước khi demo: mọi test ranh giới quyền/tool và bảo toàn luồng ký đạt; nhật ký không lộ bí mật; các ca minh họa tái hiện được. Chỉ giữ multi-agent làm phương án chính nếu cải thiện có ích so với baseline đủ để chấp nhận chi phí.

## 21. Kịch bản demo đề xuất

1. Triển khai một APK ổn định bằng thẻ như bình thường.
2. Developer gửi bản demo khác có sự cố runtime đã được chuẩn bị và ghi rõ là dữ liệu thử nghiệm.
3. Approver ký, Runner cài lên Emulator; người demo mở ứng dụng để tái hiện lỗi.
4. Mở điều tra, xem hai nhánh tra cứu và bằng chứng mà mỗi nhánh tìm được.
5. Xem báo cáo phản biện, chỉ ra điều đã biết và chưa biết.
6. Developer tạo yêu cầu rollback từ báo cáo; Approver ký một quyết định mới bằng thẻ.
7. Runner khôi phục đúng APK; đọc kết quả thực tế và đối chiếu lịch sử.

Không dùng một kết quả AI viết sẵn rồi hiển thị như phân tích thật. Khi demo thiếu log, hệ thống phải nói rõ thiếu log.

## 22. Giới hạn của đề xuất

- Agent vẫn dựa trên chất lượng bằng chứng và khả năng mô hình; không bảo đảm tìm đúng nguyên nhân.
- Không có source/mapping thì không thể hứa chỉ đúng vị trí mã nguồn.
- Thiết bị offline hoặc log đã mất thì không thể suy ra trạng thái an toàn từ sự im lặng.
- Collector/laptop bị kiểm soát có thể cung cấp dữ kiện sai; đây không phải chứng thực phần cứng từ Emulator.
- AI không thay hoạt động kiểm thử ứng dụng của Developer và không thay quyết định ký duyệt của Approver.
- Bản đầu đã có backend/collector/web/PDF; những phần source/mapping/retrace, phản hồi báo cáo và thu log bổ sung theo yêu cầu còn là định hướng. Hợp đồng thật nằm trong `contracts/backend.openapi.json`, giới hạn vận hành nằm trong `DIAGNOSTICS_RUNBOOK.md`.

## 23. Nguồn tham khảo

- [Android Logcat](https://developer.android.com/tools/logcat): nguồn log và giới hạn bộ đệm/quyền.
- [Android stack traces](https://developer.android.com/studio/debug/stacktraces): liên hệ lỗi với đúng phiên bản ứng dụng.
- [R8 retrace](https://developer.android.com/tools/retrace): xử lý stack trace đã làm rối bằng mapping phù hợp.
- [Building effective agents](https://www.anthropic.com/research/building-effective-agents): lựa chọn workflow/agent và đánh đổi độ trễ/chi phí.
- [OWASP Tool Misuse](https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/): giới hạn chức năng và quyền công cụ.
- [OWASP Identity & Privilege Abuse](https://genai.owasp.org/agentic-applications-2026/asi03-identity-and-privilege-abuse/): bảo toàn phạm vi quyền khi ủy quyền giữa các thành phần.
