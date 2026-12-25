import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { handoffApi, type SigningChallenge } from '@/api/endpoints/handoff'
import { createJsonMutationIntent } from '@/api/idempotency'
import { canCancelApproval } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { EpochTime } from '@/components/ReadUI'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { useProjectMembers } from '@/features/read/useProjectMembers'
import type { Me, ReleaseRequest } from '@/types/phase-one'
import type { ApprovalRecord } from '@/types/phase-two'
import { ApprovalBridge } from './ApprovalBridge'
import { refreshApprovals } from './approval-queries'
import { ReasonDialog } from './ReasonDialog'

const consequence = 'Hủy lượt duyệt sẽ chặn việc dùng lượt duyệt này để triển khai và không gỡ APK đã cài.'

export function RevokeApproval({ request, user, approval, onClose, onPolling }: {
  request: ReleaseRequest; user: Me; approval: ApprovalRecord; onClose: () => void; onPolling?: (poll: boolean) => void
}) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const memberName = useProjectMembers(request.project_id)
  const [challenge, setChallenge] = useState<SigningChallenge>()
  const [notice, setNotice] = useState('')
  const [reconciling, setReconciling] = useState(false)
  const allowed = canCancelApproval(user, request, approval)
  const revoked = approval.status === 'REVOKED'
  const expires = challenge?.expires_at
  useEffect(() => {
    if (!expires || revoked) return
    const timer = window.setTimeout(() => {
      setChallenge(undefined)
      setNotice('Phiên ký hủy đã hết hạn. Hãy kiểm tra lại lượt duyệt.')
    }, Math.max(0, expires * 1000 - Date.now()))
    return () => window.clearTimeout(timer)
  }, [expires, revoked])
  useEffect(() => {
    if (!challenge) return
    onPolling?.(true)
    return () => onPolling?.(false)
  }, [challenge, onPolling])
  const create = useIdempotentMutation<SigningChallenge>((result) => {
    if (result.action !== 'REVOKE_APPROVAL' || result.request_id !== request.id || result.revision !== request.revision
      || result.card_id !== approval.card_id || result.descriptor?.challenge_id !== result.id
      || result.descriptor?.approver_user_id !== user.id || result.expires_at * 1000 <= Date.now()) {
      setNotice('Phiên ký hủy không còn hợp lệ. Hãy kiểm tra lại lượt duyệt.')
      return
    }
    setNotice('')
    setChallenge(result)
  }, () => void refreshApprovals(client, request))

  if (!challenge && !reconciling && allowed) return <ReasonDialog title="Hủy lượt duyệt" confirmLabel="Lấy phiên ký hủy"
    pending={create.pending} disabled={!!maintenance || create.canRetry} onClose={onClose}
    onSubmit={(reason) => create.run(createJsonMutationIntent({ reason, card_id: approval.card_id }),
      (intent) => handoffApi.revocationChallenge(approval.id, intent))}>
    <p className="text-sm">{consequence}</p>
    {notice && <p role="status">{notice}</p>}
    <MutationFeedback {...create} disabled={!!maintenance || !allowed} />
  </ReasonDialog>

  return <section className="panel space-y-3" aria-label="Ký hủy lượt duyệt">
    <h2 className="section-title">Ký hủy lượt duyệt</h2>
    <p className="text-sm">{consequence}</p>
    {challenge && allowed && !maintenance && !reconciling && <>
      <p className="text-sm">Hiệu lực đến <EpochTime seconds={challenge.expires_at} /></p>
      <ApprovalBridge challenge={challenge} ownerName={user.username} ownerNameFor={(id) => {
        const name = memberName(id)
        return name === id ? undefined : name
      }} onReconcile={() => {
        setReconciling(true)
        void refreshApprovals(client, request)
      }} />
    </>}
    {revoked ? <p role="status" className="font-semibold text-success">Đã hủy lượt duyệt</p>
      : reconciling ? <>
        <p role="status">Đang đối chiếu kết quả hủy với máy chủ.</p>
        <button className="read-button" type="button" onClick={() => void refreshApprovals(client, request)}>Đọc lại kết quả</button>
      </> : !allowed && <p role="status">Lượt duyệt hiện không thể hủy.</p>}
    {notice && <p role="status">{notice}</p>}
    <button className="read-button" type="button" onClick={onClose}>Đóng</button>
  </section>
}
