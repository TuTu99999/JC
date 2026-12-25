import type { DiagnosticCase } from '@/api/endpoints/diagnostics'

export const activeCase = (status: string) => ['QUEUED', 'COLLECTING', 'ANALYZING', 'REVIEWING'].includes(status)
export const statusLabels: Record<DiagnosticCase['status'], string> = {
  QUEUED: 'Đang chờ', COLLECTING: 'Đang thu thập', ANALYZING: 'Đang phân tích', REVIEWING: 'Đang tổng hợp',
  COMPLETED: 'Đã tổng hợp', PARTIAL: 'Thiếu một phần dữ liệu', INSUFFICIENT_EVIDENCE: 'Chưa đủ bằng chứng',
  FAILED: 'Chưa phân tích được', CANCELLED: 'Đã hủy',
}
export const issueLabels: Record<string, string> = {
  AI_NOT_CONFIGURED: 'Chưa cấu hình kết nối AI qua 9Router.', PROVIDER_UNAVAILABLE: 'Chưa kết nối được 9Router.',
  PROVIDER_AUTH_EXPIRED: 'Phiên nhà cung cấp trong 9Router đã hết hạn. Cần đăng nhập lại nhà cung cấp.',
  PROVIDER_ERROR: '9Router chưa xử lý được yêu cầu. Kiểm tra model và kết nối nhà cung cấp.',
  PROVIDER_TIMEOUT: 'AI phản hồi quá lâu. Bạn có thể phân tích lại.',
  PROVIDER_RATE_LIMITED: 'Dịch vụ AI đang giới hạn lượt gọi. Vui lòng thử lại sau.',
  PROVIDER_INCOMPLETE: 'AI chưa trả kết quả đầy đủ.', PROVIDER_BAD_RESPONSE: 'Kết quả AI chưa hợp lệ.',
  EVIDENCE_REFERENCE_INVALID: 'Nhận định chưa có bằng chứng hợp lệ.',
  BUDGET_EXHAUSTED: 'Điều tra đã hết thời gian.', CONTEXT_CHANGED: 'Trạng thái triển khai đã thay đổi.',
  EMULATOR_UNAVAILABLE: 'Chưa đọc được Emulator. Báo cáo chỉ dùng các bằng chứng đã có.',
  LOGS_UNAVAILABLE: 'Chưa thu được log ứng dụng trong khoảng thời gian kiểm tra.',
  RUNTIME_CONTEXT_MISMATCH: 'Ứng dụng đang cài khác bản cần điều tra. Log hiện tại không được gán cho bản cũ.',
  TOKEN_BUDGET_EXHAUSTED: 'Đã đạt giới hạn phân tích cho lần điều tra này.',
  TOOL_BUDGET_EXHAUSTED: 'Đã đạt giới hạn đọc bằng chứng.',
}
export const agentLabels = { APK_ENVIRONMENT: 'APK & môi trường', LOG_HISTORY: 'Log & lịch sử', REVIEWER: 'Tổng hợp' }
