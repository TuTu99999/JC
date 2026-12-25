import { http, HttpResponse } from 'msw'
import { z } from 'zod'
import type { ReleaseControl } from '@/types/extended'
import type { Me } from '@/types/phase-one'
import { recordAudit } from './admin-handlers'
import { authenticated, canRead, failure, invalidFields, mutation, now, projectResponse, readableJson, responseHeaders } from './http'
import { controlFor, controls, groupFor, policies, policyFor, rounds } from './release-state'
import { approvals, jobs, projects, requests } from './seed'

const version = z.number().int().positive()
const policyInput = z.object({ expected_version: version,
  environments: z.array(z.object({ environment_id: z.uuid(), required_approvals: z.union([z.literal(1), z.literal(2)]) })),
})
const controlInput = z.object({ expected_version: version, reason: z.string().trim().min(1) })

function write<S extends z.ZodType>(request: Request, project: string, route: string, schema: S, apply: (body: z.output<S>, user: Me) => Response) {
  return authenticated(request, (user) => {
    if (!user.is_admin) return failure(request, 403, 'FORBIDDEN', 'Cần quyền quản trị.')
    if (!projects.some(({ id }) => id === project)) return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy dự án.')
    return mutation(request, user, route, (bytes) => {
      const input = schema.safeParse(readableJson(bytes))
      return input.success ? apply(input.data, user) : invalidFields(request, input.error)
    })
  })
}

function invalidateProject(project: string, reason: string, environmentIds?: string[]) {
  for (const item of requests.filter((request) => request.project_id === project && (!environmentIds || environmentIds.includes(request.environment_id)))) {
    const held = jobs.some((job) => job.request_id === item.id && ['STARTED', 'UNKNOWN'].includes(job.status))
    if (held) continue
    const issued = approvals.filter((approval) => approval.request_id === item.id && approval.revision === item.revision && approval.status === 'ISSUED')
    const round = rounds.get(item.id)
    if (round) round.invalidated = true
    if (issued.length || ['PENDING_APPROVAL', 'PARTIALLY_APPROVED'].includes(item.status)) item.approval_round_invalidated = true
    for (const approval of issued) Object.assign(approval, { status: 'INVALIDATED', effective: false, effective_reasons: [reason] })
    for (const job of jobs.filter((job) => job.request_id === item.id && job.status === 'PREPARED')) {
      Object.assign(job, { status: 'CANCELLED', finished_at: now(), reason })
    }
  }
}

function toggle(request: Request, project: string, frozen: boolean) {
  const action = frozen ? 'freeze' : 'unfreeze'
  return write(request, project, '/projects/:id/' + action, controlInput, (body, user) => {
    const current = controlFor(project)
    if (body.expected_version !== current.version) return failure(request, 409, 'VERSION_CONFLICT', 'Trạng thái khóa đã thay đổi.')
    if (current.frozen === frozen) return failure(request, 409, 'INVALID_STATE', 'Dự án đã ở trạng thái này.')
    const next: ReleaseControl = { ...current, frozen, version: current.version + 1,
      reason: body.reason, changed_at: now(), changed_by: user.id, changed_by_username: user.username }
    controls.set(project, next)
    if (frozen) invalidateProject(project, 'PROJECT_FROZEN')
    return HttpResponse.json(next, { headers: recordAudit(request, user, 'release.' + action, 'project', project, project, { reason: body.reason }) })
  })
}

export function freezeError(request: Request, project: string) {
  return controlFor(project).frozen ? failure(request, 409, 'PROJECT_FROZEN', 'Dự án đang khóa phát hành.') : null
}

export const controlHandlers = [
  http.get('/api/projects/:id/approval-policy', ({ request, params }) => projectResponse(request, String(params.id), () => policyFor(String(params.id)))),
  http.put('/api/projects/:id/approval-policy', ({ request, params }) => {
    const project = String(params.id)
    return write(request, project, '/projects/:id/approval-policy', policyInput, (body, user) => {
      const old = policyFor(project)
      if (body.expected_version !== old.policy_version) return failure(request, 409, 'VERSION_CONFLICT', 'Chính sách đã thay đổi.')
      const ids = body.environments.map((item) => item.environment_id)
      if (new Set(ids).size !== old.environments.length || ids.length !== old.environments.length
        || ids.some((id) => !old.environments.some((item) => item.environment_id === id))) {
        return failure(request, 422, 'VALIDATION_ERROR', 'Danh sách môi trường không hợp lệ.')
      }
      const changed = body.environments.filter((item) => old.environments.some((previous) =>
        previous.environment_id === item.environment_id && previous.required_approvals !== item.required_approvals))
      const next = { ...old, policy_version: old.policy_version + 1, environments: body.environments }
      policies.set(project, next)
      if (changed.length) invalidateProject(project, 'APPROVAL_GROUP_INVALID', changed.map(({ environment_id }) => environment_id))
      return HttpResponse.json(next, { headers: recordAudit(request, user, 'approval-policy.save', 'project', project, project, { environments: body.environments }) })
    })
  }),
  http.get('/api/projects/:id/release-control', ({ request, params }) => projectResponse(request, String(params.id), () => controlFor(String(params.id)))),
  http.post('/api/projects/:id/freeze', ({ request, params }) => toggle(request, String(params.id), true)),
  http.post('/api/projects/:id/unfreeze', ({ request, params }) => toggle(request, String(params.id), false)),
  http.get('/api/release-requests/:id/approval-group', ({ request, params }) => authenticated(request, (user) => {
    const item = requests.find(({ id }) => id === params.id)
    if (!item || !canRead(user, item.project_id)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc yêu cầu.')
    const group = groupFor(item)
    return group ? HttpResponse.json(group, { headers: responseHeaders(request) })
      : failure(request, 404, 'NOT_FOUND', 'Chưa có nhóm duyệt.')
  })),
]
