import { Navigate, useOutletContext } from 'react-router-dom'
import { hasProjectRole } from '@/auth/permissions'
import { ReadPage } from '@/components/ReadUI'
import type { Workspace } from '@/components/WorkspaceLayout'
import { AdminDashboard } from './AdminDashboard'

export function DashboardPage() {
  const workspace = useOutletContext<Workspace>()
  const { user, project } = workspace
  if (user.is_admin) return <AdminDashboard />
  const scope = project && user.projects.some((item) => item.project_id === project.id && item.roles.length)
    ? project.id : user.projects.find((item) => item.roles.includes('APPROVER'))?.project_id
      ?? user.projects.find((item) => item.roles.includes('DEVELOPER'))?.project_id
  if (scope && hasProjectRole(user, scope, 'APPROVER')) return <Navigate to={`/approvals/inbox?project=${scope}`} replace />
  if (scope && hasProjectRole(user, scope, 'DEVELOPER')) return <Navigate to={`/projects/${scope}/requests`} replace />
  return <ReadPage title="Chưa được phân công"><p className="panel">Tài khoản chưa được gán vai trò dự án. Liên hệ Admin để được phân công.</p></ReadPage>
}
