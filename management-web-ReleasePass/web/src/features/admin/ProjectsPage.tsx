import { ValidatedForm } from '@/components/ValidatedForm'
import { useState } from 'react'
import { Folder, Plus, Search, X } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { adminApi } from '@/api/endpoints/admin'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { canManageEnvironment, hasSystemCapability } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { QueryView, ReadPage } from '@/components/ReadUI'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Button } from '@/components/ui/Button'
import { DataTable } from '@/components/ui/DataTable'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { Modal } from '@/components/ui/Modal'
import { PageHeader } from '@/components/ui/PageHeader'
import { Tabs } from '@/components/ui/Tabs'
import { ControlPage } from '@/features/extended/ControlPage'
import type { Me, Project } from '@/types/phase-one'
import { ApkPolicyEditor, ProjectEnvironment } from './EnvironmentsPage'
import { ReleaseMetricsPage } from '@/features/metrics/ReleaseMetricsPage'
import { AssignMembership, RemoveMembership } from './MembershipForm'
import { useAdminAction } from './useAdminAction'
import { ProjectOverview } from './ProjectOverview'

export function ProjectsPage({ user }: { user: Me }) {
  const { id } = useParams()
  const client = useQueryClient()
  const [creating, setCreating] = useState(false)
  const [query, setQuery] = useState('')
  const [notice, setNotice] = useState('')
  const projects = useQuery({ queryKey: ['projects'], queryFn: ({ signal }) => projectsApi.list(signal) })
  if (id) return <QueryView query={projects}>{(items) => {
    const project = items.find((item) => item.id === id)
    return project ? <ProjectDetail key={id} project={project} user={user} /> : <ReadPage title="Không tìm thấy dự án">
      <Link className="read-link" to="/admin/projects">Dự án</Link>
    </ReadPage>
  }}</QueryView>
  return <div className="space-y-6">
    <PageHeader title="Dự án" action={<Button onClick={() => setCreating(true)}><Plus size={18} aria-hidden="true" />Tạo dự án</Button>} />
    {notice && <InlineFeedback state="success">{notice}</InlineFeedback>}
    <section className="panel space-y-5 [&_tbody_td]:!p-0 [&_li]:!p-0 [&_li_dt]:sr-only">
      <SearchInput label="Tìm dự án" value={query} onChange={setQuery} />
      <QueryView query={projects}>{(items) => <DataTable label="Danh sách dự án" resetKey={query}
        rows={items.filter((item) => matches(item.name, query))} rowKey={(item) => item.id} emptyMessage="Không có dự án phù hợp."
        columns={[{ id: 'project', label: 'Tên dự án', render: (item) => <Link
          className="flex min-h-20 w-full items-center gap-4 rounded-control px-5 py-5 font-semibold text-primary-hover transition-colors hover:bg-primary-soft focus-visible:-outline-offset-4"
          to={`/admin/projects/${item.id}`}>
          <span className="flex size-11 shrink-0 items-center justify-center rounded-control bg-teal-50 text-teal-700"><Folder size={22} aria-hidden="true" /></span>
          <span className="min-w-0 break-words">{item.name}</span>
        </Link> }]} />}</QueryView>
    </section>
    {creating && <CreateProjectDialog onClose={() => setCreating(false)} onCreated={(project) => {
      setCreating(false)
      setNotice(`Đã tạo dự án ${project.name}.`)
      for (const key of ['projects', 'me', 'admin-audit', 'admin-overview']) void client.invalidateQueries({ queryKey: [key] })
    }} />}
  </div>
}

function CreateProjectDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (project: Project) => void }) {
  const { maintenance } = useSession()
  const mutation = useAdminAction()
  const [name, setName] = useState('')
  const close = () => { if (!mutation.pending) onClose() }
  return <Modal open onClose={close} title="Tạo dự án" headerAction={<Button variant="ghost" aria-label="Đóng" disabled={mutation.pending} onClick={close}><X size={20} aria-hidden="true" /></Button>}>
    <ValidatedForm error={mutation.error} aria-label="Tạo dự án" className="space-y-5" onSubmit={(event) => {
      event.preventDefault()
      if (maintenance || mutation.pending || !name.trim()) return
      void mutation.run(() => adminApi.createProject(name.trim()), onCreated)
    }}>
      <label className="block space-y-2">Tên dự án<input name="name" maxLength={128} data-initial-focus className="read-select" value={name} required
        disabled={mutation.pending || !!maintenance} onChange={(event) => setName(event.target.value)} /></label>
      {mutation.error != null && <ErrorBanner error={mutation.error} />}
      <div className="flex justify-end gap-3 border-t border-border pt-4">
        <Button variant="secondary" disabled={mutation.pending} onClick={close}>Hủy</Button>
        <Button type="submit" loading={mutation.pending} disabled={!!maintenance || !name.trim()}>Tạo dự án</Button>
      </div>
    </ValidatedForm>
  </Modal>
}

function ProjectDetail({ project, user }: { project: Project; user: Me }) {
  const [search, setSearch] = useSearchParams()
  const items = [
    { id: 'overview', label: 'Tổng quan', content: <ProjectOverview project={project} /> },
    { id: 'members', label: 'Thành viên', content: <ProjectRoles project={project} /> },
    { id: 'metrics', label: 'Chỉ số', content: <ReleaseMetricsPage projectId={project.id} /> },
    { id: 'apk', label: 'Chính sách APK', content: <ApkPolicyEditor project={project} /> },
    { id: 'release', label: 'Phát hành', content: hasSystemCapability(user, 'admin.release_control')
      ? <ControlPage projectId={project.id} /> : <p>Không có quyền quản trị phát hành.</p> },
    { id: 'devices', label: 'Thiết bị', content: canManageEnvironment(user)
      ? <ProjectEnvironment project={project} /> : <p>Không có quyền quản trị thiết bị.</p> },
  ]
  const active = items.find((item) => item.id === search.get('tab'))?.id ?? 'overview'
  return <div className="space-y-6">
    <nav aria-label="Đường dẫn dự án" className="flex min-w-0 items-center gap-2 text-sm text-text-secondary">
      <Link className="inline-flex min-h-11 shrink-0 items-center font-medium text-primary-hover hover:underline" to="/admin/projects">Dự án</Link>
      <span aria-hidden="true">/</span><span className="truncate">{project.name}</span>
    </nav>
    <PageHeader title={project.name} />
    <Tabs variant="underline" label="Cấu hình dự án" value={active} onChange={(tab) => setSearch({ tab })}
      items={items.map((item) => ({ ...item, content: item.id === active ? item.content : null }))} />
  </div>
}

async function activeAccounts(signal: AbortSignal) {
  const items = []
  for (let offset = 0; ; offset += 100) {
    signal.throwIfAborted()
    const batch = await adminApi.users(signal, new URLSearchParams({ active: 'true', limit: '100', offset: String(offset) }))
    items.push(...batch)
    if (batch.length < 100) return items
  }
}

function ProjectRoles({ project }: { project: Project }) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const [assigning, setAssigning] = useState(false)
  const [busy, setBusy] = useState(false)
  const [query, setQuery] = useState('')
  const [notice, setNotice] = useState('')
  const members = useQuery({ queryKey: ['project-members', project.id], queryFn: ({ signal }) => readApi.members(project.id, signal) })
  const users = useQuery({ queryKey: ['admin-users', 'active-all'], enabled: assigning, queryFn: ({ signal }) => activeAccounts(signal) })
  const close = () => { if (!busy) setAssigning(false) }
  const refresh = () => {
    for (const key of [['project-members', project.id], ['admin-user'], ['admin-users'], ['admin-overview'], ['me'], ['admin-audit']]) {
      void client.invalidateQueries({ queryKey: key })
    }
  }
  return <section className="panel space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="section-title">Thành viên</h2>
      <Button disabled={!!maintenance} onClick={() => { setBusy(false); setAssigning(true) }}><Plus size={18} aria-hidden="true" />Gán vai trò</Button>
    </div>
    <SearchInput label="Tìm tài khoản" value={query} onChange={setQuery} />
    {notice && <InlineFeedback state="success">{notice}</InlineFeedback>}
    <QueryView query={members}>{(items) => <div className="[&_th:nth-child(2)]:text-center [&_td:nth-child(2)]:text-center [&_th:last-child]:text-center [&_td:last-child]:text-center
      [&_li_dl]:grid [&_li_dl]:grid-cols-[minmax(0,1fr)_auto] [&_li_dl]:items-center [&_li_dl]:gap-3 [&_li_dl]:space-y-0 [&_li_dt]:sr-only
      [&_li_dl>div:first-child]:col-span-2 [&_li_dl>div:last-child>dd>div]:justify-end">
      <DataTable label="Danh sách thành viên" resetKey={query} rows={items.filter((member) => matches(member.username, query)).flatMap((member) =>
        member.roles.map((role) => ({ member, role })))} rowKey={({ member, role }) => member.id + role}
        emptyMessage={query ? 'Không tìm thấy tài khoản phù hợp.' : 'Dự án chưa có thành viên đang hoạt động.'} columns={[
          { id: 'account', label: 'Tài khoản', render: ({ member, role }) => <div className="flex min-w-0 items-center gap-3">
            <span aria-hidden="true" className={`flex size-10 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${role === 'APPROVER' ? 'bg-violet-50 text-violet-800' : 'bg-blue-50 text-blue-800'}`}>{member.username.slice(0, 2).toLocaleUpperCase('vi')}</span>
            <span className="min-w-0 break-words font-semibold">{member.username}</span>
          </div> },
          { id: 'role', label: 'Vai trò', render: ({ role }) => <span className={`inline-flex rounded-md px-2.5 py-1 text-xs font-semibold ${role === 'APPROVER' ? 'bg-violet-50 text-violet-800' : 'bg-blue-50 text-blue-800'}`}>{role === 'APPROVER' ? 'Approver' : 'Developer'}</span> },
          { id: 'actions', label: 'Thao tác', render: ({ member, role }) => <div className="flex justify-center"><RemoveMembership
            projectId={project.id} projectName={project.name} role={role} account={{ value: member.id, label: member.username }} onSaved={() => {
              setNotice(`Đã gỡ ${role === 'APPROVER' ? 'Approver' : 'Developer'} của ${member.username}.`); refresh()
            }} /></div> },
        ]} />
    </div>}</QueryView>
    {assigning && <Modal open onClose={close} title="Gán vai trò" headerAction={<Button variant="ghost" aria-label="Đóng" disabled={busy} onClick={close}><X size={20} aria-hidden="true" /></Button>}>
      <QueryView query={users}>{(items) => <AssignMembership project={{ value: project.id, label: project.name }}
        users={items.map((item) => ({ value: item.id, label: item.username }))} onClose={close} onBusy={setBusy} onSaved={(_, id, role) => {
          setBusy(false); setAssigning(false)
          setNotice(`Đã gán ${role === 'APPROVER' ? 'Approver' : 'Developer'} cho ${items.find((item) => item.id === id)?.username ?? id}.`)
          refresh()
        }} />}</QueryView>
    </Modal>}
  </section>
}

function matches(value: string, query: string) { return value.toLocaleLowerCase('vi').includes(query.trim().toLocaleLowerCase('vi')) }

function SearchInput({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return <label className="relative block w-full max-w-md"><span className="sr-only">{label}</span>
    <Search size={19} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-muted" />
    <input type="search" className="read-select !pl-10" placeholder={label} value={value} onChange={(event) => onChange(event.target.value)} />
  </label>
}
