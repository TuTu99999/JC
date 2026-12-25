import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, ChevronDown, ExternalLink, Github, RefreshCw, Settings, XCircle } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ciApi, type CiView } from '@/api/endpoints/ci'
import { ErrorBanner } from '@/components/ErrorBanner'
import { EpochTime } from '@/components/ReadUI'
import { Button } from '@/components/ui/Button'
import { Field } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { Pagination } from '@/components/ui/Pagination'
import { usePagination } from '@/lib/usePagination'

const dialogClass = '!inset-auto !left-1/2 !top-1/2 !m-0 w-[min(36rem,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 !p-6 sm:!p-8'

/** A Developer's view of the project's GitHub Actions link and the builds it brought in. */
export function GithubPanel({ projectId, userId }: { projectId: string; userId: string }) {
  const client = useQueryClient()
  const key = ['ci', projectId]
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => ciApi.get(projectId, signal) })
  const [settings, setSettings] = useState(false)
  const apply = (view: CiView) => {
    client.setQueryData(key, view)
    void client.invalidateQueries({ queryKey: ['artifacts', projectId] })
  }
  const sync = useMutation({ mutationFn: () => ciApi.sync(projectId), onSuccess: apply })
  const data = query.data
  const builds = (data?.builds ?? []).filter((row) => row.developer_id === userId || row.developer_id === null)
  const { page, setPage, visible } = usePagination(builds, projectId, 3)
  if (!data) return query.error ? <ErrorBanner error={query.error} /> : null
  const mine = data.identities.find((row) => row.user_id === userId)
  return <section className="panel space-y-4" aria-labelledby="github-builds">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0">
        <h2 id="github-builds" className="section-title flex items-center gap-2"><Github size={18} aria-hidden="true" />Bản build từ GitHub</h2>
        <p className="text-sm text-text-secondary">
          {data.repository ? <>Repo <a className="read-link" href={`https://github.com/${data.repository}`} target="_blank" rel="noreferrer">{data.repository}</a>
            {' · '}{mine ? <>bạn là <b>{mine.github_login}</b></> : 'chưa gắn tài khoản GitHub của bạn'}
            {data.last_sync_at && <> · đồng bộ <EpochTime seconds={data.last_sync_at} /></>}</>
            : 'Chưa kết nối repo GitHub.'}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => setSettings(true)}><Settings size={16} aria-hidden="true" />Cài đặt GitHub</Button>
        {data.repository && <Button loading={sync.isPending} loadingLabel="Đang đồng bộ…" onClick={() => sync.mutate()}>
          <RefreshCw size={16} aria-hidden="true" />Đồng bộ ngay</Button>}
      </div>
    </div>
    {data.last_error && <p role="alert" className="rounded-control bg-destructive/10 px-3 py-2 text-sm text-destructive">{data.last_error}</p>}
    {sync.error && <ErrorBanner error={sync.error} />}
    {data.repository && (builds.length === 0
      ? <p className="text-sm text-text-secondary">Chưa có bản build nào. Push code lên GitHub, CI chạy xong sẽ tự hiện ở đây.</p>
      : <details className="group space-y-3">
        <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
          <ChevronDown size={16} className="transition-transform group-open:rotate-180" aria-hidden="true" />
          Các lần build gần đây · {builds.length}
        </summary>
        <ul className="divide-y divide-border rounded-control border border-border" aria-label="Các lần build gần đây">
        {visible.map((build) => <li key={build.run_id} className="flex flex-wrap items-start gap-3 p-3 text-sm">
          {build.status === 'IMPORTED'
            ? <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-success" aria-label="Đã nhập" />
            : <XCircle size={18} className="mt-0.5 shrink-0 text-destructive" aria-label="Bị từ chối" />}
          <div className="min-w-0 flex-1">
            <p className="font-medium"><code>{build.commit_sha.slice(0, 7)}</code> {build.commit_message ?? ''}</p>
            <p className="text-text-secondary">{[build.branch, build.actor].filter(Boolean).join(' · ')} · <EpochTime seconds={build.built_at} /></p>
            {build.reason && <p className="text-destructive">{build.reason}</p>}
          </div>
          <a className="read-link inline-flex items-center gap-1" href={build.run_url} target="_blank" rel="noreferrer">
            Run #{build.run_number}<ExternalLink size={14} aria-hidden="true" /></a>
        </li>)}
      </ul>
      <Pagination label="Phân trang bản build" page={page} onPageChange={setPage} total={builds.length} pageSize={3} />
      </details>)}
    {settings && <SettingsDialog projectId={projectId} data={data} mine={mine?.github_login} onSaved={apply} onClose={() => setSettings(false)} />}
  </section>
}

function SettingsDialog({ projectId, data, mine, onSaved, onClose }: {
  projectId: string; data: CiView; mine?: string; onSaved: (view: CiView) => void; onClose: () => void
}) {
  const [repository, setRepository] = useState(data.repository ?? '')
  const [artifact, setArtifact] = useState(data.artifact_name ?? 'releasepass-apk')
  const [token, setToken] = useState('')
  const [login, setLogin] = useState(mine ?? '')
  const save = useMutation({
    mutationFn: async () => {
      let view = data
      const repoChanged = repository !== data.repository || artifact !== data.artifact_name || token
      if (repoChanged) view = await ciApi.connect(projectId, { repository: repository.trim(), artifact_name: artifact.trim(), ...(token ? { token } : {}) })
      if (login.trim() && login.trim().toLowerCase() !== mine) view = await ciApi.linkMe(projectId, login.trim())
      if (!login.trim() && mine) view = await ciApi.unlinkMe(projectId)
      return view
    },
    onSuccess: (view) => { onSaved(view); onClose() },
  })
  const disconnect = useMutation({
    mutationFn: async () => { await ciApi.disconnect(projectId); return ciApi.get(projectId) },
    onSuccess: (view) => { onSaved(view); onClose() },
  })
  function submit(event: FormEvent) { event.preventDefault(); save.mutate() }
  return <Modal open onClose={onClose} title="Cài đặt GitHub" className={dialogClass}>
    <form className="space-y-4" onSubmit={submit}>
      <Field label="Repo GitHub" description="Dạng chủ-sở-hữu/tên-repo, ví dụ TuTu99999/Smart-Card">
        {(props) => <input {...props} className="read-select" required value={repository} onChange={(event) => setRepository(event.target.value)} placeholder="owner/repo" />}
      </Field>
      <Field label="Tên artifact" description="Tên artifact mà workflow tải lên (actions/upload-artifact)">
        {(props) => <input {...props} className="read-select" required value={artifact} onChange={(event) => setArtifact(event.target.value)} />}
      </Field>
      <Field label="Token GitHub" description={data.repository ? 'Để trống nếu giữ token cũ. Chỉ cần quyền Actions: read.' : 'Fine-grained token, chỉ cần quyền Actions: read trên repo này.'}>
        {(props) => <input {...props} className="read-select" type="password" autoComplete="off" required={!data.repository}
          value={token} onChange={(event) => setToken(event.target.value)} />}
      </Field>
      <Field label="Tài khoản GitHub của bạn" description="Bản build do tài khoản này push sẽ vào Kho APK dưới tên bạn.">
        {(props) => <input {...props} className="read-select" value={login} onChange={(event) => setLogin(event.target.value)} placeholder="TuTu99999" />}
      </Field>
      {(save.error || disconnect.error) && <ErrorBanner error={save.error ?? disconnect.error} />}
      <div className="flex flex-wrap justify-between gap-3 border-t border-border pt-4">
        {data.repository ? <Button type="button" variant="ghost" loading={disconnect.isPending} loadingLabel="Đang ngắt…" onClick={() => disconnect.mutate()}>Ngắt repo</Button> : <span />}
        <div className="flex gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Hủy</Button>
          <Button type="submit" loading={save.isPending} loadingLabel="Đang lưu…">Lưu</Button>
        </div>
      </div>
    </form>
  </Modal>
}
