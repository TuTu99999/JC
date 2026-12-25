import { useQuery } from '@tanstack/react-query'
import { FileText, X } from 'lucide-react'
import { useState } from 'react'
import { diagnosticApi, type DiagnosticCase } from '@/api/endpoints/diagnostics'
import { EpochTime, QueryView } from '@/components/ReadUI'
import { Modal } from '@/components/ui/Modal'
import { Pagination } from '@/components/ui/Pagination'

export function Findings({ item, onSource }: { item: DiagnosticCase; onSource: (id: string) => void }) {
  const report = item.report
  return <section className="panel space-y-5"><h2 className="section-title">Nhận định</h2>
    {!report && <p className="text-sm text-muted-foreground">Kết quả sẽ xuất hiện sau khi đối chiếu bằng chứng.</p>}
    {report && <>
      {(['facts', 'hypotheses'] as const).map((kind) => !!report[kind].length && <div key={kind} className="space-y-3">
        <h3 className="text-sm font-semibold text-muted-foreground">{kind === 'facts' ? 'Đã quan sát' : 'Cần xác minh'}</h3>
        {report[kind].map((finding, index) => <div key={index} className="space-y-2 border-l-2 border-primary/20 pl-3"><p className="text-sm leading-6">{finding.text}</p>
          <div className="flex flex-wrap gap-2">{finding.evidence_ids.map((id, i) => <button key={id} type="button" className="rounded-md bg-primary/10 px-2 py-1 text-xs font-medium text-primary" onClick={() => onSource(id)}>Bằng chứng {i + 1}</button>)}</div>
        </div>)}
      </div>)}
      {!!report.recommendations.length && <div className="space-y-2 border-t border-border pt-4"><h3 className="text-sm font-semibold">Đề xuất xử lý</h3><ul className="list-disc space-y-2 pl-4 text-sm leading-6">{report.recommendations.map((line, i) => <li key={i}>{line}</li>)}</ul></div>}
    </>}
  </section>
}

export function EvidencePanel({ item, selected, onSource }: { item: DiagnosticCase; selected: string | null; onSource: (id: string | null) => void }) {
  const [page, setPage] = useState(0)
  const list = useQuery({ queryKey: ['diagnostic-evidence', item.id, item.version, page],
    queryFn: ({ signal }) => diagnosticApi.evidence(item.id, page, signal), gcTime: 0 })
  const detail = useQuery({ queryKey: ['diagnostic-evidence-source', item.id, selected], enabled: !!selected,
    queryFn: ({ signal }) => diagnosticApi.source(item.id, selected!, signal), gcTime: 0 })
  return <section className="panel space-y-4"><h2 className="section-title">Bằng chứng</h2>
    <QueryView query={list}>{(data) => <>
      <ul className="divide-y divide-border">{data.items.map((source) => <li key={source.id} className="flex items-center gap-3 py-4 first:pt-0 last:pb-0"><FileText size={18} aria-hidden="true" className="shrink-0 text-primary" /><div className="min-w-0 flex-1"><p className="text-sm font-medium">{source.label}</p><p className="mt-1 text-xs text-muted-foreground"><EpochTime seconds={source.captured_at} /></p></div><button type="button" className="read-link text-sm" aria-label={`Xem ${source.label}`} onClick={() => onSource(source.id)}>Xem</button></li>)}</ul>
      <Pagination label="Phân trang bằng chứng" page={page} onPageChange={setPage} total={data.total} />
    </>}</QueryView>
    <Modal open={!!selected} onClose={() => onSource(null)} title={detail.data?.label ?? 'Bằng chứng'} className="max-w-3xl" headerAction={<button type="button" className="read-button" aria-label="Đóng bằng chứng" onClick={() => onSource(null)}><X size={18} /></button>}>
      {selected && <QueryView query={detail}>{(source) => <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-4 text-xs leading-6">{source.content}</pre>}</QueryView>}
    </Modal>
  </section>
}
