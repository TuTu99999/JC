import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ShieldCheck, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { developerApi } from '@/api/endpoints/developer'
import { createJsonMutationIntent } from '@/api/idempotency'
import { BridgeFrame } from '@/bridge/BridgeFrame'
import { ErrorBanner } from '@/components/ErrorBanner'
import type { ReleaseRequest } from '@/types/phase-one'

export function DeveloperSubmitDialog({ request, action, onClose }: {
  request: ReleaseRequest; action: 'submit' | 'resubmit'; onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const started = useRef(false)
  const client = useQueryClient()
  const [outcome, setOutcome] = useState<'completed' | 'failed' | 'unknown'>()
  const prepare = useMutation({ mutationFn: () => developerApi.prepareSubmission(request.id,
    createJsonMutationIntent({ revision: request.revision, action })), retry: false })
  const { mutate } = prepare
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
    if (!started.current) { started.current = true; mutate() }
  }, [mutate])
  function reconcile() {
    for (const queryKey of [
      ['release-request', request.id], ['release-requests', request.project_id],
      ['project-history', request.project_id], ['request-events', request.id],
    ]) void client.invalidateQueries({ queryKey })
  }
  async function verifyResult() {
    reconcile()
    try {
      const result = await client.fetchQuery({ queryKey: ['release-request', request.id],
        queryFn: () => developerApi.request(request.id), staleTime: 0 })
      setOutcome(result.developer_confirmation?.operation_id === prepare.data?.id
        && ['PENDING_APPROVAL', 'PARTIALLY_APPROVED', 'APPROVED'].includes(result.status) ? 'completed' : 'unknown')
    } catch { setOutcome('unknown') }
  }
  const content = prepare.data?.descriptor
  return <dialog ref={dialog} aria-labelledby="developer-submit-title" onClose={onClose}
    onCancel={reconcile} className="m-auto max-h-[90dvh] w-[min(38rem,calc(100%-2rem))] overflow-auto rounded-2xl border border-border bg-white p-6 shadow-xl backdrop:bg-slate-950/45">
    <div className="mb-5 flex items-start justify-between gap-3">
      <div className="flex items-center gap-3"><span className="rounded-xl bg-primary/10 p-3 text-primary"><ShieldCheck aria-hidden="true" size={23} /></span>
        <h2 id="developer-submit-title" className="text-xl font-semibold">Xác nhận gửi duyệt</h2></div>
      <button type="button" aria-label="Đóng" className="rounded-lg p-2 hover:bg-slate-100" onClick={() => { reconcile(); onClose() }}><X size={20} /></button>
    </div>
    {prepare.isPending && <p role="status">Đang chuẩn bị nội dung…</p>}
    {prepare.error && <ErrorBanner error={prepare.error} />}
    {content && <div className="mb-5 space-y-2 rounded-xl border border-border bg-slate-50 p-4 text-sm">
      <p className="break-all font-semibold">{String(content.package_name)} · {String(content.version_name)}</p>
      <p className="break-words text-muted">{String(content.reason)}</p>
      <p className="text-muted">Xác nhận bằng thẻ Developer. Approver sẽ ký duyệt riêng.</p>
    </div>}
    {prepare.data && !outcome && <BridgeFrame flow="submit-release" operationId={prepare.data.id} compact
      reconcile={reconcile} onStatus={(event) => {
        if (event.status === 'completed' || event.status === 'unknown') { setOutcome('unknown'); void verifyResult() }
        if (event.status === 'failed') { setOutcome('failed'); reconcile() }
      }} />}
    {outcome && <div role="status" className="space-y-4">
      <p>{outcome === 'completed' ? 'Đã ký xác nhận và gửi duyệt.' : outcome === 'unknown'
        ? 'Đang đối soát. Kiểm tra trạng thái yêu cầu trước khi thử lại.' : 'Chưa gửi duyệt. Kiểm tra thẻ và tải lại yêu cầu.'}</p>
      <button type="button" className="read-button" onClick={onClose}>Đóng</button>
    </div>}
  </dialog>
}
