import { PaginatedItems } from '@/components/ui/Pagination'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FileSearch } from 'lucide-react'
import { useRef, useState } from 'react'
import { ApiError } from '@/api/client'
import { adminApi } from '@/api/endpoints/admin'
import { projectsApi } from '@/api/endpoints/phase-one'
import { canManageEnvironment } from '@/auth/permissions'
import { CopyField, EmptyState, EpochTime, QueryView, ReadPage, ReadTable, StatusBadge } from '@/components/ReadUI'
import { Modal } from '@/components/ui/Modal'
import { Button } from '@/components/ui/Button'
import { ErrorBanner } from '@/components/ErrorBanner'
import { apkFileError } from '@/features/developer/validation'
import type { ApkPolicy, Runner, RunnerToken } from '@/types/admin'
import type { Device, Me, Project } from '@/types/phase-one'
import { AdminForm, KeyedAdminForm } from './AdminForm'

export function EnvironmentsPage({ user, project }: { user: Me; project?: Project }) {
  if (!canManageEnvironment(user)) return null
  return <ReadPage title="Môi trường và runner">
    {project ? <ProjectEnvironment key={project.id} project={project} /> : <EmptyState>Chọn dự án để cấu hình môi trường.</EmptyState>}
    {project && <Runners key={project.id} />}
  </ReadPage>
}

export function ApkPolicyEditor({ project }: { project: Project }) {
  const client = useQueryClient()
  const [saved, setSaved] = useState('')
  const policy = useQuery({ queryKey: ['apk-policy', project.id], queryFn: ({ signal }) => adminApi.policy(project.id, signal) })
  const policyMissing = policy.error instanceof ApiError && policy.error.status === 404
  const picker = useRef<HTMLInputElement>(null)
  const [fileError, setFileError] = useState('')
  const inspect = useMutation({ mutationFn: (file: File) => adminApi.inspectPolicyApk(project.id, file).then((result) => ({ ...result, file: file.name })) })
  const filled = inspect.data
  function pick(file: File | undefined) {
    if (picker.current) picker.current.value = ''
    setSaved(''); inspect.reset()
    const error = apkFileError(file)
    setFileError(error ?? '')
    if (file && !error) inspect.mutate(file)
  }

  function savePolicy(form: FormData, previous?: ApkPolicy) {
    setSaved('')
    return adminApi.savePolicy(project.id, {
      package_name: String(form.get('package_name')).trim(),
      certificate_sha256: String(form.get('certificate_sha256')).trim().toLowerCase(),
      ...(previous ? { expected_version: previous.version } : {}),
    }).then((saved) => {
      client.setQueryData(['apk-policy', project.id], saved)
      inspect.reset()
      setSaved(`Đã lưu chính sách APK cho ${project.name}.`)
      void client.invalidateQueries({ queryKey: ['admin-audit'] })
    }).catch((error: unknown) => {
      if (error instanceof ApiError && error.code === 'VERSION_CONFLICT') {
        void client.invalidateQueries({ queryKey: ['apk-policy', project.id] })
      }
      throw error
    })
  }

  function policyEditor(previous?: ApkPolicy) {
    return <AdminForm key={`${previous?.version ?? 0}:${filled?.certificate_sha256 ?? ''}:${filled?.package_name ?? ''}`} title="Chính sách APK" submitLabel="Lưu chính sách"
      fields={[
        { name: 'package_name', label: 'Package name', value: filled?.package_name ?? previous?.package_name, maxLength: 255,
          pattern: '[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z][A-Za-z0-9_]*)+' },
        { name: 'certificate_sha256', label: 'SHA-256 chứng chỉ', value: filled?.certificate_sha256 ?? previous?.certificate_sha256,
          pattern: '[0-9a-fA-F]{64}', maxLength: 64, help: 'Nhập đúng 64 ký tự hex.' },
      ]} action={(form) => savePolicy(form, previous)} />
  }

  const current = policy.data
  return <div className="space-y-3">
    <div className="flex flex-wrap items-center gap-3">
      <input ref={picker} type="file" accept=".apk,application/vnd.android.package-archive" className="sr-only" tabIndex={-1}
        aria-label="Tệp APK để lấy chính sách" onChange={(event) => pick(event.target.files?.[0])} />
      <Button variant="secondary" loading={inspect.isPending} loadingLabel="Đang đọc APK…" onClick={() => picker.current?.click()}>
        <FileSearch size={18} aria-hidden="true" />Lấy từ APK</Button>
    </div>
    {fileError && <p role="alert" className="text-sm text-danger">{fileError}</p>}
    {inspect.error && (inspect.error instanceof ApiError && inspect.error.status === 422
      ? <p role="alert" className="text-sm text-danger">Không đọc được APK. Chọn APK hoàn chỉnh, đã ký bằng một chứng chỉ.</p>
      : <ErrorBanner error={inspect.error} />)}
    {filled && <div role="status" className="space-y-1 rounded-control border border-success/30 bg-success/5 p-3 text-sm">
      <p>Đã điền từ <span className="font-semibold break-all">{filled.file}</span> ({filled.version_name || filled.version_code}). Kiểm tra rồi bấm Lưu chính sách.</p>
      <p className="break-all text-text-secondary">Chứng chỉ ký: {filled.certificate_subject}</p>
      {filled.debug_certificate && <p className="font-semibold text-danger">Đây là APK debug: key debug khác nhau trên mỗi máy, APK do máy khác build sẽ bị từ chối. Nên dùng APK ký bằng keystore release dùng chung của đội.</p>}
      {current && (current.certificate_sha256 !== filled.certificate_sha256 || current.package_name !== filled.package_name) &&
        <p className="text-warning">Khác chính sách hiện tại: APK cũ trong kho sẽ không còn khớp, và thiết bị phải gỡ app cũ trước khi cài bản ký bằng chứng chỉ mới.</p>}
    </div>}
    {policyMissing ? policyEditor() : <QueryView query={policy}>{policyEditor}</QueryView>}
    {saved && <p role="status">{saved}</p>}
  </div>
}

export function ProjectEnvironment({ project }: { project: Project }) {
  const client = useQueryClient()
  const [selected, select] = useState('')
  const environments = useQuery({ queryKey: ['environments', project.id],
    queryFn: ({ signal }) => projectsApi.environments(project.id, signal) })
  return <section className="panel space-y-5">
    <h2 className="section-title">Môi trường và thiết bị</h2>
    <KeyedAdminForm title="Thêm môi trường" submitLabel="Thêm môi trường"
      fields={[{ name: 'name', label: 'Tên môi trường' }]}
      action={(intent) => adminApi.createEnvironment(project.id, intent)} onSaved={(item) => {
        select(item.id)
        void client.invalidateQueries({ queryKey: ['environments', project.id] })
        void client.invalidateQueries({ queryKey: ['admin-audit'] })
      }} />
    <QueryView query={environments}>{(items) => {
      if (!items.length) return <EmptyState>Dự án chưa có môi trường.</EmptyState>
      const current = items.find((item) => item.id === selected) ?? items[0]
      return <>
        <label className="block max-w-sm space-y-1.5 text-sm font-medium"><span>Môi trường quản trị</span>
          <select className="read-select" value={current.id} onChange={(event) => select(event.target.value)}>
            {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <Devices key={current.id} environmentId={current.id} projectId={project.id} />
      </>
    }}</QueryView>
  </section>
}

function Devices({ environmentId, projectId }: { environmentId: string; projectId: string }) {
  const client = useQueryClient()
  const devices = useQuery({ queryKey: ['devices', environmentId], queryFn: ({ signal }) => projectsApi.devices(environmentId, signal) })
  const runners = useQuery({ queryKey: ['runners'], queryFn: ({ signal }) => adminApi.runners(signal) })
  const runnerOptions = runners.data?.filter((item) => item.active).map((item) => ({ value: item.id, label: item.name }))

  function refresh() {
    void client.invalidateQueries({ queryKey: ['devices', environmentId] })
    void client.invalidateQueries({ queryKey: ['dashboard-jobs', projectId] })
    void client.invalidateQueries({ queryKey: ['admin-audit'] })
  }

  return <div className="space-y-4">
    <KeyedAdminForm title="Thêm thiết bị" submitLabel="Thêm thiết bị"
      fields={[
        { name: 'name', label: 'Tên thiết bị' },
        { name: 'serial', label: 'Serial', pattern: 'emulator-[0-9]+', help: 'Ví dụ emulator-5554.' },
      ]} action={(intent) => adminApi.createDevice(environmentId, intent)} onSaved={refresh} />
    <QueryView query={devices}>{(items) => items.length === 0 ? <EmptyState>Môi trường chưa có thiết bị.</EmptyState> :
      <PaginatedItems label="thiết bị">{items.map((device) => <DeviceBinding key={device.id} device={device} runnerOptions={runnerOptions} refresh={refresh}
        runner={runners.data?.find((item) => item.id === device.runner_id)} />)}</PaginatedItems>}
    </QueryView>
  </div>
}

function DeviceBinding({ device, runner, runnerOptions, refresh }: {
  device: Device; runner?: Runner; runnerOptions?: { value: string; label: string }[]; refresh: () => void
}) {
  return <div className="space-y-2">
    <p className="text-sm"><strong>{device.name}</strong> · <code>{device.serial}</code></p>
    <p className="break-all text-sm text-muted-foreground">{device.runner_id
      ? `Runner đang gán · ${runner?.name ?? device.runner_id}`
      : 'Chưa gán runner'}</p>
    {runnerOptions?.length ? <AdminForm title={`Gán runner cho ${device.name}`} submitLabel="Gán runner"
      fields={[{ name: 'runner_id', label: 'Runner', value: device.runner_id ?? '', options: runnerOptions,
        help: 'Chọn runner đang hoạt động.' }]}
      action={(form) => adminApi.bindRunner(device.id, String(form.get('runner_id')).trim())} onSaved={refresh} /> : <p className="text-sm text-muted-foreground">Cần runner đang hoạt động để gán thiết bị.</p>}
  </div>
}

function Runners() {
  const client = useQueryClient()
  const [credential, setCredential] = useState<{ token: string; runnerId: string }>()
  const runners = useQuery({ queryKey: ['runners'], queryFn: ({ signal }) => adminApi.runners(signal) })
  return <section className="panel space-y-4">
    <h2 className="section-title">Runner toàn hệ thống</h2>
    <KeyedAdminForm<RunnerToken> title="Đăng ký runner" submitLabel="Đăng ký runner"
      fields={[{ name: 'name', label: 'Tên runner' }]} action={adminApi.createRunner} onSaved={(item) => {
        setCredential({ token: item.token, runnerId: item.id })
        void client.invalidateQueries({ queryKey: ['runners'] })
        void client.invalidateQueries({ queryKey: ['admin-audit'] })
      }} />
    {credential && <RunnerCredential {...credential} onClose={() => setCredential(undefined)} />}
    <QueryView query={runners}>{(items) => items.length === 0 ? <EmptyState>Chưa có runner.</EmptyState> : (
      <ReadTable label="Danh sách runner" headings={['Tên', 'Mã runner', 'Trạng thái', 'Liên hệ gần nhất']}>
        {items.map((item) => <tr key={item.id}><td>{item.name}</td><td><code>{item.id}</code></td>
          <td><StatusBadge status={item.active ? 'ACTIVE' : 'DISABLED'} /></td><td><EpochTime seconds={item.last_seen_at} /></td></tr>)}
      </ReadTable>
    )}</QueryView>
  </section>
}

function RunnerCredential({ token, runnerId, onClose }: { token: string; runnerId: string; onClose: () => void }) {
  return <Modal open onClose={onClose} title="Token runner">
    <p className="text-sm text-amber-950">Token chỉ hiển thị lần này. Sao chép sang cấu hình an toàn trên máy runner trước khi đóng.</p>
    <p className="text-sm">Mã runner <code className="break-all">{runnerId}</code><CopyField value={runnerId} label="mã runner" /></p>
    <div className="flex flex-wrap items-center gap-2 rounded-lg bg-muted p-3">
      <code className="break-all">{token}</code><CopyField value={token} label="token runner" />
    </div>
    <Button data-initial-focus onClick={onClose}>Đóng</Button>
  </Modal>
}
