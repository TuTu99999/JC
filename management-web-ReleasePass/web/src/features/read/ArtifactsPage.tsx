import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Upload, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { developerApi } from '@/api/endpoints/developer'
import { readApi } from '@/api/endpoints/phase-two'
import { createJsonMutationIntent } from '@/api/idempotency'
import { canArchiveArtifact, canCreateRequest, canUploadArtifact } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
import { DownloadButton } from '@/components/DownloadButton'
import { EmptyState, EpochTime, QueryView, ReadTable, StatusBadge } from '@/components/ReadUI'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { PageHeader } from '@/components/ui/PageHeader'
import { ArtifactSummary } from '@/features/developer/ArtifactSummary'
import { CiBadge } from '@/features/ci/BuildProvenance'
import { GithubPanel } from '@/features/ci/GithubPanel'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { UploadForm } from '@/features/developer/UploadForm'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { ReasonDialog } from '@/features/handoff/ReasonDialog'
import { formatBytes } from '@/lib/format'
import type { components } from '@/types/generated/api'
import type { Me } from '@/types/phase-one'
import { useProjectMembers } from './useProjectMembers'

// Centred on screen like the other dialogs; the default dialog margin pins it to the top.
const dialogClass = '!inset-auto !left-1/2 !top-1/2 !m-0 w-[min(40rem,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 !p-6 sm:!p-8'
type ArchiveArtifact = components['schemas']['ArtifactArchiveView']
import { PAGE_SIZE as pageSize } from '@/lib/pagination'
import { Pagination } from '@/components/ui/Pagination'

export function ArtifactsPage({ projectId, user }: { projectId: string; projectName?: string; user?: Me }) {
  const [search, setSearch] = useSearchParams()
  const [conflict, setConflict] = useState<ApiError>()
  const [upload, setUpload] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [offset, setOffset] = useState(0)
  const name = useProjectMembers(projectId)
  const archived = search.has('archived')
  const selected = search.get('artifact')
  const artifacts = useQuery({
    queryKey: ['artifacts', projectId, archived, offset, pageSize],
    queryFn: ({ signal }) => readApi.projectArtifacts(projectId, archived, offset, pageSize + 1, signal),
  })
  const detail = useQuery({
    queryKey: ['artifact', selected], enabled: !!selected,
    queryFn: ({ signal }) => readApi.artifact(selected!, signal),
  })
  function openArtifact(id: string | null) {
    const next = new URLSearchParams(search)
    if (id) next.set('artifact', id)
    else {
      next.delete('artifact')
      // Archived rows are only listed while an archived duplicate is open.
      if (next.has('archived')) { next.delete('archived'); setOffset(0) }
    }
    setSearch(next)
  }
  // A duplicate may be archived, so show archived rows while it is open.
  function toggleArchivedAndOpen(id: string) {
    const next = new URLSearchParams(search)
    next.set('archived', '1')
    next.set('artifact', id)
    setOffset(0)
    setSearch(next)
  }

  const canUpload = !!user && canUploadArtifact(user, projectId)

  return <div className="space-y-6">
    <PageHeader title="Kho APK" action={canUpload &&
      <Button onClick={() => setUpload(true)}><Upload size={20} aria-hidden="true" />Tải APK</Button>} />
    {upload && <Modal open onClose={() => { if (!uploading) setUpload(false) }} title="Tải APK" className={dialogClass}
      headerAction={<CloseButton disabled={uploading} onClick={() => setUpload(false)} />}>
      <UploadForm projectId={projectId} onBusy={setUploading} onClose={() => setUpload(false)}
        onOpenArtifact={(id) => { setUpload(false); toggleArchivedAndOpen(id) }} />
    </Modal>}
    {selected && !upload && <Modal open onClose={() => openArtifact(null)} title="Chi tiết APK" className={dialogClass}
      headerAction={<CloseButton onClick={() => openArtifact(null)} />}>
      <QueryView query={detail}>{(item) => item.project_id === projectId ? <div className="space-y-5">
        <ArtifactSummary item={item} uploader={name(item.uploaded_by)} />
        <div className="flex flex-wrap justify-end gap-3 border-t border-border pt-4">
          <DownloadButton fetchFile={() => readApi.downloadArtifact(item.id)} filename={item.id + '.apk'} label="Tải APK" />
          {user && canCreateRequest(user, projectId) && artifacts.data?.some((entry) => entry.id === item.id && entry.archived_at === null) &&
            <Link className="ui-button bg-primary text-white hover:bg-primary-hover" to={'/projects/' + projectId + '/requests/new?artifact=' + item.id}>Tạo yêu cầu từ APK này</Link>}
        </div>
      </div> : <EmptyState>APK không thuộc dự án này.</EmptyState>}</QueryView>
    </Modal>}
    {canUpload && user && <GithubPanel projectId={projectId} userId={user.id} />}
    {conflict && <div className="panel space-y-2">
      <ErrorBanner error={conflict} />
      <button type="button" className="read-button" disabled={artifacts.isFetching} onClick={() => setConflict(undefined)}>Đã xem</button>
    </div>}
    <section className="panel space-y-4">
      <QueryView query={artifacts}>{(items) => <>
        {items.length === 0 ? <EmptyState>Chưa có APK trên trang này.</EmptyState> :
          <ReadTable pagination={false} label="Danh sách APK" headings={['Phiên bản', 'Package', 'Dung lượng', 'Người tải', 'Thời gian', 'Trạng thái', 'Thao tác']}>
            {items.slice(0, pageSize).map((item) => <tr key={item.id}>
              <td><button type="button" className="read-link" onClick={() => openArtifact(item.id)}>{item.version_name || item.version_code}</button>
                <div className="font-mono text-muted-foreground">{item.version_code}</div><div className="mt-1"><CiBadge artifact={item} /></div></td>
              <td className="break-all">{item.package_name}</td>
              <td className="whitespace-nowrap">{formatBytes(item.size)}</td>
              <td className="break-words">{name(item.uploaded_by)}</td>
              <td><EpochTime seconds={item.created_at} /></td>
              <td><StatusBadge status={item.archived_at !== null ? 'ARCHIVED' : 'ACTIVE'} label={item.archived_at !== null ? 'Đã lưu trữ' : 'Đang dùng'} /></td>
              <td>{user && canArchiveArtifact(user, item) && <ArchiveAction item={item} blocked={!!conflict || artifacts.isRefetching} onConflict={setConflict} />}</td>
            </tr>)}
          </ReadTable>}
        <Pagination label="Trang APK" page={offset / pageSize} hasNext={items.length > pageSize}
          onPageChange={(page) => setOffset(page * pageSize)} busy={artifacts.isFetching} />
      </>}</QueryView>
    </section>
  </div>
}

function CloseButton({ onClick, disabled }: { onClick: () => void; disabled?: boolean }) {
  return <Button variant="ghost" className="-mr-2 shrink-0 !px-2" aria-label="Đóng" data-initial-focus disabled={disabled} onClick={onClick}>
    <X size={22} aria-hidden="true" /></Button>
}

function ArchiveAction({ item, blocked, onConflict }: { item: ArchiveArtifact; blocked: boolean; onConflict: (error: ApiError) => void }) {
  const [version, setVersion] = useState<number>()
  const client = useQueryClient()
  const { maintenance } = useSession()
  const archived = item.archived_at !== null
  const label = archived ? 'Khôi phục APK' : 'Lưu trữ APK'
  const refresh = () => client.invalidateQueries({ queryKey: ['artifacts', item.project_id] })
  const mutation = useIdempotentMutation<ArchiveArtifact>(() => {
    setVersion(undefined)
    void refresh()
  }, (error) => {
    if (error instanceof ApiError && error.code === 'VERSION_CONFLICT') {
      setVersion(undefined)
      onConflict(error)
      void refresh()
    }
  })

  return <>
    <button type="button" className="read-button" disabled={!!maintenance || blocked} onClick={() => setVersion(item.version)}>{label}</button>
    {version !== undefined && <ReasonDialog title={label} confirmLabel={label} pending={mutation.pending} disabled={!!maintenance}
      onClose={() => setVersion(undefined)} onSubmit={(reason) => mutation.run(
        createJsonMutationIntent({ reason, expected_version: version }),
        (intent) => developerApi.archive(item.id, archived, intent),
      )}>
      <MutationFeedback {...mutation} disabled={!!maintenance} />
    </ReasonDialog>}
  </>
}
