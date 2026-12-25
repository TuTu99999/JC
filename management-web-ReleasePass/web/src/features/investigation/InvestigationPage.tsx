import { useQuery, useQueryClient } from '@tanstack/react-query'
import { FileSearch, RefreshCw, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { diagnosticApi, type DiagnosticCase, type DiagnosticContext } from '@/api/endpoints/diagnostics'
import { ApiError } from '@/api/client'
import { createJsonMutationIntent } from '@/api/idempotency'
import { canInvestigateDeployment } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { DownloadButton } from '@/components/DownloadButton'
import { ErrorBanner } from '@/components/ErrorBanner'
import { ValidatedForm } from '@/components/ValidatedForm'
import { EpochTime, QueryView } from '@/components/ReadUI'
import { Modal } from '@/components/ui/Modal'
import { Pagination } from '@/components/ui/Pagination'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { pollAllowed } from '@/features/handoff/polling'
import type { Me } from '@/types/phase-one'
import { EvidencePanel, Findings } from './InvestigationReport'
import { InvestigationRollback } from './InvestigationRollback'
import { activeCase, agentLabels, issueLabels, statusLabels } from './labels'
import { reportFilename } from './report-filename'

export function InvestigationPage({ deploymentId, user }: { deploymentId: string; user: Me }) {
  const [search, setSearch] = useSearchParams()
  const [page, setPage] = useState(0)
  const [open, setOpen] = useState(false)
  const client = useQueryClient()
  const list = useQuery({ queryKey: ['diagnostic-cases', deploymentId, page],
    queryFn: ({ signal }) => diagnosticApi.list(deploymentId, page, signal),
    refetchInterval: ({ state }) => pollAllowed(state.error) && state.data?.items.some((c) => activeCase(c.status)) ? 5000 : false,
    refetchIntervalInBackground: false })
  const selected = search.get('case') ?? list.data?.items[0]?.id
  const detail = useQuery({ queryKey: ['diagnostic-case', selected], enabled: !!selected,
    queryFn: async ({ signal }) => {
      const result = await diagnosticApi.get(selected!, signal)
      if (result.deployment_id !== deploymentId) throw new ApiError(404, 'NOT_FOUND', 'Điều tra không thuộc lần triển khai này.')
      return result
    },
    refetchInterval: ({ state }) => pollAllowed(state.error) && activeCase(state.data?.status ?? '') ? 5000 : false,
    refetchIntervalInBackground: false })
  const item = detail.data
  const context = item?.context ?? list.data?.context
  const canCreate = !!list.data?.can_create && !!context && canInvestigateDeployment(user, context)
  const busy = !!item && activeCase(item.status)
  function created(result: DiagnosticCase) {
    client.setQueryData(['diagnostic-case', result.id], result)
    void client.invalidateQueries({ queryKey: ['diagnostic-cases', deploymentId] })
    setSearch({ case: result.id }); setPage(0); setOpen(false)
  }
  return <main className="mx-auto w-full max-w-6xl space-y-6" aria-label="Điều tra sự cố">
    <Link className="read-link text-sm" to={`/deployments/${deploymentId}`}>Triển khai / Chi tiết</Link>
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div className="space-y-2"><h1 className="text-page font-bold">Điều tra sự cố</h1>
        {context && <p className="text-sm text-muted-foreground">{context.project_name} · {context.version_name} · {context.device_name}</p>}
        {item && <span role="status" className={`inline-flex rounded-full px-3 py-1 text-xs font-medium ${item.status === 'COMPLETED' ? 'bg-emerald-50 text-emerald-800' : busy ? 'bg-blue-50 text-blue-800' : 'bg-amber-50 text-amber-900'}`}>{statusLabels[item.status]}</span>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {item?.report && !busy && <DownloadButton label="Tải báo cáo tổng hợp" filename={reportFilename(item.version, item.updated_at)} fetchFile={() => diagnosticApi.pdf(item)} />}
        {canCreate && <button type="button" className="read-button" aria-label={item ? 'Phân tích lại' : 'Điều tra sự cố'} title={item ? 'Phân tích lại' : 'Điều tra sự cố'} disabled={busy} onClick={() => setOpen(true)}>
          {item ? <RefreshCw size={18} aria-hidden="true" /> : <><FileSearch size={18} aria-hidden="true" /> Bắt đầu điều tra</>}
        </button>}
      </div>
    </header>
    <QueryView query={list}>{(data) => <>
      {!data.provider_ready && <p role="alert" className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900">Chưa cấu hình kết nối AI qua 9Router. Các bằng chứng vẫn được lưu khi mở điều tra.</p>}
      {data.items.length > 1 && <label className="block max-w-md space-y-1 text-sm">Lần điều tra
        <select className="read-select" value={selected ?? ''} onChange={(e) => setSearch({ case: e.target.value })}>
          {data.items.map((c) => <option key={c.id} value={c.id}>{new Date(c.created_at * 1000).toLocaleString('vi-VN')} · {statusLabels[c.status]}</option>)}
        </select></label>}
      <Pagination label="Phân trang các lần điều tra" page={page} onPageChange={(next) => { setPage(next); setSearch({}) }} total={data.total} />
      {!selected && <section className="panel flex flex-col items-center gap-3 py-14 text-center"><FileSearch size={32} className="text-primary" /><h2 className="section-title">Chưa có điều tra</h2><p className="text-sm text-muted-foreground">{canCreate ? 'Mô tả sự cố để bắt đầu.' : 'Chưa có báo cáo cho lần triển khai này.'}</p></section>}
    </>}</QueryView>
    {selected && <QueryView query={detail}>{(current) => <CaseReport key={current.id} item={current} user={user} />}</QueryView>}
    {context && <NewInvestigation open={open} close={() => setOpen(false)} context={context} onCreated={created} allowed={canCreate && !busy} />}
  </main>
}

function NewInvestigation({ open, close, context, onCreated, allowed }: { open: boolean; close: () => void; context: DiagnosticContext; onCreated: (value: DiagnosticCase) => void; allowed: boolean }) {
  const [description, setDescription] = useState('')
  const [touched, setTouched] = useState(false)
  const { maintenance } = useSession()
  const mutation = useIdempotentMutation<DiagnosticCase>(onCreated)
  const valid = description.trim().length >= 3 && description.trim().length <= 1000
  return <Modal open={open} onClose={close} title="Điều tra sự cố" className="max-w-lg" headerAction={<button type="button" className="read-button" aria-label="Đóng" onClick={close}><X size={18} /></button>}>
    <ValidatedForm error={mutation.error} className="space-y-4" onSubmit={(e) => { e.preventDefault(); setTouched(true); if (valid && allowed && !maintenance && !mutation.pending) mutation.run(createJsonMutationIntent({ description: description.trim() }), (intent) => diagnosticApi.create(context.deployment_id, intent)) }}>
      <label className="block space-y-2 text-sm font-medium" htmlFor="incident-description">Sự cố gặp phải</label>
      <textarea id="incident-description" name="description" className="read-input min-h-28 w-full" value={description} maxLength={1000} aria-invalid={touched && !valid} aria-describedby={touched && !valid ? 'incident-description-error' : undefined} onChange={(e) => setDescription(e.target.value)} onBlur={() => setTouched(true)} placeholder="Ví dụ: Ứng dụng thoát khi mở màn hình đăng nhập" />
      {touched && !valid && <p id="incident-description-error" role="alert" className="text-sm text-red-700">Nhập mô tả từ 3 đến 1.000 ký tự.</p>}
      <MutationFeedback {...mutation} disabled={!allowed || !!maintenance} />
      <div className="flex justify-end gap-2"><button type="button" className="read-button" onClick={close}>Hủy</button><button type="submit" className="read-button bg-primary text-white" disabled={mutation.pending || !allowed || !!maintenance}>{mutation.pending ? 'Đang tạo…' : 'Bắt đầu điều tra'}</button></div>
    </ValidatedForm>
  </Modal>
}

function CaseReport({ item, user }: { item: DiagnosticCase; user: Me }) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const [source, setSource] = useState<string | null>(null)
  const cancel = useIdempotentMutation<DiagnosticCase>((value) => {
    client.setQueryData(['diagnostic-case', value.id], value)
    void client.invalidateQueries({ queryKey: ['diagnostic-cases', value.deployment_id] })
  })
  return <div className="space-y-5">
    <ol aria-label="Tiến trình điều tra" className="grid gap-3 sm:grid-cols-3">{Object.entries(agentLabels).map(([role, label], index) => {
      const run = [...item.agents].reverse().find((a) => a.role === role)
      const state = run?.status === 'COMPLETED' ? 'Hoàn tất' : run?.status === 'RUNNING' ? 'Đang phân tích' : run?.status === 'FAILED' ? 'Chưa hoàn tất' : activeCase(item.status) ? 'Đang chờ' : 'Chưa thực hiện'
      return <li key={role} className="panel flex items-center gap-3 !p-4"><span className="flex h-9 w-9 items-center justify-center rounded-full bg-primary/10 font-semibold text-primary">{index + 1}</span><div><p className="text-sm font-semibold">{label}</p><p className="text-xs text-muted-foreground">{state}</p></div></li>
    })}</ol>
    {item.error_code && <p role="alert" className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900">{issueLabels[item.error_code] ?? 'Điều tra chưa hoàn tất. Xem thông tin còn thiếu và thử lại.'}</p>}
    {item.context_changed && <p role="alert" className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900">Trạng thái yêu cầu hoặc thiết bị đã thay đổi. Báo cáo phản ánh thời điểm mở điều tra.</p>}
    <section className="panel space-y-4">
      <h2 className="section-title">{item.report?.summary ?? (activeCase(item.status) ? 'Đang thu thập và đối chiếu bằng chứng…' : 'Chưa có kết luận')}</h2>
      <dl className="grid gap-4 border-t border-border pt-4 text-sm sm:grid-cols-3">
        <div><dt className="text-muted-foreground">Cài đặt</dt><dd className="mt-1 font-medium">{item.context.deployment_status === 'SUCCEEDED' ? 'Đã cài thành công' : item.context.deployment_status === 'FAILED' ? 'Cài đặt thất bại' : 'Chưa xác nhận kết quả'}</dd></div>
        <div><dt className="text-muted-foreground">Bản trước</dt><dd className="mt-1 font-medium">{item.context.baseline_version ?? 'Chưa có'}</dd></div>
        <div><dt className="text-muted-foreground">Thiết bị</dt><dd className="mt-1 font-medium">{item.context.device_name}</dd></div>
      </dl>
    </section>
    <div className="grid items-start gap-5 lg:grid-cols-[1.4fr_1fr]"><Findings item={item} onSource={setSource} /><EvidencePanel item={item} selected={source} onSource={setSource} /></div>
    {!!item.report?.missing.length && <details className="panel"><summary className="cursor-pointer font-semibold">Thông tin còn thiếu <span className="ml-2 text-sm font-normal text-muted-foreground">{item.report.missing.length}</span></summary><ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-muted-foreground">{item.report.missing.map((line, i) => <li key={i}>{line}</li>)}</ul></details>}
    <footer className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground"><span>{item.report ? 'Báo cáo tạo lúc' : 'Cập nhật'} <EpochTime seconds={item.updated_at} /></span>{item.can_cancel && <button className="read-button" type="button" disabled={!!maintenance || cancel.pending} onClick={() => cancel.run(createJsonMutationIntent({ expected_version: item.version }), (intent) => diagnosticApi.cancel(item.id, intent))}>Hủy điều tra</button>}</footer>
    {cancel.error ? <ErrorBanner error={cancel.error} /> : null}
    {!activeCase(item.status) && item.report && <InvestigationRollback item={item} user={user} />}
  </div>
}
