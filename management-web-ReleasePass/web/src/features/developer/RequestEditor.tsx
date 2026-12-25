import { extendedApi } from '@/api/endpoints/phase-six'
import { refreshOnFreeze, useApprovalPolicy } from '@/features/extended/release-queries'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { ApiError } from '@/api/client'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { createJsonMutationIntent, type MutationIntent } from '@/api/idempotency'
import { useSession } from '@/auth/session-context'
import { HashText, ReadError } from '@/components/ReadUI'
import { features } from '@/config/features'
import { Button } from '@/components/ui/Button'
import { Check } from 'lucide-react'
import { ArtifactSummary } from './ArtifactSummary'
import type { Job, Me, ReleaseRequest } from '@/types/phase-one'
import { MutationFeedback } from './MutationFeedback'
import { useIdempotentMutation } from './useIdempotentMutation'
import { approverSchema, reasonSchema } from './validation'

const fields = ['artifact_id', 'environment_id', 'device_id', 'approver_id', 'approver_id_2', 'reason'] as const
const schema = z.object({
  artifact_id: z.string(),
  environment_id: z.string(),
  device_id: z.string(),
  approver_id: approverSchema,
  approver_id_2: z.string(),
  reason: reasonSchema,
})
type Fields = z.infer<typeof schema>

type Props = {
  projectId: string
  projectName: string
  user: Me
  initial?: ReleaseRequest
  artifactId?: string
  rollbackTarget?: Job
  rollbackBaseline?: Job
  rollbackEnvironment?: string
  action: (intent: MutationIntent) => Promise<ReleaseRequest>
  onSuccess: (result: ReleaseRequest) => void
  onConflict?: (error: ApiError) => void
  onCancel: () => void
  /** On its own page: the page header names the form, so it has no heading of its own. */
  bare?: boolean
}

export function RequestEditor({ projectId, projectName, user, initial, artifactId, rollbackTarget, rollbackBaseline, rollbackEnvironment, action, onSuccess, onConflict, onCancel, bare }: Props) {
  const id = useId()
  const client = useQueryClient()
  const rollback = rollbackTarget !== undefined
  const [step, setStep] = useState(0)
  const fixedTarget = rollback || initial?.action === 'ROLLBACK'
  const { maintenance } = useSession()
  const { register, watch, setValue, setError, trigger, handleSubmit, formState: { errors } } = useForm<Fields>({
    resolver: zodResolver(schema.superRefine((values, context) => {
      if (values.approver_id === user.id) context.addIssue({
        code: 'custom', path: ['approver_id'], message: 'Chọn người duyệt khác người tạo.',
      })
      if (!fixedTarget) for (const field of ['artifact_id', 'environment_id', 'device_id'] as const) {
        if (!values[field]) context.addIssue({ code: 'custom', path: [field], message: 'Chọn một mục.' })
      }
    })),
    defaultValues: {
      artifact_id: initial?.artifact_id ?? artifactId ?? '', environment_id: initial?.environment_id ?? '',
      device_id: initial?.device_id ?? '', approver_id: initial?.approver_ids?.[0] ?? initial?.approver_id ?? '', approver_id_2: initial?.approver_ids?.[1] ?? '', reason: initial?.reason ?? '',
    },
  })
  const environment = watch('environment_id')
  const policy = useApprovalPolicy(projectId)
  const required = features.dualApproval
    ? policy.data?.environments.find((entry) => entry.environment_id === (rollbackEnvironment ?? environment))?.required_approvals ?? 1
    : 1
  const artifacts = useQuery({
    queryKey: ['artifacts', projectId], queryFn: ({ signal }) => readApi.activeArtifacts(projectId, signal), enabled: !fixedTarget,
  })
  const environments = useQuery({
    queryKey: ['environments', projectId], queryFn: ({ signal }) => projectsApi.environments(projectId, signal), enabled: !fixedTarget,
  })
  const devices = useQuery({
    // A rollback keeps its device; the list is only read to show that device's name.
    queryKey: ['devices', rollbackEnvironment ?? environment], queryFn: ({ signal }) => projectsApi.devices(rollbackEnvironment ?? environment, signal),
    enabled: fixedTarget ? !!rollbackEnvironment : !!environment,
  })
  const members = useQuery({
    queryKey: ['project-members', projectId], queryFn: ({ signal }) => readApi.members(projectId, signal), enabled: features.members,
  })
  const mutation = useIdempotentMutation(onSuccess, (error) => {
    if (!(error instanceof ApiError)) return
    refreshOnFreeze(error, client, projectId)
    if (error.code === 'VERSION_CONFLICT') onConflict?.(error)
    if (error.status === 422) for (const issue of error.fieldErrors) {
      const field = fields.find((value) => value === issue.field)
      if (field) {
        setStep(field === 'artifact_id' ? 0 : field === 'reason' ? 2 : 1)
        setError(field, { message: issue.message })
      }
    }
  })
  const approvers = members.data?.filter((member) => member.id !== user.id && member.roles.includes('APPROVER')) ?? []
  const loadError = artifacts.error ?? environments.error ?? devices.error ?? members.error ?? policy.error
  const loading = (!fixedTarget && (artifacts.isPending || environments.isPending || (!!environment && devices.isPending)))
    || (features.members && members.isPending) || (features.dualApproval && policy.isPending)
  const disabled = mutation.pending || !!maintenance
  const rollbackArtifact = useQuery({
    queryKey: ['rollback-artifact', rollbackTarget?.request_id], enabled: !!rollbackTarget,
    queryFn: async ({ signal }) => {
      const request = await projectsApi.request(rollbackTarget!.request_id, signal)
      return readApi.artifact(request.artifact_id, signal)
    },
  })
  const artifact = rollback ? rollbackArtifact.data : artifacts.data?.find((item) => item.id === watch('artifact_id'))
  const availableDevices = devices.data ?? []
  const device = availableDevices.find((item) => item.id === watch('device_id'))
  const approverId = watch('approver_id')
  const secondId = watch('approver_id_2')

  async function next() {
    if (step === 0 && rollback && !artifact) return
    if (step === 0 && !fixedTarget && (!await trigger('artifact_id') || !artifact)) return
    if (step === 1) {
      if (!await trigger(fixedTarget ? ['approver_id'] : ['environment_id', 'device_id', 'approver_id'])) return
      if (!fixedTarget && !device) return
      if (required === 2 && (!approverSchema.safeParse(secondId).success || secondId === approverId || secondId === user.id)) {
        setError('approver_id_2', { message: 'Chọn người duyệt thứ hai khác người thứ nhất và người tạo.' })
        return
      }
    }
    setStep(step + 1)
  }

  function errorProps(field: keyof Fields) {
    return { id: id + field, 'aria-invalid': !!errors[field], 'aria-describedby': errors[field] ? id + field + '-error' : undefined }
  }
  function fieldError(field: keyof Fields) {
    return errors[field] && <p className="text-sm text-destructive" id={id + field + '-error'}>{errors[field]?.message}</p>
  }

  return <form className="panel space-y-5" aria-labelledby={id + 'heading'} noValidate onSubmit={(event) => void handleSubmit((values) => {
      if (disabled || loading || loadError || (!initial && step !== 2) || (!fixedTarget && (!artifact || !device))) return
      const { approver_id, approver_id_2, reason, ...target } = values
      if (required === 2 && (!approverSchema.safeParse(approver_id_2).success || approver_id_2 === approver_id || approver_id_2 === user.id)) {
        setError('approver_id_2', { message: 'Chọn người duyệt thứ hai khác người thứ nhất và người tạo.' }, { shouldFocus: true })
        return
      }
      const approver = required === 2 ? { approver_ids: [approver_id, approver_id_2] } : { approver_id }
      const body = rollback ? { target_deployment_id: rollbackTarget.id, ...approver, reason }
        : { ...target, ...approver, reason, project_id: projectId, ...(initial ? { revision: initial.revision } : {}) }
      const send = required === 2
        ? initial ? (intent: MutationIntent) => extendedApi.update(initial.id, intent)
          : rollback ? extendedApi.rollback : extendedApi.create
        : action
      mutation.run(createJsonMutationIntent(body), send)
  })(event)}>
    <h2 id={id + 'heading'} className={bare ? 'sr-only' : 'section-title'}>{rollback ? 'Tạo yêu cầu rollback' : initial ? 'Sửa bản nháp' : 'Tạo yêu cầu phát hành'}</h2>
    {!bare && <p className="text-sm text-muted-foreground">Dự án · {projectName}</p>}
    {!initial && <ol className="grid grid-cols-3 gap-2 border-b border-border pb-5">
      {['Chọn bản phát hành', 'Nơi triển khai & người duyệt', 'Kiểm tra'].map((label, index) =>
        <li key={label} aria-current={index === step ? 'step' : undefined} className="flex min-w-0 items-center gap-3">
          <span aria-hidden="true" className={`flex size-9 shrink-0 items-center justify-center rounded-full text-sm font-bold ${index < step
            ? 'bg-primary text-white' : index === step ? 'border-2 border-primary text-primary-hover' : 'border-2 border-border text-text-secondary'}`}>
            {index < step ? <Check size={18} /> : index + 1}</span>
          <span className={`min-w-0 text-sm ${index === step ? 'font-semibold' : 'text-text-secondary'}`}>{label}</span>
          {index < 2 && <span aria-hidden="true" className={`hidden h-0.5 flex-1 rounded sm:block ${index < step ? 'bg-primary' : 'bg-border'}`} />}
        </li>)}
    </ol>}
    {fixedTarget && <strong className="block text-lg">Quay lại phiên bản trước</strong>}
    {rollbackTarget && <p className="break-all text-sm">Thiết bị {availableDevices.find((item) => item.id === rollbackTarget.device_id)?.name ?? rollbackTarget.device_id} · Từ phiên bản {rollbackBaseline?.observed_version_code ?? '—'} về {rollbackTarget.observed_version_code ?? '—'}</p>}
    {fixedTarget && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">Rollback APK không rollback cơ sở dữ liệu.</p>}
    {(loadError || rollbackArtifact.error) && <ReadError error={(loadError ?? rollbackArtifact.error)!} />}
    <fieldset disabled={disabled} className="grid gap-4 sm:grid-cols-2">
      {step === 0 && rollback && artifact && <section className="space-y-2 text-sm">
        <p>{artifact.package_name} · {artifact.version_name || artifact.version_code}</p>
        <HashText hash={artifact.sha256} label="SHA-256 APK" />
      </section>}
      {(initial || step === 0) && !fixedTarget && <>
        <label className="space-y-1 text-sm font-medium" htmlFor={id + 'artifact_id'}>
          <span>Bản APK</span>
          <select className="read-select" value={watch('artifact_id')} {...errorProps('artifact_id')} {...register('artifact_id')}>
            <option value="">Chọn bản APK</option>
            {artifacts.data?.map((item) => <option key={item.id} value={item.id}>{item.package_name} · {item.version_name || item.version_code}</option>)}
          </select>
          {fieldError('artifact_id')}
        </label>
        {artifact && (initial
          ? <div className="min-w-0 text-sm"><HashText hash={artifact.sha256} label="SHA-256 APK" /></div>
          : <div className="sm:col-span-2"><ArtifactSummary item={artifact} /></div>)}
        {!initial && artifacts.data?.length === 0 && <p role="status" className="text-sm sm:col-span-2">Kho APK chưa có bản đang dùng. Tải APK lên trước.</p>}
      </>}
      {(initial || step === 1) && <>
      {!fixedTarget && <>
        <label className="space-y-1 text-sm font-medium" htmlFor={id + 'environment_id'}>
          <span>Môi trường</span>
          <select className="read-select" value={environment} {...errorProps('environment_id')} {...register('environment_id', {
            onChange: () => setValue('device_id', '', { shouldValidate: !!errors.device_id }),
          })}>
            <option value="">Chọn môi trường</option>
            {environments.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          {fieldError('environment_id')}
        </label>
        <label className="space-y-1 text-sm font-medium" htmlFor={id + 'device_id'}>
          <span>Thiết bị</span>
          <select className="read-select" disabled={!environment} value={watch('device_id')} {...errorProps('device_id')} {...register('device_id')}>
            <option value="">Chọn thiết bị</option>
            {availableDevices.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.serial}</option>)}
          </select>
          {fieldError('device_id')}
        </label>
        {(environments.data?.length === 0 || (environment && devices.isSuccess && availableDevices.length === 0)) &&
          <p role="status" className="sm:col-span-2">Chưa có thiết bị triển khai phù hợp. Liên hệ Admin để cấu hình đích.</p>}
      </>}
      <label className="space-y-1 text-sm font-medium" htmlFor={id + 'approver_id'}>
        <span>Người duyệt</span>
        {features.members
          ? <select className="read-select" value={watch('approver_id')} {...errorProps('approver_id')} {...register('approver_id')}>
            <option value="">Chọn người duyệt</option>
            {approvers.map((member) => <option key={member.id} value={member.id}>{member.display_name ?? member.username}</option>)}
          </select>
          : <><input className="read-select" {...errorProps('approver_id')} {...register('approver_id')} />
            <span className="block text-amber-900">Danh sách thành viên chưa được hỗ trợ. Nhập UUID của người có quyền duyệt.</span></>}
        {fieldError('approver_id')}
      </label>
      {required === 2 && <label className="space-y-1 text-sm font-medium" htmlFor={id + 'approver_id_2'}>
        <span>Người duyệt thứ hai</span>
        {features.members
          ? <select className="read-select" value={watch('approver_id_2')} {...errorProps('approver_id_2')} {...register('approver_id_2')}>
            <option value="">Chọn người duyệt thứ hai</option>
            {approvers.filter(({ id }) => id !== watch('approver_id')).map((member) =>
              <option key={member.id} value={member.id}>{member.display_name ?? member.username}</option>)}
          </select>
          : <input className="read-select" {...errorProps('approver_id_2')} {...register('approver_id_2')} />}
        {fieldError('approver_id_2')}
      </label>}
      </>}
      {(initial || step === 2) && <>
      {!initial && <dl className="grid gap-4 rounded-control border border-border bg-surface-subtle p-4 text-sm sm:col-span-2 sm:grid-cols-3 [&_dt]:text-text-secondary [&_dd]:mt-1 [&_dd]:break-words [&_dd]:font-semibold">
        {artifact && <div><dt className="font-medium">Bản phát hành</dt><dd>{artifact.package_name} · {artifact.version_name || artifact.version_code}</dd></div>}
        {!fixedTarget && <div><dt className="font-medium">Đích triển khai</dt><dd>{environments.data?.find((item) => item.id === environment)?.name} · {device?.name}</dd></div>}
        <div><dt className="font-medium">Người duyệt</dt><dd>{(required === 2 ? [approverId, secondId] : [approverId]).map((id) => {
          const member = approvers.find((item) => item.id === id)
          return member?.display_name ?? member?.username ?? id
        }).join(', ')}</dd></div>
      </dl>}
      <label className="grid gap-1.5 text-sm font-medium sm:col-span-2" htmlFor={id + 'reason'}>
        <span>Lý do</span>
        <textarea rows={4} placeholder="Ví dụ: sửa lỗi đăng nhập trên Android 14, cần đưa lên staging để QA kiểm tra." className="w-full rounded-control border border-control-border px-3 py-2"
          {...errorProps('reason')} {...register('reason')} />
        {fieldError('reason')}
      </label>
      </>}
    </fieldset>
    <MutationFeedback {...mutation} disabled={!!maintenance} />
    <div className="flex flex-wrap items-center gap-3 border-t border-border pt-4">
      <Button variant="ghost" onClick={onCancel} disabled={mutation.pending}>Hủy</Button>
      {mutation.pending && <p role="status">Đang xử lý…</p>}
      <div className="ml-auto flex flex-wrap gap-3">
        {!initial && step > 0 && <Button variant="secondary" disabled={disabled} onClick={() => setStep(step - 1)}>Quay lại</Button>}
        {!initial && step < 2 ? <Button key="next" disabled={disabled || loading || !!loadError || (rollback && !artifact)}
          onClick={() => void next()}>Tiếp tục</Button>
          : <Button key="save" type="submit" disabled={disabled || loading || !!loadError}>Lưu bản nháp</Button>}
      </div>
    </div>
  </form>
}
