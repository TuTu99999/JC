// Android "dangerous" (runtime) permissions plus special access that a reviewer should notice.
const sensitive: Record<string, string> = {
  CAMERA: 'Máy ảnh', RECORD_AUDIO: 'Ghi âm',
  READ_CONTACTS: 'Đọc danh bạ', WRITE_CONTACTS: 'Sửa danh bạ', GET_ACCOUNTS: 'Xem tài khoản trên máy',
  ACCESS_FINE_LOCATION: 'Vị trí chính xác', ACCESS_COARSE_LOCATION: 'Vị trí gần đúng', ACCESS_BACKGROUND_LOCATION: 'Vị trí khi chạy nền',
  READ_PHONE_STATE: 'Trạng thái điện thoại', READ_PHONE_NUMBERS: 'Đọc số điện thoại', CALL_PHONE: 'Gọi điện',
  ANSWER_PHONE_CALLS: 'Trả lời cuộc gọi', READ_CALL_LOG: 'Đọc nhật ký cuộc gọi', WRITE_CALL_LOG: 'Sửa nhật ký cuộc gọi',
  PROCESS_OUTGOING_CALLS: 'Xử lý cuộc gọi đi', ADD_VOICEMAIL: 'Thêm thư thoại', USE_SIP: 'Gọi qua SIP',
  SEND_SMS: 'Gửi SMS', RECEIVE_SMS: 'Nhận SMS', READ_SMS: 'Đọc SMS', RECEIVE_MMS: 'Nhận MMS', RECEIVE_WAP_PUSH: 'Nhận WAP push',
  READ_CALENDAR: 'Đọc lịch', WRITE_CALENDAR: 'Sửa lịch',
  READ_EXTERNAL_STORAGE: 'Đọc bộ nhớ', WRITE_EXTERNAL_STORAGE: 'Ghi bộ nhớ', MANAGE_EXTERNAL_STORAGE: 'Toàn quyền bộ nhớ',
  READ_MEDIA_IMAGES: 'Đọc ảnh', READ_MEDIA_VIDEO: 'Đọc video', READ_MEDIA_AUDIO: 'Đọc âm thanh',
  BODY_SENSORS: 'Cảm biến cơ thể', ACTIVITY_RECOGNITION: 'Nhận biết hoạt động',
  BLUETOOTH_CONNECT: 'Kết nối Bluetooth', BLUETOOTH_SCAN: 'Quét Bluetooth', BLUETOOTH_ADVERTISE: 'Phát Bluetooth',
  NEARBY_WIFI_DEVICES: 'Thiết bị Wi-Fi lân cận', UWB_RANGING: 'Đo khoảng cách UWB', POST_NOTIFICATIONS: 'Gửi thông báo',
  SYSTEM_ALERT_WINDOW: 'Vẽ đè lên ứng dụng khác', REQUEST_INSTALL_PACKAGES: 'Cài ứng dụng khác',
  QUERY_ALL_PACKAGES: 'Xem mọi ứng dụng đã cài', BIND_ACCESSIBILITY_SERVICE: 'Dịch vụ trợ năng',
  BIND_DEVICE_ADMIN: 'Quản trị thiết bị', WRITE_SETTINGS: 'Sửa cài đặt hệ thống', PACKAGE_USAGE_STATS: 'Thống kê sử dụng ứng dụng',
}
const ordinary: Record<string, string> = {
  INTERNET: 'Truy cập mạng', ACCESS_NETWORK_STATE: 'Xem trạng thái mạng', ACCESS_WIFI_STATE: 'Xem trạng thái Wi-Fi',
  CHANGE_WIFI_STATE: 'Đổi trạng thái Wi-Fi', VIBRATE: 'Rung', WAKE_LOCK: 'Giữ máy thức',
  RECEIVE_BOOT_COMPLETED: 'Chạy khi khởi động máy', FOREGROUND_SERVICE: 'Dịch vụ chạy nền', BLUETOOTH: 'Bluetooth',
  NFC: 'NFC', USE_BIOMETRIC: 'Sinh trắc học', USE_FINGERPRINT: 'Vân tay', SCHEDULE_EXACT_ALARM: 'Hẹn giờ chính xác',
}

export type PermissionInfo = { name: string; short: string; label?: string; sensitive: boolean }

export function permissionInfo(name: string): PermissionInfo {
  const prefixed = /^android\.permission\./.test(name)
  const short = prefixed ? name.replace(/^android\.permission\./, '') : name
  // Only the platform namespace is known; an app's own permission with the same suffix is not.
  const label = prefixed ? sensitive[short] ?? ordinary[short] : undefined
  return { name, short, label, sensitive: prefixed && short in sensitive }
}

/** Sensitive first, then alphabetical, so the risky ones are seen without scrolling. */
export function sortPermissions(names: string[]): PermissionInfo[] {
  return names.map(permissionInfo).sort((a, b) => Number(b.sensitive) - Number(a.sensitive) || a.short.localeCompare(b.short))
}
