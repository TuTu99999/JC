import { ReadPage } from '@/components/ReadUI'

export function DiagnosticsPage() {
  const configured = import.meta.env.VITE_BRIDGE_ORIGIN || 'http://127.0.0.1:8766'
  const bridge = URL.canParse(configured) ? new URL(configured) : undefined
  const monitor = bridge && ['http:', 'https:'].includes(bridge.protocol) ? bridge.origin : undefined
  return <ReadPage title="Chẩn đoán">
    <section className="panel space-y-3">
      {monitor ?
        <a className="read-link" href={monitor} target="_blank" rel="noopener noreferrer">Mở monitor APDU của bridge</a> : <p>Địa chỉ bridge chưa hợp lệ.</p>}
    </section>
  </ReadPage>
}
