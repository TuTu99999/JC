import type { ApiErrorCode } from '@/types'

const guidance = {
  PIN_ACTIVATION_REQUIRED: ['Bạn cần thiết lập PIN riêng.', 'Đổi PIN ban đầu để tiếp tục.'],
  AUTH_INVALID: ['Phiên đăng nhập không hợp lệ hoặc đã hết hạn.', 'Đăng nhập lại.'],
  FORBIDDEN: ['Bạn không có quyền thực hiện thao tác này.', 'Kiểm tra quyền truy cập.'],
  APPROVER_MISMATCH: ['Bạn không phải người duyệt được chỉ định.', 'Kiểm tra người được giao duyệt.'],
  SELF_APPROVAL_FORBIDDEN: ['Bạn không thể duyệt yêu cầu do mình tạo.', 'Chọn người duyệt khác.'],
  SELF_DEPLOY_FORBIDDEN: ['Bạn không thể triển khai yêu cầu do mình tạo.', 'Nhờ Approver khác triển khai.'],
  PREPARER_MISMATCH: ['Lượt triển khai do người khác chuẩn bị.', 'Dùng tài khoản đã chuẩn bị lượt triển khai.'],
  ARTIFACT_ARCHIVED: ['APK đã được lưu trữ.', 'Chọn APK còn hoạt động.'],
  ARTIFACT_IN_USE: ['APK đang được sử dụng.', 'Kiểm tra các yêu cầu đang dùng APK.'],
  PASSWORD_INVALID: ['Mật khẩu hiện tại không đúng.', 'Kiểm tra lại mật khẩu hiện tại.'],
  PROFILE_CHANGE_INVALID: ['Phiên sửa hồ sơ không còn hợp lệ.', 'Tạo phiên sửa hồ sơ mới.'],
  VERSION_CONFLICT: ['Dữ liệu đã thay đổi.', 'Tải lại dữ liệu trước khi thao tác.'],
  APPROVAL_CONSUMED: ['Lượt duyệt đã được sử dụng.', 'Tải lại trạng thái triển khai.'],
  APPROVAL_REVOKED: ['Lượt duyệt đã bị hủy.', 'Tải lại trạng thái yêu cầu.'],
  DEVICE_BUSY: ['Thiết bị đang có một lượt triển khai.', 'Kiểm tra và đối soát lượt hiện tại.'],
  VALIDATION_ERROR: ['Một số trường chưa hợp lệ.', 'Kiểm tra các trường được đánh dấu.'],
  LOGIN_RATE_LIMITED: ['Bạn đã thử đăng nhập quá nhiều lần.', 'Chờ hết thời gian giới hạn rồi thử lại.'],
  BACKEND_UNAVAILABLE: ['Không thể xác nhận kết quả từ máy chủ.', 'Giữ mã yêu cầu và dùng lại key khi thử cùng thao tác.'],
  BACKUP_IN_PROGRESS: ['Hệ thống đang sao lưu.', 'Chờ hết thời gian bảo trì rồi tải lại.'],
  IDEMPOTENCY_KEY_REQUIRED: ['Yêu cầu thiếu mã chống gửi trùng hợp lệ.', 'Tải lại trang rồi thử lại.'],
  IDEMPOTENCY_KEY_CONFLICT: ['Mã chống gửi trùng đã gắn với dữ liệu khác.', 'Kiểm tra kết quả trước khi tạo thao tác mới.'],
  IDEMPOTENCY_IN_PROGRESS: ['Yêu cầu đang được xử lý.', 'Chờ rồi thử lại với cùng mã và dữ liệu.'],
  CHALLENGE_SESSION_MISMATCH: ['Phiên đăng nhập không khớp với phiên tạo thử thách.', 'Mở yêu cầu trong app bằng phiên của bạn.'],
  QUORUM_NOT_MET: ['Yêu cầu chưa có đủ chữ ký duyệt.', 'Kiểm tra tiến độ duyệt.'],
  APPROVAL_GROUP_INVALID: ['Nhóm duyệt không còn hiệu lực.', 'Tải lại yêu cầu và kiểm tra từng lượt duyệt.'],
  PROJECT_FROZEN: ['Dự án đang khóa phát hành.', 'Tải lại trạng thái khóa dự án.'],
  COMPARISON_STALE: ['Kết quả so sánh APK đã thay đổi.', 'Tải lại và xem bản so sánh mới.'],
  PHOTO_TOO_LARGE: ['Ảnh vượt giới hạn cho phép.', 'Dùng ảnh có dung lượng và kích thước phù hợp.'],
  QUOTA_INSUFFICIENT: ['Thẻ dùng phiên bản cũ.', 'Liên hệ quản trị viên để nâng cấp.'],
  QUOTA_RECONCILIATION_REQUIRED: ['Bằng chứng cũ cần đối chiếu.', 'Liên hệ quản trị viên.'],
  GRANT_EXPIRED: ['Thao tác phiên bản cũ không còn hỗ trợ.', 'Tải lại ứng dụng.'],
  GRANT_CANCELLED: ['Thao tác phiên bản cũ không còn hỗ trợ.', 'Tải lại ứng dụng.'],
  GRANT_ALREADY_ACCEPTED: ['Thao tác phiên bản cũ không còn hỗ trợ.', 'Tải lại ứng dụng.'],
  CARD_UPGRADE_REQUIRED: ['Thẻ cần được nâng cấp.', 'Liên hệ quản trị viên thẻ.'],
  DEVELOPER_CARD_REQUIRED: ['Bạn cần thẻ Developer còn hiệu lực để gửi duyệt.', 'Vào Thẻ của tôi để kiểm tra hoặc liên hệ Admin cấp thẻ.'],
  APK_UNSIGNED: ['APK chưa được ký.', 'Ký APK bằng chứng chỉ của dự án.'],
  APK_TAMPERED: ['Chữ ký APK không khớp với nội dung tệp.', 'Dùng APK nguyên vẹn từ bản build đã ký.'],
  APK_PACKAGE_MISMATCH: ['Package APK không khớp dự án.', 'Kiểm tra application ID của bản build.'],
  APK_CERTIFICATE_MISMATCH: ['Chứng chỉ ký APK không khớp dự án.', 'Ký lại bằng chứng chỉ của dự án.'],
  APK_DUPLICATE: ['APK đã có trong kho.', 'Mở APK hiện có để tiếp tục.'],
  ARTIFACT_DUPLICATE: ['APK đã có trong kho.', 'Mở APK hiện có để tiếp tục.'],
  APK_TOO_LARGE: ['APK vượt giới hạn 100 MiB.', 'Chọn tệp nhỏ hơn.'],
  APK_POLICY_MISMATCH: ['APK không khớp chính sách dự án.', 'Kiểm tra package và chứng chỉ ký.'],
  APK_VERSION_NOT_INCREASED: ['versionCode của APK không cao hơn bản đang chạy trên thiết bị.', 'Tăng versionCode rồi build lại, hoặc tạo yêu cầu Rollback nếu muốn quay về bản cũ.'],
  INVALID_STATE: ['Trạng thái hiện tại không cho phép thao tác.', 'Tải lại dữ liệu.'],
  NOT_FOUND: ['Không tìm thấy dữ liệu yêu cầu.', 'Kiểm tra đường dẫn hoặc tải lại danh sách.'],
  HTTP_ERROR: ['Yêu cầu không thành công.', 'Kiểm tra lại và thử sau.'],
} satisfies Record<ApiErrorCode, [message: string, action: string]> & Record<string, [message: string, action: string]>

export function getErrorGuidance(code: string) {
  const [message, action] = Object.hasOwn(guidance, code)
    ? guidance[code as keyof typeof guidance]
    : guidance.HTTP_ERROR
  return { message, action }
}
