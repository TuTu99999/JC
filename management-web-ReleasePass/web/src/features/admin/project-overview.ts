import type { DeviceDeployments } from '@/types/phase-one'
import type { History, Member } from '@/types/phase-two'

export function overviewHistory(history: History | undefined, projectId: string, members: Member[] = []) {
  const requests = new Map((history?.requests ?? []).filter((item) => item.project_id === projectId).map((item) => [item.id, item]))
  const jobs = (history?.deployments ?? []).filter((item) => requests.has(item.request_id))
  const latest = [...jobs].sort((a, b) => b.prepared_at - a.prepared_at || b.id.localeCompare(a.id))[0]
  const who = (id: string) => members.find((item) => item.id === id)?.username ?? 'Thành viên'
  const events = [
    ...[...requests.values()].map((item) => ({ id: `request:${item.id}`, at: item.created_at,
      text: `${who(item.requester_id)} tạo yêu cầu ${item.action === 'ROLLBACK' ? 'rollback' : 'phát hành'}` })),
    ...(history?.approvals ?? []).filter((item) => requests.has(item.request_id)).map((item) => ({ id: `approval:${item.id}`, at: item.issued_at,
      text: `${who(item.approver_id)} đã ký duyệt` })),
    ...jobs.map((item) => ({ id: `job:${item.id}`, at: item.finished_at ?? item.started_at ?? item.prepared_at,
      text: item.finished_at !== null ? item.status === 'SUCCEEDED' ? 'Triển khai thành công' : item.status === 'FAILED' ? 'Triển khai thất bại' : 'Kết thúc lượt triển khai'
        : item.started_at !== null ? 'Bắt đầu triển khai' : 'Chuẩn bị triển khai' })),
  ].sort((a, b) => b.at - a.at || a.id.localeCompare(b.id)).slice(0, 2)
  return { requests, latest, events, pending: [...requests.values()].filter((item) => ['PENDING_APPROVAL', 'PARTIALLY_APPROVED'].includes(item.status)).length }
}

export function currentJob(state: DeviceDeployments | undefined) {
  return state?.jobs.find((item) => item.id === state.current_deployment_id && item.status === 'SUCCEEDED')
}
