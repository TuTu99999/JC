import { LockKeyhole } from 'lucide-react'
import { EpochTime } from '@/components/ReadUI'
import { useReleaseControl } from './release-queries'

export function FrozenBanner({ projectId }: { projectId?: string }) {
  const control = useReleaseControl(projectId)
  if (control.isError || !control.data?.frozen) return null
  return <aside role="status" className="flex gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-950">
    <LockKeyhole size={20} aria-hidden="true" className="shrink-0" />
    <div className="space-y-1">
      <p className="font-semibold">Dự án đang khóa phát hành</p>
      <p className="text-sm">{control.data.changed_by_username ?? control.data.changed_by ?? '—'} · <EpochTime seconds={control.data.changed_at} /></p>
      <p className="break-words text-sm">{control.data.reason}</p>
    </div>
  </aside>
}
