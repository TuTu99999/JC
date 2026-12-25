import { PaginatedItems } from '@/components/ui/Pagination'
import { refreshOnFreeze } from '@/features/extended/release-queries'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { handoffApi } from '@/api/endpoints/handoff'
import { createJsonMutationIntent } from '@/api/idempotency'
import { canCancelApproval, canEmergencyRevoke, canReject, canSign } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import type { Me, ReleaseRequest } from '@/types/phase-one'
import type { ApprovalRecord } from '@/types/phase-two'
import { refreshApprovals } from './approval-queries'
import { ReasonDialog } from './ReasonDialog'
import { RevokeApproval } from './RevokeApproval'

export function ApprovalActions({ request, user, approvals, onPolling, roundInvalid, showSign = true, compact = false, hideReject = false, requestReject = 0 }: {
  request: ReleaseRequest; user: Me; approvals: ApprovalRecord[]; onPolling?: (value: boolean) => void
  roundInvalid?: boolean; showSign?: boolean; compact?: boolean
  hideReject?: boolean; requestReject?: number
}) {
  const { maintenance } = useSession()
  const client = useQueryClient()
  const [conflict, setConflict] = useState<ApiError>()
  const [revocation, setRevocation] = useState<string>()
  const [reasonDialog, showDialog] = useState<{ kind: 'reject' | 'emergency'; id: string }>()
  const assigned = !roundInvalid && canSign(user, request)
  const sign = assigned && !request.signed_approver_ids?.includes(user.id)
    && !approvals.some((item) => item.approver_id === user.id && item.revision === request.revision)
  const approvalList = approvals.filter((item) => canCancelApproval(user, request, item) || canEmergencyRevoke(user, item))
  const rejectionAllowed = canReject(user, request) && !maintenance && !roundInvalid
  useEffect(() => {
    if (requestReject > 0 && rejectionAllowed) showDialog({ kind: 'reject', id: request.id })
  }, [requestReject, rejectionAllowed, request.id])

  function refresh() {
    void refreshApprovals(client, request)
  }
  const reject = useIdempotentMutation<ReleaseRequest>((updated) => {
    client.setQueryData(['release-request', request.id], updated)
    showDialog(undefined)
    refresh()
  }, (error) => {
    if (error instanceof ApiError && error.code === 'VERSION_CONFLICT') {
      showDialog(undefined)
      setConflict(error)
    }
    refresh()
    refreshOnFreeze(error, client, request.project_id)
  })
  const emergency = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => handoffApi.revoke(id, reason),
    retry: false,
    onSuccess: () => { showDialog(undefined); refresh() },
    onError: refresh,
  })

  const target = approvals.find(({ id }) => id === revocation)

  return <>
    {conflict && <div className="panel space-y-2">
      <ErrorBanner error={conflict} />
      <p>Kiểm tra lại yêu cầu trước khi từ chối.</p>
      <button type="button" className="read-button" onClick={() => setConflict(undefined)}>Đã xem</button>
    </div>}
    {(assigned || approvalList.length > 0) && <section className={compact ? 'min-w-0 space-y-3' : 'panel space-y-3'} aria-label="Thao tác duyệt">
      {assigned && (!hideReject || showSign) && <div className={`flex flex-wrap gap-2 ${compact ? 'justify-end' : ''}`}>
        {!hideReject &&
        <button className="read-button border-destructive/25 text-destructive hover:bg-destructive/5" type="button" disabled={!!maintenance || !!conflict}
          onClick={() => showDialog({ kind: 'reject', id: request.id })}>Từ chối</button>}
        {showSign && sign && <Link className={compact ? 'read-button border-primary bg-primary text-white hover:bg-primary-hover' : 'read-button'} to={`/requests/${request.id}/sign`}>Xem và ký duyệt</Link>}
      </div>}
      <PaginatedItems label="thao tác lượt duyệt">{approvalList.map((item) => <div key={item.id} className="flex flex-wrap items-center gap-2">
        <code title={item.id} className="break-all text-sm">{compact ? item.id.slice(0, 8) : item.id}</code>
        {canCancelApproval(user, request, item) && <button className="read-button" type="button" disabled={!!maintenance || !!revocation}
          onClick={() => setRevocation(item.id)}>Hủy lượt duyệt</button>}
        {canEmergencyRevoke(user, item) && <button className="read-button" type="button" disabled={!!maintenance}
          onClick={() => { emergency.reset(); showDialog({ kind: 'emergency', id: item.id }) }}>Hủy duyệt khẩn cấp</button>}
      </div>)}</PaginatedItems>
    </section>}
    {target && <RevokeApproval key={target.id + ':' + request.revision} approval={target} request={request} user={user}
      onPolling={onPolling} onClose={() => setRevocation(undefined)} />}
    {reasonDialog?.kind === 'reject' && <ReasonDialog title="Từ chối yêu cầu" confirmLabel="Xác nhận từ chối"
      pending={reject.pending} disabled={!!maintenance || !canReject(user, request)} onClose={() => showDialog(undefined)}
      onSubmit={(reason) => reject.run(createJsonMutationIntent({ revision: request.revision, reason }),
        (intent) => handoffApi.reject(request.id, intent))}>
      <MutationFeedback {...reject} disabled={!!maintenance || !canReject(user, request)} />
    </ReasonDialog>}
    {reasonDialog?.kind === 'emergency' && <ReasonDialog title="Hủy duyệt khẩn cấp" confirmLabel="Xác nhận hủy duyệt"
      pending={emergency.isPending} disabled={!!maintenance || !approvals.some((item) => item.id === reasonDialog.id && canEmergencyRevoke(user, item))}
      onClose={() => showDialog(undefined)} onSubmit={(reason) => emergency.mutate({ id: reasonDialog.id, reason })}>
      <p className="text-sm text-muted-foreground">Lượt duyệt sẽ mất hiệu lực để chuẩn bị triển khai.</p>
      {emergency.error && <ErrorBanner error={emergency.error} />}
    </ReasonDialog>}
  </>
}
