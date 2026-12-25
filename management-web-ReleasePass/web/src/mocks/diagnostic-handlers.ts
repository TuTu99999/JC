// Test-only MSW fixtures. Production uses saved backend cases and the real worker.
import { http, HttpResponse } from 'msw'
import { canInvestigateDeployment, canReadInvestigation } from '@/auth/permissions'
import type { DiagnosticCase, DiagnosticContext, DiagnosticEvidence } from '@/api/endpoints/diagnostics'
import type { Me } from '@/types/phase-one'
import { activeCase } from '@/features/investigation/labels'
import { jobs, requests, devices, projects, mockArtifacts } from './seed'
import { authenticated, failure, invalidField, mutation, now, readableJson } from './http'

const cases = new Map<string, DiagnosticCase & { creator: string }>()
const sources = new Map<string, DiagnosticEvidence[]>()
function contextFor(id: string): DiagnosticContext | null {
  const job = jobs.find((j) => j.id === id)
  const request = requests.find((r) => r.id === job?.request_id)
  const artifact = mockArtifacts.find((a) => a.artifact.id === request?.artifact_id)?.artifact
  const device = devices.find((d) => d.id === job?.device_id)
  if (!job || !request || !artifact || !device) return null
  const previous = jobs.filter((j) => j.device_id === device.id && j.status === 'SUCCEEDED' && (j.finished_at ?? 0) < (job.finished_at ?? 0))
    .sort((a, b) => (b.finished_at ?? 0) - (a.finished_at ?? 0))[0]
  return { deployment_id: id, project_id: request.project_id, project_name: projects.find((p) => p.id === request.project_id)!.name,
    request_id: request.id, requester_id: request.requester_id, device_name: device.name, package_name: artifact.package_name,
    version_name: artifact.version_name, version_code: artifact.version_code, artifact_id: artifact.id,
    deployment_status: job.status, baseline_deployment_id: previous?.id ?? null, baseline_version: previous?.observed_version_code ?? null,
    is_current_deployment: !jobs.some((j) => j.device_id === device.id && j.status === 'SUCCEEDED' && (j.finished_at ?? 0) > (job.finished_at ?? 0)) }
}
function view(item: DiagnosticCase & { creator: string }, user: Me): DiagnosticCase {
  if (activeCase(item.status) && now() - item.created_at >= 2 && !item.description.includes('[pending]')) {
    item.status = item.description.includes('[missing]') ? 'PARTIAL' : 'COMPLETED'
    item.version++; item.updated_at = now()
    item.agents = (['APK_ENVIRONMENT', 'LOG_HISTORY', 'REVIEWER'] as const).map((role) => ({ role, status: 'COMPLETED', rounds: 2, input_tokens: 40, output_tokens: 30, error_code: null }))
    item.report = { summary: 'Có dấu hiệu lỗi tương thích API, cần xác minh.',
      facts: [{ text: 'APK đã được cài; log thử nghiệm ghi nhận NoSuchMethodError.', evidence_ids: [sources.get(item.id)![0].id] }],
      hypotheses: [], missing: item.status === 'PARTIAL' ? ['Chưa có đầy đủ log ứng dụng.'] : [], recommendations: ['Kiểm tra stack trace của bản build.'] }
  }
  const { creator, ...result } = item
  return { ...result, can_cancel: creator === user.id && activeCase(item.status), can_create: canInvestigateDeployment(user, item.context) }
}
function scoped(request: Request, id: string, resolve: (item: DiagnosticCase & { creator: string }, user: Me) => Response | Promise<Response>) {
  return authenticated(request, (user) => {
    const item = cases.get(id)
    if (!item) return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy điều tra.')
    if (!canReadInvestigation(user, item.context.project_id)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc điều tra.')
    return resolve(item, user)
  })
}
export const diagnosticHandlers = [
  http.get('/api/deployments/:id/diagnostic-cases', ({ request, params }) => authenticated(request, (user) => {
    const context = contextFor(String(params.id))
    if (!context) return failure(request, 404, 'NOT_FOUND', 'Không có triển khai.')
    if (!canReadInvestigation(user, context.project_id)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc dự án.')
    const rows = [...cases.values()].filter((c) => c.deployment_id === context.deployment_id).sort((a, b) => b.created_at - a.created_at).map((c) => view(c, user))
    const offset = Number(new URL(request.url).searchParams.get('offset') ?? 0)
    return HttpResponse.json({ items: rows.slice(offset, offset + 10), total: rows.length, context, provider_ready: true, can_create: canInvestigateDeployment(user, context) })
  })),
  http.post('/api/deployments/:id/diagnostic-cases', ({ request, params }) => authenticated(request, (user) => mutation(request, user, new URL(request.url).pathname, (bytes) => {
    const context = contextFor(String(params.id))
    if (!context) return failure(request, 404, 'NOT_FOUND', 'Không có triển khai.')
    if (!canInvestigateDeployment(user, context)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền mở điều tra.')
    const body = readableJson(bytes) as { description?: string } | null
    const description = body?.description?.trim() ?? ''
    if (description.length < 3 || description.length > 1000) return invalidField(request, 'description', 'Nhập từ 3 đến 1.000 ký tự.')
    const active = [...cases.values()].find((c) => c.deployment_id === context.deployment_id && activeCase(c.status))
    if (active) return HttpResponse.json(view(active, user))
    const id = crypto.randomUUID()
    const item = { id, deployment_id: context.deployment_id, creator: user.id, context, description, version: 1, created_at: now(), updated_at: now(), status: 'COLLECTING', context_changed: false, report: null, agents: [], error_code: null, can_create: true, can_cancel: true, provider_ready: true } satisfies DiagnosticCase & { creator: string }
    cases.set(id, item)
    sources.set(id, [{ id: crypto.randomUUID(), kind: 'RUNTIME_LOGS', label: 'Log ứng dụng', captured_at: now(), sha256: 'ab'.repeat(32), content: 'TEST FIXTURE: NoSuchMethodError at Login.' }])
    return HttpResponse.json(view(item, user), { status: 202 })
  }))),
  http.get('/api/diagnostic-cases/:id', ({ request, params }) => scoped(request, String(params.id), (item, user) => HttpResponse.json(view(item, user)))),
  http.get('/api/diagnostic-cases/:id/evidence', ({ request, params }) => scoped(request, String(params.id), (item) => {
    const offset = Number(new URL(request.url).searchParams.get('offset') ?? 0)
    const rows = sources.get(item.id) ?? []
    return HttpResponse.json({ items: rows.slice(offset, offset + 10), total: rows.length })
  })),
  http.get('/api/diagnostic-cases/:id/evidence/:source', ({ request, params }) => scoped(request, String(params.id), (item) => {
    const source = sources.get(item.id)?.find((s) => s.id === params.source)
    return source ? HttpResponse.json(source) : failure(request, 404, 'NOT_FOUND', 'Không có bằng chứng.')
  })),
  http.post('/api/diagnostic-cases/:id/cancel', ({ request, params }) => scoped(request, String(params.id), (item, user) => mutation(request, user, new URL(request.url).pathname, (bytes) => {
    if (item.creator !== user.id) return failure(request, 403, 'FORBIDDEN', 'Không có quyền hủy.')
    const payload = readableJson(bytes) as { expected_version?: number } | null
    if (!activeCase(item.status) || payload?.expected_version !== item.version) return failure(request, 409, 'VERSION_CONFLICT', 'Trạng thái đã thay đổi.')
    item.status = 'CANCELLED'; item.version++; item.updated_at = now()
    return HttpResponse.json(view(item, user))
  }))),
  http.get('/api/diagnostic-cases/:id/report', ({ request, params }) => scoped(request, String(params.id), (item) => {
    if (!item.report || String(item.version) !== new URL(request.url).searchParams.get('version')) return failure(request, 409, 'VERSION_CONFLICT', 'Báo cáo đã thay đổi.')
    return new HttpResponse('%PDF-1.4\n% MSW download fixture; real PDF rendering is tested against backend.\n%%EOF', { headers: { 'Content-Type': 'application/pdf', 'Cache-Control': 'no-store' } })
  })),
]
