import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { projectsApi } from '@/api/endpoints/phase-one'
import { useSession } from '@/auth/session-context'
import { EmptyState, EpochTime, QueryView } from '@/components/ReadUI'
import type { Job, Me, ReleaseRequest } from '@/types/phase-one'
import { CreateRequest } from './CreateRequest'

export function RollbackPicker({ projectId, projectName, user, jobs, requests }: {
  projectId: string; projectName: string; user: Me; jobs: Job[]; requests: ReleaseRequest[]
}) {
  const [selectedDevice, selectDevice] = useState('')
  const [selected, select] = useState('')
  const { maintenance } = useSession()
  const successful = jobs.filter((job) => job.status === 'SUCCEEDED')
  const deviceIds = [...new Set(successful.map((job) => job.device_id))].sort()
  const current = useQuery({
    queryKey: ['rollback-current-deployments', projectId, deviceIds],
    queryFn: async ({ signal }) => Promise.all(deviceIds.map(async (id) =>
      {
        const result = await projectsApi.deployments(id, signal)
        return result.jobs.find((job) => job.id === result.current_deployment_id)
      })),
  })

  return <section className="panel space-y-3" aria-labelledby="rollback-heading">
    <h2 id="rollback-heading" className="section-title">Chọn lượt triển khai để quay về</h2>
    <QueryView query={current}>{(currentJobs) => {
      const eligible = successful.filter((job) => currentJobs.some((currentJob) =>
        currentJob?.device_id === job.device_id && currentJob.id !== job.id
        && job.finished_at !== null && currentJob.finished_at !== null && job.finished_at < currentJob.finished_at))
      const eligibleDevices = [...new Set(eligible.map((item) => item.device_id))]
      const device = eligibleDevices.includes(selectedDevice) ? selectedDevice : eligibleDevices[0]
      const deviceHistory = eligible.filter((item) => item.device_id === device)
      const job = deviceHistory.find(({ id }) => id === selected)
      if (eligible.length === 0) return <EmptyState>Chưa có lượt triển khai cũ đủ điều kiện. Rollback chỉ dùng được sau khi thiết bị đã cài thành công ít nhất hai bản.</EmptyState>
      return <>
        {eligibleDevices.length > 1 && <label className="block max-w-xl space-y-1.5 text-sm font-medium">
          <span>Thiết bị trong lịch sử</span>
          <select className="read-select" value={device} onChange={(event) => {
            selectDevice(event.target.value)
            select('')
          }}>
            {eligibleDevices.map((id) => <option key={id} value={id}>{id}</option>)}
          </select>
        </label>}
        <label className="block max-w-xl space-y-1.5 text-sm font-medium">
          <span>Lượt triển khai cũ</span>
          <select className="read-select" disabled={!!maintenance} value={job?.id ?? ''} onChange={(event) => select(event.target.value)}>
            <option value="">Chọn lượt triển khai</option>
            {deviceHistory.map((item) => <option key={item.id} value={item.id}>
              Phiên bản {item.observed_version_code ?? '—'} · {item.id}
            </option>)}
          </select>
        </label>
        {job && <><p className="text-sm text-muted-foreground">Hoàn tất lúc <EpochTime seconds={job.finished_at} /></p>
          <CreateRequest key={job.id} projectId={projectId} projectName={projectName} user={user} rollbackTarget={job} rollbackBaseline={currentJobs.find((item) => item?.device_id === job.device_id)} rollbackEnvironment={requests.find((item) => item.id === job.request_id)?.environment_id} /></>}
      </>
    }}</QueryView>
  </section>
}
