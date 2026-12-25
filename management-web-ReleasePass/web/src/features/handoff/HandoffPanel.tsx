import { lazy, Suspense } from 'react'
import { Smartphone } from 'lucide-react'
import { CopyField } from '@/components/ReadUI'
import { isMockMode } from '@/config/features'
import { BridgeFrame } from '@/bridge/BridgeFrame'

const Simulator = import.meta.env.DEV && isMockMode
  ? lazy(() => import('@/mocks/HandoffSimulator'))
  : null

export function HandoffPanel({ id, username, onClose, simulateLabel }: {
  id: string; username: string; onClose: () => void; simulateLabel: string
}) {
  const title = isMockMode ? 'Chạy triển khai trên app' : 'Xác nhận triển khai trên laptop'
  return <section className="panel space-y-4 border-border" aria-label={title}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="section-title"><Smartphone aria-hidden="true" size={20} /> {title}</h2>
      <button type="button" className="read-button" onClick={onClose}>Đóng hướng dẫn</button>
    </div>
    <div className="flex flex-wrap items-center gap-2 rounded-xl bg-accent-soft p-3">
      <code className="break-all text-base font-semibold sm:text-lg">{id}</code><CopyField value={id} label="mã triển khai" />
    </div>
    <p>Tài khoản · <strong>{username}</strong></p>
    {Simulator && <Suspense fallback={null}><Simulator id={id} label={simulateLabel} /></Suspense>}
    {!isMockMode && <BridgeFrame flow="deploy" operationId={id} onStatus={() => {}} reconcile={onClose} />}
  </section>
}
