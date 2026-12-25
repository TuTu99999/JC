import { ValidatedForm } from '@/components/ValidatedForm'
import { CheckCircle2, FileArchive, UploadCloud, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { formatBytes } from '@/lib/format'
import { ApiError } from '@/api/client'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { readApi } from '@/api/endpoints/phase-two'
import { developerApi } from '@/api/endpoints/developer'
import { createMutationIntent } from '@/api/idempotency'
import { useSession } from '@/auth/session-context'
import { Button } from '@/components/ui/Button'
import type { Artifact } from '@/types/phase-two'
import { ArtifactSummary } from './ArtifactSummary'
import { MutationFeedback } from './MutationFeedback'
import { useIdempotentMutation } from './useIdempotentMutation'
import { apkFileError } from './validation'

export function UploadForm({ projectId, onClose, onOpenArtifact, onBusy }: {
  projectId: string; onClose: () => void; onOpenArtifact: (id: string) => void; onBusy?: (busy: boolean) => void
}) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File>()
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState<number>()
  const [validation, setValidation] = useState('')
  const [uploaded, setUploaded] = useState<Artifact>()
  const knownIds = useRef<Set<string>>()
  const [duplicateId, setDuplicateId] = useState<string>()
  const mutation = useIdempotentMutation<Artifact>((item) => {
    if (knownIds.current?.has(item.id)) setDuplicateId(item.id)
    else setUploaded(item)
    void client.invalidateQueries({ queryKey: ['artifacts', projectId] })
  }, (error) => {
    if (!(error instanceof ApiError) || !['APK_DUPLICATE', 'ARTIFACT_DUPLICATE'].includes(error.code)) return
    const details = error.details
    if (details && typeof details === 'object' && 'artifact_id' in details && typeof details.artifact_id === 'string') {
      setDuplicateId(details.artifact_id)
    }
  })
  const locked = mutation.pending || !!maintenance
  useEffect(() => { onBusy?.(mutation.pending) }, [mutation.pending, onBusy])

  function choose(next: File | undefined) {
    setFile(next)
    setUploaded(undefined)
    setDuplicateId(undefined)
    setValidation(next ? apkFileError(next) : '')
  }
  function reset() {
    choose(undefined)
    if (input.current) input.current.value = ''
  }

  if (uploaded) return <div className="space-y-5">
    <p role="status" className="flex items-center gap-3 rounded-control bg-success/10 p-3 font-medium text-success">
      <CheckCircle2 size={22} aria-hidden="true" className="shrink-0" />Đã nhận {uploaded.package_name} · {uploaded.version_name}.
    </p>
    <ArtifactSummary item={uploaded} />
    <div className="flex flex-wrap justify-end gap-3 border-t border-border pt-4">
      <Button variant="secondary" onClick={reset}>Tải APK khác</Button>
      <Button variant="secondary" onClick={onClose}>Xong</Button>
      <Link className="ui-button bg-primary text-white hover:bg-primary-hover" to={`/projects/${projectId}/requests/new?artifact=${uploaded.id}`}>Tạo yêu cầu từ APK này</Link>
    </div>
  </div>

  return <ValidatedForm error={mutation.error} aria-label="Tải APK lên" className="space-y-5" onSubmit={(event) => {
    event.preventDefault()
    const error = apkFileError(file)
    setValidation(error)
    if (error || !file || locked) return
    setDuplicateId(undefined)
    knownIds.current = undefined
    mutation.run(createMutationIntent(file, 'application/octet-stream'), async (intent) => {
      setProgress(undefined)
      if (!knownIds.current) {
        const existing = await readApi.artifacts(projectId, new AbortController().signal)
        knownIds.current = new Set(existing.map((item) => item.id))
      }
      return developerApi.upload(projectId, intent, setProgress)
    })
  }}>
    <div className="space-y-2">
      <label htmlFor="apk-file" className="block text-sm font-medium">Tệp APK</label>
      <input ref={input} id="apk-file" type="file" accept=".apk,application/vnd.android.package-archive" disabled={locked}
        aria-invalid={!!validation} aria-describedby={validation ? 'apk-error' : 'apk-limit'} className="sr-only"
        onChange={(event) => choose(event.target.files?.[0])} />
      <div className={`flex flex-col items-center gap-3 rounded-control border-2 border-dashed p-6 text-center transition-colors ${
        validation ? 'border-danger bg-danger/5' : dragging ? 'border-primary bg-primary/5' : 'border-border bg-surface-subtle'}`}
        onDragOver={(event) => { event.preventDefault(); if (!locked) setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => { event.preventDefault(); setDragging(false); if (!locked) choose(event.dataTransfer.files[0]) }}>
        <UploadCloud size={36} aria-hidden="true" className="text-primary" />
        <p className="font-medium">Kéo thả tệp APK vào đây</p>
        <Button variant="secondary" disabled={locked} onClick={() => input.current?.click()}>Chọn tệp</Button>
        <p id="apk-limit" className="text-sm text-text-secondary">Tệp .apk · tối đa 100 MiB</p>
      </div>
      {file && <div className="flex items-center gap-3 rounded-control border border-border p-3">
        <FileArchive size={22} aria-hidden="true" className="shrink-0 text-text-secondary" />
        <p className="min-w-0 flex-1 break-all text-sm"><span className="font-medium">{file.name}</span> · {formatBytes(file.size)}</p>
        <Button variant="ghost" className="!px-2" aria-label="Bỏ chọn tệp" disabled={locked} onClick={reset}><X size={18} aria-hidden="true" /></Button>
      </div>}
      {validation && <p id="apk-error" className="text-sm text-danger">{validation}</p>}
    </div>
    {mutation.pending && (progress === undefined ? <p role="status">Đang tải…</p> : <div>
      <label htmlFor="apk-progress" className="block text-sm">Tiến trình tải lên · {progress}%</label>
      <progress id="apk-progress" className="mt-2 w-full accent-primary" value={progress} max={100} />
    </div>)}
    <MutationFeedback {...mutation} disabled={!!maintenance} />
    {mutation.error instanceof ApiError && mutation.error.code === 'VALIDATION_ERROR' && mutation.error.message === 'Invalid single-signer APK.' &&
      <p className="text-sm text-danger">APK không hợp lệ. Kiểm tra chữ ký và dùng lại APK nguyên vẹn từ bản build.</p>}
    {duplicateId && <p role="status" className="flex flex-wrap items-center gap-2 text-sm">APK đã có trong kho.
      <button type="button" className="read-link" onClick={() => onOpenArtifact(duplicateId)}>Xem APK hiện có</button></p>}
    <div className="flex flex-wrap justify-end gap-3 border-t border-border pt-4">
      <Button variant="secondary" disabled={mutation.pending} onClick={onClose}>Hủy</Button>
      <Button type="submit" disabled={!!maintenance} loading={mutation.pending} loadingLabel="Đang tải lên…">Tải lên</Button>
    </div>
  </ValidatedForm>
}
