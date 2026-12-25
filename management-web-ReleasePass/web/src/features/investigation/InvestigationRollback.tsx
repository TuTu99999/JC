import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { readApi } from '@/api/endpoints/phase-two'
import type { DiagnosticCase } from '@/api/endpoints/diagnostics'
import { canCreateRollback, hasProjectCapability } from '@/auth/permissions'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Modal } from '@/components/ui/Modal'
import { CreateRequest } from '@/features/developer/CreateRequest'
import type { Me } from '@/types/phase-one'

export function InvestigationRollback({ item, user }: { item: DiagnosticCase; user: Me }) {
  const [open, setOpen] = useState(false)
  const context = item.context
  const developer = canCreateRollback(user, context.project_id)
  const approver = hasProjectCapability(user, context.project_id, 'request.review')
  const eligible = !!context.baseline_deployment_id && context.is_current_deployment && !item.context_changed
  const history = useQuery({ queryKey: ['project-history', context.project_id],
    queryFn: ({ signal }) => readApi.history(context.project_id, signal), enabled: eligible && (developer || approver) })
  const target = history.data?.deployments.find((job) => job.id === context.baseline_deployment_id && job.status === 'SUCCEEDED')
  const baseline = history.data?.deployments.find((job) => job.id === item.deployment_id && job.status === 'SUCCEEDED')
  const rollback = history.data?.requests.find((request) => request.action === 'ROLLBACK' && request.target_deployment_id === target?.id
    && request.base_deployment_id === baseline?.id && ['DRAFT', 'PENDING_APPROVAL', 'PARTIALLY_APPROVED', 'APPROVED'].includes(request.status))
  if (!eligible) return null
  if (history.error) return <ErrorBanner error={history.error} />
  if (!target || !baseline) return null
  return <div className="flex justify-end border-t border-border pt-5">
    {rollback ? <Link className="read-button bg-primary text-white" to={`/requests/${rollback.id}`}>Xem yêu cầu rollback</Link> : developer
      ? <button type="button" className="read-button bg-primary text-white" onClick={() => setOpen(true)}>Tạo yêu cầu rollback</button> : null}
    {developer && <Modal open={open} onClose={() => setOpen(false)} title="Tạo yêu cầu rollback" className="max-w-3xl" headerAction={<button type="button" className="read-button" onClick={() => setOpen(false)}>Đóng</button>}>
      {open && <CreateRequest projectId={context.project_id} projectName={context.project_name} user={user}
        rollbackTarget={target} rollbackBaseline={baseline} initiallyOpen onDismiss={() => setOpen(false)}
        rollbackEnvironment={history.data?.requests.find((r) => r.id === target.request_id)?.environment_id} />}
    </Modal>}
  </div>
}
