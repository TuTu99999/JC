import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Check, LockKeyhole } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { handoffApi, type SigningChallenge } from '@/api/endpoints/handoff'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { extendedApi } from '@/api/endpoints/phase-six'
import { createJsonMutationIntent } from '@/api/idempotency'
import { canSign } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { EpochTime, QueryView, ReadPage, StatusBadge } from '@/components/ReadUI'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { refreshOnFreeze, useReleaseControl } from '@/features/extended/release-queries'
import { actionLabels } from '@/features/read/request-labels'
import { useProjectMembers } from '@/features/read/useProjectMembers'
import type { ApprovalGroup, Comparison } from '@/types/extended'
import type { components } from '@/types/generated/api'
import type { Device, Me, ReleaseRequest } from '@/types/phase-one'
import type { ApprovalRecord } from '@/types/phase-two'
import { ApprovalActions } from './ApprovalActions'
import { ApprovalBridge } from './ApprovalBridge'
import { approvalPolling, refreshApprovals } from './approval-queries'
import { SigningComparison } from './SigningComparison'
import { SigningResult } from './SigningResult'
import { apkVersion } from './signing-labels'

export function SigningPage({ request, user }: { request: ReleaseRequest; user: Me; projectName: string }) {
  const comparison = useQuery({
    queryKey: ['comparison', request.id, request.revision, request.artifact_id, request.device_id],
    queryFn: ({ signal }) => extendedApi.comparison(request.id, signal),
    ...approvalPolling,
  })
  const approvals = useQuery({
    queryKey: ['request-approvals', request.id], queryFn: ({ signal }) => readApi.approvals(request.id, signal),
    ...approvalPolling,
  })
  const groupId = request.approval_group_id
  const group = useQuery({
    queryKey: ['approval-group', request.id], queryFn: ({ signal }) => extendedApi.group(request.id, signal),
    enabled: !!groupId, ...approvalPolling,
  })
  const devices = useQuery({
    queryKey: ['devices', request.environment_id], queryFn: ({ signal }) => projectsApi.devices(request.environment_id, signal),
    ...approvalPolling,
  })
  const environments = useQuery({
    queryKey: ['environments', request.project_id], queryFn: ({ signal }) => projectsApi.environments(request.project_id, signal),
  })
  const environmentName = environments.data?.find((item) => item.id === request.environment_id)?.name
  const name = useProjectMembers(request.project_id)
  const device = devices.isSuccess ? devices.data.find(({ id }) => id === request.device_id) : undefined
  const ownApproval = approvals.isSuccess ? approvals.data.find((item) =>
    item.approver_id === user.id && item.revision === request.revision) : undefined
  const currentGroup = group.isSuccess && group.data.id === groupId && group.data.revision === request.revision ? group.data : undefined
  const groupQuery = { data: currentGroup, error: group.error }
  const roundInvalid = currentGroup?.status === 'INVALIDATED'
  return <div className="mx-auto max-w-5xl space-y-5">
    <Link className="read-link inline-flex min-h-11 items-center gap-2 no-underline" to={`/requests/${request.id}`}>
      <ArrowLeft size={18} aria-hidden="true" />Chi tiết yêu cầu
    </Link>
    <ReadPage title="Xem và ký duyệt">
    <QueryView query={approvals}>{() =>
      <ReviewSession key={reviewIdentity(request, comparison.data)}
        request={request} user={user} comparison={comparison.isSuccess ? comparison.data : undefined}
        comparisonContent={<QueryView query={comparison}>{(data) => <SigningComparison comparison={data} requestId={request.id} />}</QueryView>}
        actions={(options = {}) => <ApprovalActions key={request.revision} {...options} request={request} user={user} approvals={approvals.data ?? []}
          showSign={false} roundInvalid={roundInvalid} compact />}
        environmentName={environmentName} device={device} approval={ownApproval} groupQuery={groupQuery} readingResult={approvals.isFetching || group.isFetching} ownerNameFor={(id) => {
          const label = name(id)
          return label === id ? undefined : label
        }} onRefreshComparison={() => void comparison.refetch()} />
    }</QueryView>
    </ReadPage>
  </div>
}

function reviewIdentity(request: ReleaseRequest, comparison?: Comparison) {
  return JSON.stringify([request.id, request.revision, request.artifact_id, request.device_id, request.environment_id,
    request.action, request.target_deployment_id, request.approval_group_id, request.policy_version,
    comparison?.comparison_version, comparison?.proposed.sha256, comparison?.baseline?.id, comparison?.baseline?.sha256, comparison?.base_deployment_id])
}

function ReviewSession({ request, user, comparison, comparisonContent, actions, environmentName, device, approval, groupQuery, readingResult, ownerNameFor, onRefreshComparison }: {
  request: ReleaseRequest; user: Me; comparison?: Comparison; comparisonContent: ReactNode; actions: (options?: { hideReject?: boolean; requestReject?: number }) => ReactNode; environmentName?: string; device?: Device; approval?: ApprovalRecord
  groupQuery: { data?: ApprovalGroup; error: Error | null }; readingResult: boolean; ownerNameFor: (id: string) => string | undefined
  onRefreshComparison: () => void
}) {
  const { maintenance } = useSession()
  const client = useQueryClient()
  const lockId = useId()
  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [acknowledged, acknowledge] = useState(false)
  const [challenge, setChallenge] = useState<SigningChallenge>()
  const [frameOpen, openFrame] = useState(false)
  const [reconciling, setReconciling] = useState(false)
  const [notice, setNotice] = useState('')
  const [pinAvailable, setPinAvailable] = useState(false)
  const [requestReject, setRequestReject] = useState(0)
  const control = useReleaseControl(request.project_id)
  const grouped = !!(request.approval_group_id || request.approver_ids?.length)
  const group = groupQuery.data
  const canReview = canSign(user, request) && !approval && group?.status !== 'INVALIDATED'
  const cards = useQuery({
    queryKey: ['signing-cards', user.id], queryFn: ({ signal }) => readApi.cards(signal), enabled: canReview,
  })
  const card = cards.isSuccess ? cards.data.find((item) => item.owner_id === user.id && item.status === 'ACTIVE') : undefined

  function reset(message: string) {
    setStep(1)
    setPinAvailable(false)
    acknowledge(false)
    setChallenge(undefined)
    openFrame(false)
    setReconciling(false)
    setNotice(message)
  }

  const create = useIdempotentMutation<SigningChallenge>((result) => {
    if (result.expires_at * 1000 <= Date.now()) {
      reset('Phiên ký đã hết hạn. Hãy xem lại APK.')
      return
    }
    const descriptor = result.descriptor
    if (!descriptor || !comparison || descriptor.challenge_id !== result.id || descriptor.request_id !== request.id
      || descriptor.revision !== request.revision || descriptor.action !== request.action
      || descriptor.artifact_id !== request.artifact_id || descriptor.device_id !== request.device_id
      || descriptor.environment_id !== request.environment_id || descriptor.project_id !== request.project_id
      || descriptor.artifact_sha256 !== comparison.proposed.sha256 || descriptor.comparison_version !== comparison.comparison_version
      || descriptor.version_code !== comparison.proposed.version_code || descriptor.package_name !== comparison.proposed.package_name
      || descriptor.certificate_sha256 !== comparison.proposed.certificate_sha256
      || descriptor.base_deployment_id !== comparison.base_deployment_id || descriptor.approver_user_id !== user.id
      || descriptor.card_id !== card?.id || (descriptor.approval_group_id ?? null) !== (request.approval_group_id ?? null)) {
      reset('Bản cần ký không khớp với APK đã xem. Hãy tải lại và kiểm tra APK.')
      onRefreshComparison()
      void refreshApprovals(client, request)
      return
    }
    setChallenge(result)
    setStep(2)
  }, (error) => {
    refreshOnFreeze(error, client, request.project_id)
    if (error instanceof ApiError && ['VERSION_CONFLICT', 'COMPARISON_STALE', 'APPROVAL_GROUP_INVALID'].includes(error.code)) {
      reset('Nội dung ký đã thay đổi. Hãy xem lại APK.')
      onRefreshComparison()
      void refreshApprovals(client, request)
    }
  })

  const recorded = approval && (!challenge || approval.descriptor_hash === challenge.descriptor_hash) ? approval : undefined
  const expiresAt = recorded ? undefined : challenge?.expires_at
  useEffect(() => {
    if (!expiresAt) return
    const expireIfNeeded = () => {
      if (Date.now() >= expiresAt * 1000) reset('Phiên ký đã hết hạn. Hãy xem lại APK.')
    }
    const timer = window.setTimeout(expireIfNeeded, Math.max(0, expiresAt * 1000 - Date.now()))
    document.addEventListener('visibilitychange', expireIfNeeded)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', expireIfNeeded)
    }
  }, [expiresAt])

  const blocked = maintenance ? 'Hệ thống đang bảo trì.' : control.error || !control.data
    ? 'Chưa xác định được trạng thái khóa phát hành.' : control.data.frozen ? 'Dự án đang khóa phát hành.'
      : !canReview ? 'Vòng duyệt hiện tại không mở cho chữ ký mới.'
        : grouped && !group ? 'Chưa tải được vòng duyệt.'
          : !comparison || comparison.proposed.id !== request.artifact_id ? 'Đang chờ bản so sánh APK hiện hành.'
            : !device ? 'Chưa xác định được thiết bị đích.'
              : !acknowledged ? 'Hãy xác nhận đã kiểm tra APK.'
                : !card ? 'Cần thẻ đang hoạt động của bạn.' : ''
  const lockReason = blocked || (create.pending ? 'Đang lấy bản cần ký.' : !challenge ? 'Chưa có bản cần ký.' : '')
  const resultPending = reconciling || !!approval

  const rejected = request.status === 'REJECTED'
  const currentStep = recorded || resultPending || rejected ? 4 : step
  const stepHeading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    stepHeading.current?.focus({ preventScroll: true })
    stepHeading.current?.scrollIntoView?.({ block: 'nearest' })
  }, [currentStep])
  const steps = ['Kiểm tra APK', 'Nội dung ký', 'PIN & ký', 'Kết quả']
  return <>
    <ol className="mx-auto flex w-full max-w-4xl py-3" aria-label="Các bước ký duyệt">
      {steps.map((label, index) => <li key={label} aria-current={currentStep === index + 1 ? 'step' : undefined}
        className="relative flex min-w-0 flex-1 flex-col items-center gap-2 text-center text-xs sm:text-sm">
        {index < steps.length - 1 && <span className={`absolute left-1/2 top-4 h-px w-full ${!rejected && currentStep > index + 1 ? 'bg-primary' : 'bg-border'}`} aria-hidden="true" />}
        <span className={`relative z-10 flex size-8 items-center justify-center rounded-full border text-sm ${currentStep === index + 1 || !rejected && currentStep > index + 1 ? 'border-primary bg-primary text-primary-foreground' : 'border-muted-foreground/40 bg-background text-muted-foreground'}`}>
          {!rejected && currentStep > index + 1 ? <Check size={16} aria-hidden="true" /> : index + 1}
        </span>
        <span className={`max-w-full rounded-full px-2 py-1 sm:px-4 ${currentStep === index + 1 ? 'bg-primary text-primary-foreground font-semibold' : 'text-muted-foreground'}`}>{label}</span>
      </li>)}
    </ol>
    {currentStep < 4 && <section className="panel mx-auto w-full max-w-4xl space-y-5" aria-label="Phiên ký">
      <div className="flex items-center justify-between gap-3">
        <h2 className="section-title inline-flex items-center gap-2 outline-none" tabIndex={-1} ref={stepHeading}>{step === 3 && <LockKeyhole size={22} className="text-primary" aria-hidden="true" />}{step === 1 ? 'Bản phát hành' : step === 3 ? 'Xác nhận bằng PIN' : steps[step - 1]}</h2>
        {step === 1 && <StatusBadge status={request.status} />}
      </div>
      {notice && <p role="status" className="text-warning">{notice}</p>}
      {step === 1 && <>
        {comparisonContent}
        <label className="flex min-h-11 items-center gap-2 border-t border-border pt-4 font-medium">
          <input type="checkbox" className="size-4 shrink-0 rounded accent-primary" checked={acknowledged} disabled={!canReview || !comparison || comparison.proposed.id !== request.artifact_id || create.pending}
            onChange={(event) => acknowledge(event.target.checked)} />
          Tôi đã kiểm tra APK
        </label>
        <MutationFeedback {...create} disabled={!!blocked} />
        {control.error && <QueryView query={control}>{() => null}</QueryView>}
        {cards.error && <QueryView query={cards}>{() => null}</QueryView>}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4" aria-label="Điều khiển bước ký">
          <Link className="read-button inline-flex items-center gap-2" to={`/requests/${request.id}`}>
            <ArrowLeft size={16} aria-hidden="true" />Quay lại
          </Link>
          <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
            {actions()}
          <button type="button" className="read-button inline-flex items-center gap-2 bg-primary text-primary-foreground enabled:hover:bg-primary-hover disabled:border-transparent disabled:bg-disabled-background disabled:text-disabled-text" disabled={!!blocked || create.pending || create.canRetry}
            aria-describedby={blocked && acknowledged ? lockId : undefined} onClick={() => {
              if (blocked || !comparison || !card) return
              setNotice('')
              const input: components['schemas']['ChallengeInput'] = {
                revision: request.revision, card_id: card.id, comparison_version: comparison.comparison_version, comparison_ack: true,
              }
              create.run(createJsonMutationIntent(input), (intent) => handoffApi.signingChallenge(request.id, grouped, intent))
            }}><span>{create.pending ? 'Đang lấy bản cần ký…' : 'Tiếp tục'}</span><ArrowRight size={16} aria-hidden="true" /></button>
          </div>
        </div>
        {blocked && acknowledged && <p id={lockId} role="status" className="text-sm text-muted-foreground">{blocked}</p>}
      </>}
      {step === 2 && challenge?.descriptor && <>
        <p className="break-all font-mono text-sm text-muted-foreground">{challenge.descriptor.package_name}</p>
        <dl className="divide-y divide-border text-sm">
          {[
            [['Thao tác', challenge.descriptor.action === 'REVOKE_APPROVAL' ? 'Hủy duyệt' : actionLabels[challenge.descriptor.action]], ['Phiên bản', comparison ? apkVersion(comparison.proposed) : `#${challenge.descriptor.version_code}`]],
            [['Môi trường', environmentName ?? '—'], ['Thiết bị', device?.name ?? '—']],
            [['Người duyệt', ownerNameFor(user.id) ?? user.username], ['Hiệu lực đến', <EpochTime key="expiry" seconds={challenge.expires_at} />]],
          ].map((row, index) => <div key={index} className="grid gap-4 py-4 sm:grid-cols-2 sm:gap-8">
            {row.map(([label, value]) => <div key={String(label)} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] items-start gap-3">
              <dt className="text-muted-foreground">{label}</dt><dd className="min-w-0 break-words font-semibold">{value}</dd>
            </div>)}
          </div>)}
        </dl>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4" aria-label="Điều khiển bước ký">
          <button type="button" className="read-button" onClick={() => reset('')}>Quay lại</button>
          <div className="ml-auto flex flex-wrap items-center justify-end gap-2">{actions()}
          <button type="button" className="read-button bg-primary text-primary-foreground enabled:hover:bg-primary-hover disabled:border-transparent disabled:bg-disabled-background disabled:text-disabled-text" disabled={!!lockReason}
            onClick={() => {
              if (challenge.expires_at * 1000 > Date.now()) { openFrame(true); setStep(3) }
              else reset('Phiên ký đã hết hạn. Hãy xem lại APK.')
            }}>Xác nhận và tiếp tục</button>
          </div>
        </div>
        {lockReason && <p role="status" className="text-sm text-muted-foreground">{lockReason}</p>}
      </>}
      {step === 3 && <>
        <p className="text-sm text-muted-foreground">Bản {comparison?.proposed.version_name || `#${challenge?.descriptor.version_code}`} · {device?.name}</p>
        {lockReason && <p role="status" className="text-sm text-muted-foreground">{lockReason}</p>}
        {challenge && frameOpen && !lockReason && <ApprovalBridge challenge={challenge} ownerName={ownerNameFor(user.id) ?? user.username} ownerNameFor={ownerNameFor}
          onAvailability={setPinAvailable} onBack={() => { openFrame(false); setPinAvailable(false); setStep(2) }} onReject={() => setRequestReject((value) => value + 1)}
          onReconcile={() => {
            setReconciling(true)
            void refreshApprovals(client, request)
          }} onStale={(code) => {
            reset(code === 'CHALLENGE_EXPIRED' ? 'Phiên ký đã hết hạn. Hãy xem lại APK.' : 'Nội dung ký đã thay đổi. Hãy xem lại APK.')
            onRefreshComparison()
            void refreshApprovals(client, request)
          }} />}
        <div className={pinAvailable ? '' : 'flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4'} aria-label="Điều khiển bước ký">
          {!pinAvailable && <button type="button" className="read-button" onClick={() => { openFrame(false); setStep(2) }}>Quay lại</button>}
          {actions({ hideReject: pinAvailable, requestReject })}
        </div>
      </>}
    </section>}
    {currentStep === 4 && <SigningResult request={request} user={user} approval={recorded} group={group}
      groupError={!!groupQuery.error} device={device} comparison={comparison} readingResult={readingResult}
      ownerNameFor={ownerNameFor} headingRef={stepHeading}
      blocked={maintenance ? 'Hệ thống đang bảo trì.' : control.error || !control.data
        ? 'Chưa xác định được trạng thái khóa phát hành.' : control.data.frozen ? 'Dự án đang khóa phát hành.' : ''}
      onRefresh={() => void refreshApprovals(client, request)} />}
  </>

}
