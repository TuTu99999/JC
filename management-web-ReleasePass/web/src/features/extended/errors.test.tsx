import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { ApiError } from '@/api/client'
import { ErrorBanner } from '@/components/ErrorBanner'
import { extendedErrorCodes } from '@/mocks/error-fixtures'

const expected = [
  'Thẻ dùng phiên bản cũ.', 'Bằng chứng cũ cần đối chiếu.', 'Thao tác phiên bản cũ không còn hỗ trợ.',
  'Thao tác phiên bản cũ không còn hỗ trợ.', 'Thao tác phiên bản cũ không còn hỗ trợ.',
  'Yêu cầu chưa có đủ chữ ký duyệt.', 'Nhóm duyệt không còn hiệu lực.', 'Dự án đang khóa phát hành.',
  'Kết quả so sánh APK đã thay đổi.', 'Ảnh vượt giới hạn cho phép.', 'Thẻ cần được nâng cấp.',

]

afterEach(cleanup)
it.each(extendedErrorCodes.map((code, index) => [code, expected[index]] as const))(
  'shows the Vietnamese error for %s', (code, message) => {
    render(<ErrorBanner error={new ApiError(code === 'PHOTO_TOO_LARGE' ? 413 : 409, code, 'Mock')} />)
    expect(screen.getByRole('alert')).toHaveTextContent(message)
  },
)
