import { useSession } from '@/auth/session-context'
import { ErrorDetails } from './ui/ErrorDetails'
import { PageState } from './ui/PageState'

export function MaintenanceBanner() {
  const { maintenance } = useSession()
  return maintenance ? <>
    <PageState state="maintenance" message="Hệ thống đang sao lưu. Tạm thời chỉ xem." />
    <ErrorDetails code={maintenance.code} correlationId={maintenance.correlationId} />
  </> : null
}
