import { ValidatedForm } from '@/components/ValidatedForm'
import { PaginatedItems } from '@/components/ui/Pagination'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { extendedApi } from '@/api/endpoints/phase-six'
import { ApiError } from '@/api/client'
import { createJsonMutationIntent } from '@/api/idempotency'
import { useSession } from '@/auth/session-context'
import { EmptyState, EpochTime, QueryView, StatusBadge } from '@/components/ReadUI'
import { features } from '@/config/features'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { ReasonDialog } from '@/features/handoff/ReasonDialog'
import type { ApprovalPolicy, ReleaseControl } from '@/types/extended'
import { useQuery } from '@tanstack/react-query'
import { projectsApi } from '@/api/endpoints/phase-one'
import { useApprovalPolicy, useReleaseControl } from './release-queries'
import { Unavailable } from './Unavailable'

export function ControlPage({ projectId }: { projectId: string }) {
  return features.releaseFreeze ? <ControlContent key={projectId} projectId={projectId} />
    : <Unavailable title="Chính sách duyệt và khóa dự án" />
}

function ControlContent({ projectId }: { projectId: string }) {
  const control = useReleaseControl(projectId)
  const policy = useApprovalPolicy(projectId)
  return <div className="space-y-4">
    {features.dualApproval && <QueryView query={policy}>{(item) => <PolicyForm item={item} />}</QueryView>}
    <QueryView query={control}>{(item) => <FreezeForm item={item} />}</QueryView>
  </div>
}

function refreshRelease(client: ReturnType<typeof useQueryClient>, projectId: string) {
  for (const key of [['release-control', projectId], ['approval-policy', projectId], ['release-requests', projectId],
    ['project-history', projectId], ['release-request'], ['approval-group'], ['request-approvals'], ['device-deployments'], ['deployment'], ['admin-audit']]) {
    void client.invalidateQueries({ queryKey: key })
  }
}

function FreezeForm({ item }: { item: ReleaseControl }) {
  const [editing, edit] = useState(false)
  const [saved, setSaved] = useState('')
  const { maintenance } = useSession()
  const client = useQueryClient()
  const project = item.project_id
  const mutation = useIdempotentMutation<ReleaseControl>((result) => {
    client.setQueryData(['release-control', project], result)
    edit(false)
    setSaved(result.frozen ? 'Đã khóa phát hành.' : 'Đã mở khóa phát hành.')
    refreshRelease(client, project)
  }, () => refreshRelease(client, project))
  const label = item.frozen ? 'Mở khóa phát hành' : 'Khóa phát hành'
  return <section className="panel space-y-3">
    <h2 className="section-title">Khóa phát hành</h2>
    <StatusBadge status={item.frozen ? 'RELEASE_FROZEN' : 'RELEASE_OPEN'} />
    {item.changed_at !== null && <p className="text-sm">{item.changed_by_username ?? item.changed_by} · <EpochTime seconds={item.changed_at} /> · {item.reason}</p>}
    <button type="button" className="read-button" disabled={!!maintenance} onClick={() => edit(true)}>{label}</button>
    {saved && <p role="status">{saved}</p>}
    {editing && <ReasonDialog title={label} confirmLabel="Xác nhận" pending={mutation.pending} disabled={!!maintenance || mutation.canRetry}
      onClose={() => edit(false)} onSubmit={(reason) => mutation.run(
        createJsonMutationIntent({ expected_version: item.version, reason }),
        (intent) => extendedApi.freeze(project, !item.frozen, intent),
      )}>
      <p className="text-sm text-muted-foreground">{item.frozen ? 'Các lượt duyệt và triển khai đã hủy vẫn giữ nguyên trạng thái.'
        : 'Lượt duyệt chưa dùng và triển khai đã chuẩn bị sẽ mất hiệu lực. Lượt đang chạy vẫn cần báo kết quả.'}</p>
      <MutationFeedback {...mutation} disabled={!!maintenance} />
    </ReasonDialog>}
  </section>
}

function PolicyForm({ item }: { item: ApprovalPolicy }) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const [draft, update] = useState<typeof item.environments>()
  const [saved, setSaved] = useState(false)
  const values = draft ?? item.environments
  const environments = useQuery({ queryKey: ['environments', item.project_id],
    queryFn: ({ signal }) => projectsApi.environments(item.project_id, signal) })
  const mutation = useIdempotentMutation<ApprovalPolicy>((result) => {
    update(undefined)
    setSaved(true)
    client.setQueryData(['approval-policy', item.project_id], result)
    refreshRelease(client, item.project_id)
  }, (error) => {
    if (error instanceof ApiError && error.code === 'VERSION_CONFLICT') {
      update(undefined)
      refreshRelease(client, item.project_id)
    }
  })

  return <ValidatedForm error={mutation.error} className="panel space-y-4" aria-label="Chính sách duyệt theo môi trường" onSubmit={(event) => {
    event.preventDefault()
    if (maintenance || mutation.pending || mutation.canRetry) return
    setSaved(false)
    mutation.run(createJsonMutationIntent({ expected_version: item.policy_version, environments: values }),
      (intent) => extendedApi.savePolicy(item.project_id, intent))
  }}>
    <h2 className="section-title">Chính sách duyệt theo môi trường</h2>
    {values.length === 0 ? <EmptyState>Dự án chưa có môi trường.</EmptyState> :
      <QueryView query={environments}>{(items) => <PaginatedItems label="chính sách môi trường" className="grid gap-3 sm:grid-cols-2">
        {values.map((entry) => <label key={entry.environment_id} className="space-y-1 text-sm font-medium">
          <span>{items.find(({ id }) => id === entry.environment_id)?.name ?? entry.environment_id}</span>
          <select className="read-select" disabled={!!maintenance || mutation.pending || mutation.canRetry} value={entry.required_approvals}
            onChange={(event) => update(values.map((value) => value.environment_id === entry.environment_id
              ? { ...value, required_approvals: event.target.value === '2' ? 2 : 1 } : value))}>
            <option value="1">Một người duyệt</option><option value="2">Hai người duyệt</option>
          </select>
        </label>)}
      </PaginatedItems>}</QueryView>}
    <button className="read-button" type="submit" disabled={!values.length || !!maintenance || mutation.pending || mutation.canRetry}>{mutation.pending ? 'Đang lưu…' : 'Lưu chính sách duyệt'}</button>
    <MutationFeedback {...mutation} disabled={!!maintenance} />
    {saved && <p role="status">Đã lưu chính sách duyệt.</p>}
  </ValidatedForm>
}
