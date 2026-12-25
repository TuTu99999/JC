import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Check, CircleAlert, CircleCheck, Clock3, FileCheck2, LoaderCircle, X } from 'lucide-react'
import type { Ref } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { projectsApi } from '@/api/endpoints/phase-one'
import { extendedApi } from '@/api/endpoints/phase-six'
import { canPrepare } from '@/auth/permissions'
import { EpochTime } from '@/components/ReadUI'
import { ErrorDetails } from '@/components/ui/ErrorDetails'
import type { ApprovalGroup, Comparison } from '@/types/extended'
import type { Device, Me, ReleaseRequest } from '@/types/phase-one'
import type { ApprovalRecord } from '@/types/phase-two'
import { approvalPolling } from './approval-queries'
import { apkVersion } from './signing-labels'

export function SigningResult({ request, user, approval, group, groupError, device, comparison, blocked,
  readingResult, ownerNameFor, onRefresh, headingRef }: {
  request: ReleaseRequest; user: Me; approval?: ApprovalRecord; group?: ApprovalGroup; groupError: boolean
  device?: Device; comparison?: Comparison; blocked: string; readingResult: boolean
  ownerNameFor: (id: string) => string | undefined; onRefresh: () => void; headingRef?: Ref<HTMLHeadingElement>
}) {
  const rejected = request.status === 'REJECTED'
  const grouped = !!(request.approval_group_id || request.approver_ids?.length)
  const currentApproval = approval?.request_id === request.id && approval.revision === request.revision
    && approval.approver_id === user.id ? approval : undefined
  const currentGroup = !groupError && group && group.id === request.approval_group_id
    && group.request_id === request.id && group.revision === request.revision ? group : undefined
  const verification = useQuery({
    queryKey: ['verification', request.id, request.revision, currentApproval?.id, currentApproval?.status, currentGroup?.status],
    enabled: !!currentApproval && !rejected,
    queryFn: ({ signal }) => extendedApi.verification(request.id, signal), ...approvalPolling,
  })
  // A recorded approval is not proof that its signature was verified. Match the evidence
  // to this exact signer/round, including its signature and counter, before showing success.
  const result = verification.isSuccess && !verification.error ? verification.data : undefined
  const evidence = result?.evidence.find((item) => currentApproval
    && item.descriptor_hash === currentApproval.descriptor_hash
    && item.signature_hex === currentApproval.signature_hex && item.sign_counter === currentApproval.sign_counter
    && item.key_version === currentApproval.key_version && item.descriptor.key_version === currentApproval.key_version
    && item.descriptor.request_id === request.id && item.descriptor.revision === request.revision
    && item.descriptor.approver_user_id === user.id && item.descriptor.card_id === currentApproval.card_id)
  const signatureValid = !!evidence && result?.signature_valid.ok === true
  const effective = !!currentApproval && currentApproval.expires_at * 1000 > Date.now()
    && currentApproval.status === 'ISSUED' && currentApproval.effective && request.status === 'APPROVED' && !request.approval_round_invalidated
    && (!grouped || currentGroup?.status === 'APPROVED' && currentGroup.members.some((item) => item.approval_id === currentApproval.id))
    && canPrepare(user, request, grouped ? { status: 'ISSUED', effective: currentGroup?.effective === true } : currentApproval)
  const deployments = useQuery({
    queryKey: ['device-deployments', request.device_id],
    enabled: !rejected && signatureValid && effective && !blocked && !!result?.can_deploy,
    queryFn: ({ signal }) => projectsApi.deployments(request.device_id, signal), ...approvalPolling,
  })
  const deviceMatches = device?.id === request.device_id && device.environment_id === request.environment_id
  const available = deployments.isSuccess && !deployments.error
    && !deployments.data.jobs.some((job) => ['STARTED', 'UNKNOWN'].includes(job.status))
  const ready = !rejected && signatureValid && effective && !blocked && result?.can_deploy
    && deviceMatches && !!device?.runner_id && available

  const approvalStatus = currentApproval?.status
  const expired = approvalStatus === 'EXPIRED' || !!currentApproval && currentApproval.expires_at * 1000 <= Date.now()
  const checking = !rejected && (currentApproval ? verification.isPending : readingResult)
  const title = rejected ? 'Đã từ chối yêu cầu'
    : approvalStatus === 'REVOKED' ? 'Lượt duyệt đã bị hủy'
      : approvalStatus === 'CONSUMED' ? 'Lượt duyệt đã được sử dụng'
        : expired ? 'Lượt duyệt đã hết hạn'
          : approvalStatus === 'INVALIDATED' ? 'Lượt duyệt không còn hiệu lực'
            : signatureValid ? 'Ký duyệt thành công'
              : checking ? 'Đang kiểm tra kết quả ký' : 'Chưa xác thực được chữ ký'
  const tone = rejected || approvalStatus === 'REVOKED' ? 'bg-danger-soft text-danger'
    : signatureValid && approvalStatus === 'ISSUED' && !expired ? 'bg-success-soft text-success' : 'bg-warning-soft text-warning'
  const Icon = rejected ? X : checking ? LoaderCircle : signatureValid && approvalStatus === 'ISSUED' && !expired ? Check : CircleAlert
  const reason = rejected ? '' : blocked || (groupError ? 'Chưa đọc được vòng duyệt.'
    : verification.error ? 'Chưa kết nối được máy chủ để kiểm chứng.'
      : !currentApproval ? 'Chưa có kết quả ký được máy chủ xác nhận.'
        : checking ? 'Đang đối chiếu chữ ký với máy chủ.'
          : !signatureValid ? 'Chưa có bằng chứng chữ ký hợp lệ cho lượt ký này.'
            : !result?.descriptor_matches_request.ok ? 'Nội dung đã ký không khớp yêu cầu hiện tại.'
              : !result.artifact_hash_valid.ok ? 'Tệp APK không khớp bản đã ký.'
                : !result.quorum_met.ok ? 'Đang chờ những người duyệt còn lại.'
                  : !result.card_key_pin_valid.ok ? 'Thẻ, khóa ký, PIN hoặc quyền người duyệt không còn hiệu lực.'
                    : !result.approval_status.ok || expired || approvalStatus !== 'ISSUED' ? 'Lượt duyệt không còn hiệu lực hoặc đã được sử dụng.'
                      : !result.project_frozen.ok ? 'Dự án đang khóa phát hành.'
                        : !result.can_deploy ? 'Yêu cầu chưa đáp ứng chính sách phát hành.'
                          : !effective ? 'Chưa đủ quyền hoặc lượt duyệt để triển khai.'
                            : !deviceMatches || !device?.runner_id ? 'Thiết bị chưa sẵn sàng triển khai.'
                              : deployments.error ? 'Chưa kiểm tra được trạng thái thiết bị.'
                                : deployments.isPending ? 'Đang kiểm tra trạng thái thiết bị.'
                                  : !available ? 'Thiết bị đang có lượt triển khai cần hoàn tất.' : '')

  const proposed = comparison?.proposed
  const signedApk = evidence && proposed?.id === evidence.descriptor.artifact_id
    && proposed.sha256 === evidence.artifact_sha256 ? proposed : undefined
  const apk = rejected ? proposed : signedApk
  const packageName = apk?.package_name ?? evidence?.descriptor.package_name
  const version = apk ? apkVersion(apk) : evidence ? `#${evidence.descriptor.version_code}` : '—'
  const error = verification.error ?? deployments.error
  const search = new URLSearchParams({ project: request.project_id, environment: request.environment_id,
    device: request.device_id, approval: currentGroup?.id ?? currentApproval?.id ?? '' })

  return <section className="panel mx-auto w-full max-w-4xl space-y-6" aria-label="Kết quả ký" aria-busy={checking}>
    <header className="flex flex-col items-center gap-4 pt-3 text-center" role="status">
      <span className={`flex size-16 items-center justify-center rounded-full ${tone}`}>
        <Icon size={32} strokeWidth={2} aria-hidden="true" className={checking ? 'motion-safe:animate-spin' : ''} />
      </span>
      <h2 className="text-xl font-bold outline-none sm:text-2xl" tabIndex={-1} ref={headingRef}>{title}</h2>
      {!rejected && <div className="flex flex-wrap justify-center gap-2 text-sm font-medium">
        {signatureValid && <span className="inline-flex items-center gap-2 rounded-lg border border-success/20 bg-success-soft px-3 py-1.5 text-success"><CircleCheck size={16} aria-hidden="true" />Chữ ký hợp lệ</span>}
        <span className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 ${ready ? 'border-info/10 bg-info-soft text-info' : 'border-warning/10 bg-warning-soft text-warning'}`}>
          <Clock3 size={16} aria-hidden="true" />
          {ready ? 'Chờ triển khai' : checking ? 'Đang kiểm chứng' : 'Chưa đủ điều kiện triển khai'}
        </span>
      </div>}
      {packageName && <p className="max-w-full break-all font-mono text-sm text-muted-foreground">{packageName}</p>}
    </header>
    <dl className="grid gap-x-10 gap-y-5 border-t border-border pt-6 text-sm sm:grid-cols-2 [&>div]:grid [&>div]:grid-cols-[6rem_minmax(0,1fr)] [&>div]:gap-3">
      <div><dt className="text-muted-foreground">Phiên bản</dt><dd className="break-words font-semibold">{version}</dd></div>
      <div><dt className="text-muted-foreground">Thiết bị</dt><dd className="break-words font-semibold">{deviceMatches ? device.name : '—'}</dd></div>
      {!rejected && currentApproval && <>
        <div><dt className="text-muted-foreground">Người ký</dt><dd className="break-words font-semibold">{ownerNameFor(currentApproval.approver_id) ?? user.username}</dd></div>
        <div><dt className="text-muted-foreground">Ký lúc</dt><dd className="font-semibold"><EpochTime seconds={currentApproval.issued_at} /></dd></div>
      </>}
    </dl>
    {!rejected && currentGroup && <p className="text-center text-sm text-muted-foreground">{currentGroup.signed_count}/{currentGroup.required_count} người đã ký</p>}
    {reason && <p className="text-center text-sm text-muted-foreground">{reason}</p>}
    {error instanceof ApiError && <ErrorDetails code={error.code} correlationId={error.correlationId} />}
    <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-5">
      <Link className="read-button inline-flex items-center gap-2" to={`/requests/${request.id}${rejected ? '' : '/verification'}`}>
        <FileCheck2 size={17} aria-hidden="true" />{rejected ? 'Chi tiết yêu cầu' : 'Xem bằng chứng'}
      </Link>
      {ready ? <Link to={`/deployments?${search}`} className="read-button inline-flex items-center gap-2 bg-primary text-primary-foreground hover:bg-primary-hover">Chuẩn bị triển khai<ArrowRight size={17} aria-hidden="true" /></Link>
        : rejected ? <Link className="read-button bg-primary text-primary-foreground" to="/approvals/inbox">Về hàng chờ</Link>
          : <button className="read-button" type="button" disabled={readingResult || verification.isFetching || deployments.isFetching}
            onClick={() => { onRefresh(); void verification.refetch(); if (deployments.isEnabled) void deployments.refetch() }}>Đọc lại kết quả</button>}
    </footer>
  </section>
}
