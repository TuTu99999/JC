import { Link, useOutletContext } from 'react-router-dom'
import { Folder, KeyRound } from 'lucide-react'
import { EmptyState, ReadPage, StatusBadge } from '@/components/ReadUI'
import { Pagination } from '@/components/ui/Pagination'
import { hasAnyProjectRole } from '@/auth/permissions'
import { usePagination } from '@/lib/usePagination'
import type { Workspace } from '@/components/WorkspaceLayout'

export function AccountPage() {
  const { user } = useOutletContext<Workspace>()
  const projects = user.projects.filter((item) => item.roles.length)
  const { visible, page, setPage } = usePagination(projects, user.id)
  const role = user.is_admin ? 'Quản trị viên' : hasAnyProjectRole(user, 'APPROVER')
    ? 'Người duyệt' : hasAnyProjectRole(user, 'DEVELOPER') ? 'Nhà phát triển' : 'Thành viên'
  return <div className="mx-auto w-full max-w-6xl">
    <ReadPage title="Tài khoản">
      <div className="grid items-start gap-5 lg:grid-cols-[20rem_minmax(0,1fr)]">
        <section className="panel min-w-0 space-y-6" aria-label="Thông tin đăng nhập">
          <div className="flex items-center gap-4">
            <div className="flex size-16 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xl font-semibold text-primary" aria-hidden="true">{user.username.slice(0, 2).toUpperCase()}</div>
            <div className="min-w-0 space-y-1">
              <h2 className="break-words text-xl font-semibold">{user.username}</h2>
              <p className="text-sm text-text-secondary">{role}</p>
              <StatusBadge status={user.active ? 'ACTIVE' : 'DISABLED'} />
            </div>
          </div>
          <div className="border-t border-border pt-5">
            <Link className="read-button flex w-full justify-center" to="/change-password"><KeyRound size={18} aria-hidden="true" />Đổi mật khẩu</Link>
          </div>
        </section>
        <section className="panel min-w-0 space-y-4" aria-label="Quyền truy cập của tôi">
          <div className="flex items-center gap-3 border-b border-border pb-4">
            <Folder size={21} className="shrink-0 text-primary" aria-hidden="true" />
            <h2 className="section-title">Dự án & vai trò</h2>
            <span className="rounded-md bg-primary-soft px-2 py-0.5 text-xs font-semibold text-primary">{projects.length}</span>
          </div>
          {projects.length ? <ul className="divide-y divide-border">
            {visible.map((item) => <li key={item.project_id} className="flex min-w-0 flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary"><Folder size={20} aria-hidden="true" /></span>
              <span className="min-w-0 flex-1 break-words text-sm font-semibold">{item.project_name}</span>
              <span className="flex flex-wrap gap-1.5">{item.roles.map((itemRole) => <span key={itemRole} className="rounded-full bg-primary-soft px-2.5 py-1 text-xs font-medium text-primary">{itemRole === 'DEVELOPER' ? 'Developer' : 'Approver'}</span>)}</span>
            </li>)}
          </ul> : <EmptyState>{user.is_admin ? 'Quản trị toàn hệ thống' : 'Chưa có dự án'}</EmptyState>}
          <Pagination label="Phân trang dự án của tôi" page={page} onPageChange={setPage} total={projects.length} />
        </section>
      </div>
    </ReadPage>
  </div>
}
