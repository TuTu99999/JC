import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, History, Rocket } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { developerApi } from '@/api/endpoints/developer'
import { readApi } from '@/api/endpoints/phase-two'
import { canCreateRequest, canCreateRollback, hasProjectRole } from '@/auth/permissions'
import { EmptyState, QueryView } from '@/components/ReadUI'
import { PageHeader } from '@/components/ui/PageHeader'
import type { Me, ReleaseRequest } from '@/types/phase-one'
import { RequestEditor } from './RequestEditor'
import { RollbackPicker } from './RollbackPicker'

export function NewRequestPage({ projectId, projectName = projectId, user }: { projectId: string; projectName?: string; user?: Me }) {
  const [search, setSearch] = useSearchParams()
  const navigate = useNavigate()
  const client = useQueryClient()
  const list = `/projects/${projectId}/requests`
  const canRollback = !!user && hasProjectRole(user, projectId, 'DEVELOPER') && canCreateRollback(user, projectId)
  const mode = search.get('mode') === 'rollback' && canRollback ? 'rollback' : 'release'
  const back = <Link to={list} className="inline-flex items-center gap-2 text-sm font-medium text-text-secondary hover:text-primary-hover">
    <ArrowLeft size={18} aria-hidden="true" />Yêu cầu phát hành</Link>
  if (!user || !canCreateRequest(user, projectId)) return <div className="space-y-6">{back}
    <EmptyState>Bạn không có quyền tạo yêu cầu trong dự án này.</EmptyState></div>

  function created(result: ReleaseRequest) {
    client.setQueryData(['release-request', result.id], result)
    void client.invalidateQueries({ queryKey: ['release-requests', projectId] })
    void client.invalidateQueries({ queryKey: ['project-history', projectId] })
    navigate(`/requests/${result.id}`)
  }
  const modes = [
    { id: 'release', label: 'Phát hành bản mới', Icon: Rocket },
    { id: 'rollback', label: 'Rollback về bản cũ', Icon: History },
  ] as const

  return <div className="mx-auto max-w-4xl space-y-6">
    {back}
    <PageHeader title={mode === 'rollback' ? 'Tạo yêu cầu rollback' : 'Tạo yêu cầu phát hành'} />
    {canRollback && <div role="radiogroup" aria-label="Loại yêu cầu" className="grid gap-3 sm:grid-cols-2">
      {modes.map(({ id, label, Icon }) => <button key={id} type="button" role="radio" aria-checked={mode === id}
        onClick={() => setSearch(id === 'rollback' ? { mode: 'rollback' } : {}, { replace: true })}
        className={`flex items-center gap-3 rounded-panel border-2 p-3 text-left transition-colors ${mode === id
          ? 'border-primary bg-primary-soft' : 'border-border bg-surface hover:border-primary/50'}`}>
        <span className={`rounded-control p-3 ${mode === id ? 'bg-primary text-white' : 'bg-surface-subtle text-text-secondary'}`}>
          <Icon size={22} aria-hidden="true" /></span>
        <span className="font-semibold">{label}</span>
      </button>)}
    </div>}
    {mode === 'rollback'
      ? <RollbackSource projectId={projectId} projectName={projectName} user={user} />
      : <RequestEditor key={search.get('artifact') ?? 'new'} bare projectId={projectId} projectName={projectName} user={user}
        artifactId={search.get('artifact') ?? undefined} action={developerApi.create} onCancel={() => navigate(list)} onSuccess={created} />}
  </div>
}

function RollbackSource({ projectId, projectName, user }: { projectId: string; projectName: string; user: Me }) {
  const history = useQuery({ queryKey: ['project-history', projectId], queryFn: ({ signal }) => readApi.history(projectId, signal) })
  return <QueryView query={history}>{(items) =>
    <RollbackPicker projectId={projectId} projectName={projectName} user={user} jobs={items.deployments} requests={items.requests} />}</QueryView>
}
