import type { ReactNode } from 'react'
import { EmptyState } from './EmptyState'
import { InlineFeedback } from './InlineFeedback'
import { PageHeader } from './PageHeader'
import { Skeleton } from './Skeleton'

type State = 'loading' | 'refreshing' | 'empty' | 'offline' | 'expired' | 'forbidden' | 'maintenance'

export function PageState({ state, children, action, message }: {
  state: State; children?: ReactNode; action?: ReactNode; message?: string
}) {
  switch (state) {
    case 'loading': return <Skeleton label={message} />
    case 'empty': return <EmptyState action={action}>{message ?? 'Chưa có dữ liệu.'}</EmptyState>
    case 'refreshing':
      return <><InlineFeedback state="loading">Đang cập nhật…</InlineFeedback>{children}</>
    case 'offline':
      return <><InlineFeedback state="warning">{message ?? 'Mất kết nối máy chủ. Dữ liệu đã tải có thể đã cũ. Chỉ xem.'}{action}</InlineFeedback>{children}</>
    case 'maintenance':
      return <><InlineFeedback state="warning">{message ?? 'Hệ thống đang sao lưu. Tạm thời chỉ xem.'}</InlineFeedback>{children}</>
    case 'expired':
      return <InlineFeedback state="warning">{message ?? 'Phiên đã hết hạn. Đăng nhập lại để tiếp tục.'}{action}</InlineFeedback>
    case 'forbidden':
      return <section className="panel space-y-3">
        <PageHeader title="403 — Không có quyền truy cập" description={message ?? 'Tài khoản của bạn không có quyền xem trang này.'} />
        {children}{action}
      </section>
  }
}
