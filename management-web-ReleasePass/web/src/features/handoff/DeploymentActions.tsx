import { ValidatedForm } from '@/components/ValidatedForm'
import { extendedApi } from '@/api/endpoints/phase-six'
import { PaginatedItems } from '@/components/ui/Pagination'
import { features } from '@/config/features'
import { refreshOnFreeze, useReleaseControl } from '@/features/extended/release-queries'
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { projectsApi } from '@/api/endpoints/phase-one'
import { VerificationResult } from '@/features/extended/EvidencePages'
import { handoffApi } from '@/api/endpoints/handoff'
import { readApi } from '@/api/endpoints/phase-two'
import { createJsonMutationIntent } from '@/api/idempotency'
import { canMarkUnknown, canPrepare, canRunDeployment, canPrepareDeployment, canReadInvestigation } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
import { CopyField, EpochTime, HashText, QueryView, StatusBadge } from '@/components/ReadUI'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import type { Device, Job, Me } from '@/types/phase-one'
import { HandoffPanel } from './HandoffPanel'
import { Button } from '@/components/ui/Button'
import { AlertTriangle, Check, Info, Rocket, SearchCheck } from 'lucide-react'
import { pollAllowed } from './polling'
import { ReasonDialog } from './ReasonDialog'

export function DeploymentActions({ user, projectId, device, jobs, initialApproval }: {
  user: Me; projectId: string; device: Device; jobs: Job[]; initialApproval?: string
}) {
  const navigate = useNavigate()
  const unknown = jobs.filter((job) => job.status === 'UNKNOWN')
  const busy = unknown.length > 0 || jobs.some((job) => job.status === 'STARTED')
  return <div className="space-y-4">
    <PaginatedItems label="triển khai cần đối soát">{unknown.map((job) => <div key={job.id} role="alert" className="flex gap-3 rounded-control border border-red-200 bg-red-50 p-4 text-red-950">
      <AlertTriangle size={22} aria-hidden="true" className="mt-0.5 shrink-0" />
      <div className="min-w-0 space-y-1">
        <p className="font-semibold">Thiết bị đang khóa, cần đối soát cùng deploymentId.</p>
        <p className="flex min-w-0 items-center gap-1"><code className="break-all text-sm">{job.id}</code><CopyField value={job.id} label="mã triển khai cần đối soát" /></p>
      </div>
    </div>)}</PaginatedItems>
    {canPrepareDeployment(user, projectId) && !busy && <PrepareForm user={user} projectId={projectId} device={device} onPrepared={(id) => navigate(`/deployments/${id}?project=${projectId}`)}
      initialApproval={initialApproval} />}
  </div>
}

function PrepareForm({ user, projectId, device, onPrepared, initialApproval }: {
  user: Me; projectId: string; device: Device; onPrepared: (id: string) => void; initialApproval?: string
}) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const [approvalId, setApproval] = useState(initialApproval ?? '')
  // A device has exactly one bound runner, so there is nothing to choose.
  const runnerId = device.runner_id ?? ''
  const frozen = useReleaseControl(projectId).data?.frozen === true
  const history = useQuery({ queryKey: ['project-history', projectId], queryFn: ({ signal }) => readApi.history(projectId, signal) })
  const grouped = features.dualApproval ? history.data?.requests.filter((item) =>
    item.device_id === device.id && !!item.approval_group_id && ['APPROVED', 'PARTIALLY_APPROVED'].includes(item.status)) ?? [] : []
  const groups = useQueries({ queries: grouped.map((item) => ({ queryKey: ['approval-group', item.id],
    queryFn: ({ signal }: { signal: AbortSignal }) => extendedApi.group(item.id, signal) })) })
  const mutation = useIdempotentMutation<Job>((result) => {
    client.setQueryData(['deployment', result.id], result)
    onPrepared(result.id)
    setApproval('')
    void client.invalidateQueries({ queryKey: ['deployments', projectId] })
    void client.invalidateQueries({ queryKey: ['device-deployments', device.id] })
    void client.invalidateQueries({ queryKey: ['project-history', projectId] })
    void client.invalidateQueries({ queryKey: ['approver-activity'] })
  }, (error) => {
    refreshOnFreeze(error, client, projectId)
    void client.invalidateQueries({ queryKey: ['approval-group'] })
    void client.invalidateQueries({ queryKey: ['deployments', projectId] })
    void client.invalidateQueries({ queryKey: ['device-deployments', device.id] })
    void client.invalidateQueries({ queryKey: ['project-history', projectId] })
    void client.invalidateQueries({ queryKey: ['approver-activity'] })
  })

  return <QueryView query={history}>{(data) => {
    const ready = [
      ...data.approvals.flatMap((approval) => {
        const request = data.requests.find((item) => item.id === approval.request_id)
        return request?.device_id === device.id && !request.approver_ids && request.status === 'APPROVED'
          && request.revision === approval.revision && canPrepare(user, request, approval)
          ? [{ id: approval.id, request, group: false }] : []
      }),
      ...groups.flatMap((query, index) => !query.error && query.data && canPrepare(user, grouped[index], { status: 'ISSUED', effective: query.data.effective })
        ? [{ id: query.data.id, request: grouped[index], group: true }] : []),
    ]
    const selection = ready.find((item) => item.id === approvalId)
    const allowed = !!runnerId && !!selection && !frozen
    const blockers = [
      ...(ready.length === 0 ? ['Thiết bị chưa có lượt duyệt còn hiệu lực.'] : []),
      ...(grouped.length > 0 && !ready.some((item) => item.group) ? ['Nhóm duyệt chưa đủ chữ ký hoặc đã mất hiệu lực.'] : []),
      ...(!device.runner_id ? ['Thiết bị chưa được gán runner.'] : []),
      ...(frozen ? ['Dự án đang bị khóa phát hành.'] : []),
    ]
    if (ready.length === 0) return <ul aria-label="Chuẩn bị triển khai" className="space-y-1 rounded-control bg-surface-subtle p-3 text-sm text-text-secondary">
      {blockers.map((text) => <li key={text} className="flex items-center gap-2"><Info size={16} aria-hidden="true" className="shrink-0" />{text}</li>)}
    </ul>
    return <ValidatedForm error={mutation.error} className="space-y-4 rounded-panel border-2 border-primary/20 bg-surface p-5" aria-label="Chuẩn bị triển khai" onSubmit={(event) => {
      event.preventDefault()
      if (allowed && !maintenance && !mutation.pending) {
        const payload = selection.group ? { approval_group_id: selection.id, runner_id: runnerId }
          : { approval_id: selection.id, runner_id: runnerId }
        mutation.run(createJsonMutationIntent(payload), selection.group ? extendedApi.prepare : handoffApi.prepare)
      }
    }}>
      <div className="flex items-center gap-3">
        <span className="rounded-control bg-primary p-2.5 text-white"><Rocket size={20} aria-hidden="true" /></span>
        <h2 className="section-title">Chuẩn bị triển khai</h2>
      </div>
      {blockers.length > 0 && <ul className="space-y-1 rounded-control bg-surface-subtle p-3 text-sm text-text-secondary">
        {blockers.map((text) => <li key={text} className="flex items-center gap-2"><Info size={16} aria-hidden="true" className="shrink-0" />{text}</li>)}
      </ul>}
      <div className="max-w-xl">
        <label className="block space-y-1.5 text-sm font-medium"><span>Lượt duyệt còn hiệu lực</span>
          <select name={selection?.group ? 'approval_group_id' : 'approval_id'} required className="read-select" value={selection ? approvalId : ''}
            disabled={mutation.pending} onChange={(event) => setApproval(event.target.value)}>
            <option value="">Chọn lượt duyệt</option>
            {ready.map(({ id, request }) => <option key={id} value={id}>{request.reason || request.id}</option>)}
          </select>
        </label>
      </div>
      {selection && <p className="text-sm text-text-secondary">Yêu cầu: <Link className="read-link" to={`/requests/${selection.request.id}`}>{selection.request.reason || selection.request.id}</Link></p>}
      <MutationFeedback {...mutation} disabled={!!maintenance || frozen} />
      <div className="flex justify-end border-t border-border pt-4">
        <Button type="submit" disabled={!allowed || !!maintenance} loading={mutation.pending} loadingLabel="Đang chuẩn bị…">Chuẩn bị</Button>
      </div>
    </ValidatedForm>
  }}</QueryView>
}

export function DeploymentDetail({ id, user, projectId, deviceId, standalone = false }: {
  id: string; user: Me; projectId?: string; deviceId?: string; standalone?: boolean
}) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const [markOpen, setMarkOpen] = useState(false)
  const [handoffOpen, setHandoffOpen] = useState(false)
  const queryKey = ['deployment', id]
  const job = useQuery({
    queryKey,
    queryFn: ({ signal }) => handoffApi.deployment(id, signal),
    refetchInterval: ({ state }) => pollAllowed(state.error) && ['PREPARED', 'STARTED'].includes(state.data?.status ?? '') ? 5000 : false,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: ({ state }) => pollAllowed(state.error),
    refetchOnReconnect: ({ state }) => pollAllowed(state.error),
  })
  const requestQuery = useQuery({ queryKey: ['release-request', job.data?.request_id],
    enabled: !!job.data, queryFn: ({ signal }) => projectsApi.request(job.data!.request_id, signal) })
  const request = requestQuery.data
  const scope = request?.project_id ?? projectId
  const target = job.data?.device_id ?? deviceId
  const frozen = useReleaseControl(scope ?? '').data?.frozen === true
  const artifact = useQuery({ queryKey: ['artifact', request?.artifact_id], enabled: !!request?.artifact_id,
    queryFn: ({ signal }) => readApi.artifact(request!.artifact_id, signal) })
  const devices = useQuery({ queryKey: ['devices', request?.environment_id], enabled: !!request?.environment_id,
    queryFn: ({ signal }) => projectsApi.devices(request!.environment_id, signal) })
  const device = devices.data?.find((entry) => entry.id === target)
  const members = useQuery({ queryKey: ['project-members', scope], enabled: !!scope,
    queryFn: ({ signal }) => readApi.members(scope!, signal) })
  const verification = useQuery({ queryKey: ['verification', request?.id], enabled: !!request?.id,
    queryFn: ({ signal }) => extendedApi.verification(request!.id, signal) })
  const status = job.data?.status
  useEffect(() => {
    if (!status) return
    void client.invalidateQueries({ queryKey: ['approver-activity'] })
    if (target) void client.invalidateQueries({ queryKey: ['device-deployments', target] })
    if (scope) {
      void client.invalidateQueries({ queryKey: ['deployments', scope] })
      void client.invalidateQueries({ queryKey: ['project-history', scope] })
      void client.invalidateQueries({ queryKey: ['rollback-current-deployments', scope] })
    }
  }, [status, client, target, scope])

  const mark = useMutation({
    mutationFn: (reason: string) => handoffApi.markUnknown(id, reason),
    retry: false,
    onSuccess: (result) => { client.setQueryData(queryKey, result); setMarkOpen(false) },
    onError: () => void client.invalidateQueries({ queryKey }),
  })
  return <QueryView query={job}>{(item) => {
    const deviceName = device?.name ?? item.device_id
    const canRun = !requestQuery.error && request && canRunDeployment(user, request, item)
    return <section aria-label="Chi tiết triển khai" className="space-y-4">
    {scope && canReadInvestigation(user, scope) && <div className="flex justify-end"><Link className="ui-button border-control-border bg-surface hover:bg-surface-subtle" to={`/deployments/${id}/investigation`}><SearchCheck size={18} aria-hidden="true" />Điều tra sự cố</Link></div>}
    {standalone && <>
      <section className="panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="section-title">Bản sẽ cài</h2>
          <Link className="read-link" to={`/requests/${item.request_id}`}>Xem yêu cầu</Link>
        </div>
        <QueryView query={requestQuery}>{() => <QueryView query={artifact}>{(apk) =>
          <dl className="grid gap-4 text-sm sm:grid-cols-3 [&_dt]:text-text-secondary [&_dd]:mt-1 [&_dd]:font-semibold">
            <div><dt>Thiết bị đích</dt><dd>{deviceName}</dd></div>
            <div><dt>Package</dt><dd className="break-all">{apk.package_name}</dd></div>
            <div><dt>Phiên bản</dt><dd>{apk.version_name} ({apk.version_code})</dd></div>
            <div className="sm:col-span-3"><dt>SHA-256 APK</dt><dd><HashText hash={apk.sha256} label="SHA-256 APK" /></dd></div>
          </dl>}</QueryView>}</QueryView>
      </section>
    </>}
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="section-title">Tiến trình</h2>
        <div className="flex min-w-0 flex-wrap items-center gap-2"><StatusBadge status={item.status} />
          <code className="break-all text-xs text-text-secondary">{item.id}</code><CopyField value={item.id} label="mã triển khai" /></div>
      </div>
      <ol aria-label="Các mốc triển khai" className="space-y-0">
        {([['Chuẩn bị', item.prepared_at], ['Bắt đầu', item.started_at], ['Kết thúc', item.finished_at]] as const).map(([label, at], index) =>
          <li key={label} className="relative flex gap-3 pb-4 last:pb-0">
            {index < 2 && <span aria-hidden="true" className={`absolute left-[11px] top-6 h-[calc(100%-1rem)] w-0.5 ${at !== null ? 'bg-primary/40' : 'bg-border'}`} />}
            <span aria-hidden="true" className={`mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full ${at !== null ? 'bg-primary text-white' : 'border-2 border-border bg-surface'}`}>
              {at !== null && <Check size={14} />}</span>
            <div><p className={at !== null ? 'font-medium' : 'text-text-secondary'}>{label}</p>
              <p className="text-sm text-text-secondary">{at !== null ? <EpochTime seconds={at} /> : 'Chưa diễn ra'}</p></div>
          </li>)}
      </ol>
      {item.reason && <p className="rounded-control bg-surface-subtle p-3 text-sm">{item.reason}</p>}
      {item.status === 'SUCCEEDED' && <div className="space-y-2 rounded-control border border-success/30 bg-success/5 p-3">
        <p>Đã cài trên {deviceName} · Version code quan sát: {item.observed_version_code ?? '—'}</p>
        <HashText hash={item.installed_sha256} label="SHA-256 đã cài" />
      </div>}
      {item.status === 'UNKNOWN' && <div role="alert" className="space-y-2 rounded-lg bg-warning-soft p-3">
        <p className="font-semibold">Chưa xác định kết quả</p>
        <p>Thiết bị đang khóa để đối soát lượt triển khai {item.id}.</p>
        <button type="button" className="read-button" disabled={job.isFetching} onClick={() => void job.refetch()}>Kiểm tra lại trạng thái</button>
      </div>}
    </section>
    {standalone && <>
      <section className="panel space-y-3">
        <h2 className="section-title">Xác nhận</h2>
        <p>Người chuẩn bị: {item.prepared_by === user.id ? user.username
          : members.data?.find((person) => person.id === item.prepared_by)?.username ?? item.prepared_by}</p>
        {request && <p>{request.action === 'ROLLBACK' ? 'Khôi phục phiên bản' : 'Cài bản phát hành'} lên {deviceName}</p>}
        {canRun && device && device.runner_id !== item.runner_id && <p role="status">Thiết bị đã đổi runner liên kết.</p>}
        {canRun && device && device.runner_id === item.runner_id && <>
          <Button disabled={frozen || !!maintenance || !!verification.error || !verification.data?.can_deploy}
            onClick={() => setHandoffOpen(true)}><Rocket size={18} aria-hidden="true" />Triển khai lên {deviceName}</Button>
          {handoffOpen && !frozen && !maintenance && verification.data?.can_deploy && !verification.error &&
            <HandoffPanel id={item.id} username={user.username} onClose={() => setHandoffOpen(false)}
              simulateLabel={`Xác nhận triển khai lên ${deviceName} (giả lập)`} />}
        </>}
      </section>
      {request && <QueryView query={verification}>{(result) => <VerificationResult title="Kiểm chứng" result={result} user={user} />}</QueryView>}
    </>}
    {!standalone && canRun && <Link className="read-link" to={`/deployments/${id}?project=${scope ?? ''}`}>Xem xác nhận triển khai</Link>}
    {canMarkUnknown(user, item) && <Button variant="secondary" disabled={!!maintenance}
      onClick={() => { mark.reset(); setMarkOpen(true) }}>Đánh dấu không rõ kết quả</Button>}
    {markOpen && <ReasonDialog title="Đánh dấu không rõ kết quả" confirmLabel="Xác nhận đánh dấu"
      pending={mark.isPending} disabled={!!maintenance || !canMarkUnknown(user, item)}
      onClose={() => setMarkOpen(false)} onSubmit={(reason) => mark.mutate(reason)}>
      {mark.error && <ErrorBanner error={mark.error} />}
    </ReasonDialog>}
  </section>}}</QueryView>
}
