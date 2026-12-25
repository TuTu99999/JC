import { ArrowLeft } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { ActivateCardPage } from '@/features/login/ActivateCardPage'
import { approvalPolling } from '@/features/handoff/approval-queries'
import { lazy, Suspense, type ComponentType } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, Navigate, Route, Routes, useLocation, useOutletContext, useParams, useSearchParams } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { projectsApi } from '@/api/endpoints/phase-one'
import { canManageUsers, canOpenSigning, canReadProject, hasAnyProjectRole, hasSystemCapability } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { useMe } from '@/auth/useMe'
import { ErrorBanner } from '@/components/ErrorBanner'
import { WorkspaceLayout, type Workspace } from '@/components/WorkspaceLayout'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { LoginPage } from '@/features/login/LoginPage'
import { PageState } from '@/components/ui/PageState'
import { LoadingSkeleton } from '@/components/ReadUI'
const DiagnosticsPage = lazy(() => import('@/features/admin/DiagnosticsPage').then((module) => ({ default: module.DiagnosticsPage })))
const ChangePasswordPage = lazy(() => import('@/features/login/ChangePasswordPage').then((module) => ({ default: module.ChangePasswordPage })))
const UsersPage = lazy(() => import('@/features/admin/UsersPage').then((module) => ({ default: module.UsersPage })))
const ProjectsPage = lazy(() => import('@/features/admin/ProjectsPage').then((module) => ({ default: module.ProjectsPage })))
const EnvironmentsPage = lazy(() => import('@/features/admin/EnvironmentsPage').then((module) => ({ default: module.EnvironmentsPage })))
const CardsPage = lazy(() => import('@/features/admin/CardsPage').then((module) => ({ default: module.CardsPage })))
const AuditPage = lazy(() => import('@/features/admin/AuditPage').then((module) => ({ default: module.AuditPage })))
const InboxPage = lazy(() => import('@/features/handoff/InboxPage').then((module) => ({ default: module.InboxPage })))
const SigningPage = lazy(() => import('@/features/handoff/SigningPage').then((module) => ({ default: module.SigningPage })))
const ArtifactsPage = lazy(() => import('@/features/read/ArtifactsPage').then((module) => ({ default: module.ArtifactsPage })))
const RequestsPage = lazy(() => import('@/features/read/RequestsPage').then((module) => ({ default: module.RequestsPage })))
const NewRequestPage = lazy(() => import('@/features/developer/NewRequestPage').then((module) => ({ default: module.NewRequestPage })))
const RequestPage = lazy(() => import('@/features/read/RequestPage').then((module) => ({ default: module.RequestPage })))
const DeploymentsPage = lazy(() => import('@/features/read/DeploymentsPage').then((module) => ({ default: module.DeploymentsPage })))
const HistoryPage = lazy(() => import('@/features/read/HistoryPage').then((module) => ({ default: module.HistoryPage })))
const ApproverHistoryPage = lazy(() => import('@/features/read/ApproverHistoryPage').then((module) => ({ default: module.ApproverHistoryPage })))
const DeploymentDetail = lazy(() => import('@/features/handoff/DeploymentActions').then((module) => ({ default: module.DeploymentDetail })))
const MyCardPage = lazy(() => import('@/features/read/MyCardPage').then((module) => ({ default: module.MyCardPage })))

const AccountPage = lazy(() => import('@/features/login/AccountPage').then((module) => ({ default: module.AccountPage })))
const InvestigationPage = lazy(() => import('@/features/investigation/InvestigationPage').then((module) => ({ default: module.InvestigationPage })))

const UiGallery = import.meta.env.DEV ? lazy(() => import('@/features/dev/UiGallery')) : null

function RequireSession() {
  const { signedIn, logout, restoring, restoreError, retryRestore } = useSession()
  const location = useLocation()
  const me = useMe()
  if (restoring) return <main className="p-6"><PageState state="loading" message="Đang khôi phục phiên…" /></main>
  if (restoreError) return <main className="mx-auto max-w-lg space-y-3 p-6">
    <ErrorBanner error={restoreError} />
    <button className="min-h-11 rounded-lg border border-border px-3" onClick={retryRestore}>Thử lại</button>
  </main>
  if (!signedIn) {
    const profileChange = ['/my-profile', '/my-card/profile'].includes(location.pathname)
      ? new URLSearchParams(location.search).get('change') : null
    return <Navigate to="/login" replace state={profileChange ? { profileChange } : undefined} />
  }
  if (me.isError && (!me.data || !(me.error instanceof ApiError) || me.error.code !== 'BACKEND_UNAVAILABLE')) return <main className="mx-auto max-w-lg space-y-3 p-6">
    <ErrorBanner error={me.error} />
    <button type="button" className="min-h-11 rounded-lg border border-border px-3" onClick={() => void logout()}>Đăng xuất</button>
  </main>
  if (!me.data) return <main className="p-6"><PageState state="loading" message="Đang tải tài khoản…" /></main>
  if (!me.data.active) return <Forbidden />
  if (me.data.card_activation_required) return <ActivateCardPage user={me.data} />
  return <WorkspaceLayout user={me.data} />
}

function Forbidden({ error }: { error?: ApiError } = {}) {
  return <PageState state="forbidden" action={<Link className="read-link" to="/dashboard">Về trang làm việc</Link>}>
    {error && <ErrorBanner error={error} />}
  </PageState>
}

function AdminLanding() {
  const { user } = useOutletContext<Workspace>()
  return canManageUsers(user) ? <section className="panel space-y-2">
    <h1 className="text-page font-bold">Quản trị</h1>
    <p className="text-muted-foreground">Chọn mục quản trị từ thanh điều hướng.</p>
  </section> : <Forbidden />
}

function ProjectPage({ page: Page }: { page: ComponentType<{ projectId: string; projectName?: string; user?: Workspace["user"] }> }) {
  const { id } = useParams()
  const { user, project } = useOutletContext<Workspace>()
  if (!id || !canReadProject(user, id)) return <Forbidden />
  return <Page key={id} projectId={id} projectName={project?.id === id ? project.name : id} user={user} />
}

function RequestRoute() {
  const { id, tab } = useParams()
  const { user, project } = useOutletContext<Workspace>()
  const signing = tab === 'sign'
  const request = useQuery({
    queryKey: ['release-request', id],
    queryFn: ({ signal }) => projectsApi.request(id ?? '', signal),
    enabled: !!id && (!tab || ['compare', 'verification', 'history', 'sign'].includes(tab)),
    ...(signing ? approvalPolling : {}),
  })
  if (tab !== undefined && tab !== 'compare' && tab !== 'verification' && tab !== 'history' && !signing) return <Navigate to={'/requests/' + id} replace />
  if ((request.data && !canReadProject(user, request.data.project_id))
    || (request.error instanceof ApiError && request.error.status === 403)) {
    return <Forbidden error={request.error instanceof ApiError ? request.error : undefined} />
  }
  if (request.error && (!request.data || !(request.error instanceof ApiError) || request.error.code !== 'BACKEND_UNAVAILABLE')) return <ErrorBanner error={request.error} />
  if (!request.data) return <LoadingSkeleton />
  const item = request.data
  const projectName = user.projects.find(({ project_id }) => project_id === item.project_id)?.project_name
    ?? (project?.id === item.project_id ? project.name : item.project_id)
  if (tab === 'sign') return canOpenSigning(user, item)
    ? <SigningPage key={item.id} request={item} user={user} projectName={projectName} /> : <Forbidden />
  return <RequestPage key={item.id} tab={tab} request={item} user={user} projectName={projectName} />
}

function InboxRoute() {
  const { user } = useOutletContext<Workspace>()
  return hasAnyProjectRole(user, 'APPROVER') ? <InboxPage user={user} /> : <Forbidden />
}

function DeploymentRoute() {
  const { project, user } = useOutletContext<Workspace>()
  const [search] = useSearchParams()
  return <DeploymentsPage key={search.toString()} project={project} user={user}
    initialEnvironment={search.get('environment') ?? ''} initialDevice={search.get('device') ?? ''} initialApproval={search.get('approval') ?? ''} initialStatus={search.get('status') ?? ''} />
}

function DeploymentDetailRoute() {
  const { id } = useParams()
  const { user } = useOutletContext<Workspace>()
  return id ? <div className="space-y-6">
    <Link className="inline-flex items-center gap-2 text-sm font-medium text-text-secondary hover:text-primary-hover" to="/deployments"><ArrowLeft size={18} aria-hidden="true" />Về danh sách triển khai</Link>
    <PageHeader title="Chi tiết triển khai" />
    <DeploymentDetail key={id} id={id} user={user} standalone />
  </div> : <Forbidden />
}

function InvestigationRoute() {
  const { id } = useParams()
  const { user } = useOutletContext<Workspace>()
  return id ? <InvestigationPage key={id} deploymentId={id} user={user} /> : <Forbidden />
}

function PersonalCardRoute({ page: Page }: { page: ComponentType<Workspace> }) {
  const context = useOutletContext<Workspace>()
  // Personal card pages belong to the user, not the selected project (ROLE_SPEC_3 §2 rows 15, 18, 19).
  return (hasAnyProjectRole(context.user, 'APPROVER') || (Page === MyCardPage || Page === ProfileRoute) && hasAnyProjectRole(context.user, 'DEVELOPER'))
    ? <Page {...context} /> : <Forbidden />
}

function ProfileRoute() {
  const { search } = useLocation()
  return <Navigate to={{ pathname: '/my-card/profile', search }} replace />
}

function ControlRoute() {
  const { id } = useParams()
  const { user } = useOutletContext<Workspace>()
  return id && hasSystemCapability(user, 'admin.release_control')
    ? <Navigate to={`/admin/projects/${id}?tab=release`} replace /> : <Forbidden />
}



function ApproverHistoryRoute() {
  const { user } = useOutletContext<Workspace>()
  return hasAnyProjectRole(user, 'APPROVER') ? <ApproverHistoryPage user={user} /> : <Forbidden />
}

function ProjectHistoryRoute() {
  const { user } = useOutletContext<Workspace>()
  const { id } = useParams()
  return id && user.projects.some((item) => item.project_id === id && item.roles.includes('APPROVER'))
    ? <Navigate to={'/history?' + new URLSearchParams({ project: id })} replace />
    : <ProjectPage page={HistoryPage} />
}

function AdminPage({ page: Page, action }: { page: ComponentType<Workspace>; action: Parameters<typeof hasSystemCapability>[1] }) {
  const context = useOutletContext<Workspace>()
  return hasSystemCapability(context.user, action) ? <Page {...context} /> : <Forbidden />
}

export function AppRoutes() {
  return <Routes>
    {UiGallery && <Route path="/dev/ui" element={<Suspense fallback={<PageState state="loading" />}><UiGallery /></Suspense>} />}
    <Route path="/login" element={<LoginPage />} />
    <Route element={<RequireSession />}>
      <Route index element={<Navigate to="/dashboard" replace />} />
      <Route path="/account" element={<AccountPage />} />
      <Route path="/change-password" element={<ChangePasswordPage />} />
      <Route path="/dashboard" element={<DashboardPage />} />
      <Route path="/projects/:id/artifacts" element={<ProjectPage page={ArtifactsPage} />} />
      <Route path="/projects/:id/requests" element={<ProjectPage page={RequestsPage} />} />
      <Route path="/projects/:id/requests/new" element={<ProjectPage page={NewRequestPage} />} />
      <Route path="/projects/:id/history" element={<ProjectHistoryRoute />} />
      <Route path="/history" element={<ApproverHistoryRoute />} />
      <Route path="/requests/:id/:tab?" element={<RequestRoute />} />
      <Route path="/approvals/inbox" element={<InboxRoute />} />
      <Route path="/deployments" element={<DeploymentRoute />} />
      <Route path="/deployments/:id" element={<DeploymentDetailRoute />} />
      <Route path="/deployments/:id/investigation" element={<InvestigationRoute />} />
      <Route path="/my-quota" element={<Navigate to="/my-card" replace />} />
      <Route path="/admin/quota-grants" element={<Navigate to="/admin/cards" replace />} />
      <Route path="/my-profile" element={<PersonalCardRoute page={ProfileRoute} />} />
      <Route path="/my-card" element={<PersonalCardRoute page={MyCardPage} />} />
      <Route path="/my-card/pin" element={<PersonalCardRoute page={MyCardPage} />} />
      <Route path="/my-card/forgot-pin" element={<PersonalCardRoute page={MyCardPage} />} />
      <Route path="/my-card/unlock" element={<PersonalCardRoute page={MyCardPage} />} />
      <Route path="/my-card/change-pin" element={<PersonalCardRoute page={MyCardPage} />} />
      <Route path="/my-receipts" element={<Navigate to="/my-card" replace />} />
      <Route path="/my-card/receipts" element={<Navigate to="/my-card" replace />} />
      <Route path="/my-card/profile" element={<PersonalCardRoute page={MyCardPage} />} />
      <Route path="/admin/projects/:id/release-control" element={<ControlRoute />} />
      <Route path="/admin/users" element={<AdminPage page={UsersPage} action="admin.users" />} />
      <Route path="/admin/users/:userId" element={<AdminPage page={UsersPage} action="admin.users" />} />
      <Route path="/admin/projects/:id" element={<AdminPage page={ProjectsPage} action="admin.projects" />} />
      <Route path="/admin/projects" element={<AdminPage page={ProjectsPage} action="admin.projects" />} />
      <Route path="/admin/environments" element={<AdminPage page={EnvironmentsPage} action="admin.environments" />} />
      <Route path="/admin/cards" element={<AdminPage page={CardsPage} action="admin.cards" />} />
      <Route path="/admin/cards/:cardId" element={<AdminPage page={CardsPage} action="admin.cards" />} />
      <Route path="/admin/diagnostics" element={<AdminPage page={DiagnosticsPage} action="admin.audit" />} />
      <Route path="/admin/audit" element={<AdminPage page={AuditPage} action="admin.audit" />} />
      <Route path="/403" element={<Forbidden />} />
      <Route path="/admin/*" element={<AdminLanding />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Route>
  </Routes>
}
