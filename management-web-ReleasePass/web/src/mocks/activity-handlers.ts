import { http, HttpResponse } from 'msw'
import type { Activity } from '@/api/endpoints/activity'
import type { Me } from '@/types/phase-one'
import { authenticated, failure, responseHeaders } from './http'
import { approvals, revocations, jobs, requests, projects, mockArtifacts } from './seed'

function rowsFor(user: Me): Activity[] {
  const allowed = new Set(user.memberships.filter((m) => m.role === 'APPROVER').map((m) => m.project_id))
  const event = (id: string, occurred_at: number, kind: Activity['kind'], action: string, status: Activity['status'],
    requestId: string | null, projectId: string | null): Activity => {
    const request = requests.find((r) => r.id === requestId)
    const artifact = mockArtifacts.find((a) => a.artifact.id === request?.artifact_id)?.artifact
    return { id, occurred_at, kind, action, status, project_id: projectId,
      project_name: projects.find((p) => p.id === projectId)?.name ?? null,
      request_id: requestId, request_reason: request?.reason ?? null,
      package_name: artifact?.package_name ?? null, version_name: artifact?.version_name ?? null,
      deployment_id: null, transaction: null }
  }
  const rows: Activity[] = []
  for (const request of requests.filter((r) => allowed.has(r.project_id))) {
    for (const approval of approvals.filter((a) => a.request_id === request.id)) {
      rows.push(event('approval:' + approval.id, approval.issued_at, 'SIGNING', 'APPROVED', approval.status, request.id, request.project_id))
      for (const revoke of revocations.filter((r) => r.approval_id === approval.id)) rows.push(event('revocation:' + revoke.id, revoke.created_at, 'SIGNING', 'REVOKED', 'REVOKED', request.id, request.project_id))
    }
    for (const job of jobs.filter((j) => j.request_id === request.id)) {
      for (const [stage, time] of [['PREPARED', job.prepared_at], ['STARTED', job.started_at], ['FINISHED', job.finished_at]] as const) {
        if (time === null) continue
        rows.push({ ...event(stage + ':' + job.id, time, 'DEPLOYMENT', stage + '_' + request.action, job.status, request.id, request.project_id), deployment_id: job.id })
      }
    }
  }

  return rows.sort((a, b) => b.occurred_at - a.occurred_at || b.id.localeCompare(a.id))
}

function filtered(request: Request, user: Me): Activity[] | Response {
  const allowed = user.memberships.filter((m) => m.role === 'APPROVER').map((m) => m.project_id)
  const p = new URL(request.url).searchParams
  const project = p.get('project_id'), kind = p.get('kind')
  if (!allowed.length || (project && !allowed.includes(project))) return failure(request, 403, 'FORBIDDEN', 'Không có quyền xem lịch sử này.')
  if (kind && !['SIGNING', 'DEPLOYMENT'].includes(kind)) return failure(request, 422, 'VALIDATION_ERROR', 'Loại hoạt động không hợp lệ.')
  return rowsFor(user).filter((r) => (!project || r.project_id === project) && (!kind || r.kind === kind)
    && (!p.has('from_time') || r.occurred_at >= Number(p.get('from_time')))
    && (!p.has('to_time') || r.occurred_at < Number(p.get('to_time'))))
}
export const activityHandlers = [
  http.get('/api/me/activity', ({ request }) => authenticated(request, (user) => {
    const rows = filtered(request, user)
    if (rows instanceof Response) return rows
    const params = new URL(request.url).searchParams
    const offset = Number(params.get('offset') ?? 0), limit = Number(params.get('limit') ?? 10)
    return HttpResponse.json({ items: rows.slice(offset, offset + limit), total: rows.length, offset, limit }, { headers: responseHeaders(request) })
  })),
  http.get('/api/me/activity.csv', ({ request }) => authenticated(request, (user) => {
    const rows = filtered(request, user)
    if (rows instanceof Response) return rows
    const cell = (value: unknown) => '"' + String(value ?? '').replace(/^[=+\-@]/, "'$&").replaceAll('"', '""') + '"'
    const fields = ['id', 'occurred_at', 'kind', 'action', 'status', 'project_name', 'request_id'] as const
    return new HttpResponse('\ufeff' + fields.join(',') + '\r\n' + rows.map((r) => fields.map((f) => cell(r[f])).join(',')).join('\r\n'), {
      headers: responseHeaders(request, { 'Content-Type': 'text/csv', 'Cache-Control': 'no-store' }),
    })
  })),
]
