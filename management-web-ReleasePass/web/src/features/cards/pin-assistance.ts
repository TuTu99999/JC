export type PinPurpose = 'PIN_RESET' | 'PIN_UNLOCK'
export const pinAssistance = {
  PIN_RESET: {
    title: 'Quên PIN', adminTitle: 'Yêu cầu đặt lại PIN', path: '/my-card/forgot-pin',
    description: 'Tự đặt PIN mới sau khi Admin xác minh và duyệt.',
    request: 'Gửi yêu cầu đặt lại PIN', approve: 'Duyệt đặt lại PIN',
    execute: 'Tự đặt PIN mới', resume: 'Tiếp tục đặt PIN mới',
    success: 'Đã đặt PIN mới. Hồ sơ và ảnh được giữ nguyên.', flow: 'reset-pin',
  },
  PIN_UNLOCK: {
    title: 'Mở khóa thẻ', adminTitle: 'Yêu cầu mở khóa thẻ', path: '/my-card/unlock',
    description: 'Khôi phục lượt thử khi nhập sai 3 lần. Tiếp tục dùng PIN cũ.',
    request: 'Gửi yêu cầu mở khóa', approve: 'Duyệt mở khóa thẻ',
    execute: 'Tiếp tục mở khóa thẻ', resume: 'Tiếp tục mở khóa thẻ',
    success: 'Đã mở khóa thẻ. Tiếp tục dùng PIN cũ; dữ liệu được giữ nguyên.', flow: 'unlock-pin',
  },
} as const
