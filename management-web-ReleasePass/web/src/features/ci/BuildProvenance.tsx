import { ExternalLink, GitBranch, GitCommitHorizontal, GitCompareArrows, Upload } from 'lucide-react'
import { EpochTime } from '@/components/ReadUI'
import type { Artifact } from '@/types/phase-two'
import { compareUrl } from './provenance'

type Ci = NonNullable<Artifact['ci']>
const short = (sha: string) => sha.slice(0, 7)


/** One-line origin of an APK, for tables. */
export function CiBadge({ artifact }: { artifact: Artifact }) {
  const ci = artifact.ci
  if (!ci) return <span className="inline-flex items-center gap-1 text-xs text-text-secondary"><Upload size={12} aria-hidden="true" />Tải tay</span>
  return <a href={ci.run_url} target="_blank" rel="noreferrer" title={ci.commit_message ?? undefined}
    className="inline-flex items-center gap-1 rounded-full bg-surface-subtle px-2 py-0.5 text-xs font-medium text-text-primary hover:underline">
    <GitCommitHorizontal size={12} aria-hidden="true" />CI · <code>{short(ci.commit_sha)}</code>{ci.branch && <> · {ci.branch}</>}
    <span className="sr-only"> (mở lần chạy trên GitHub)</span>
  </a>
}

/** Full origin of one APK, for detail dialogs. */
export function ProvenanceDetails({ artifact }: { artifact: Artifact }) {
  const ci = artifact.ci
  return <section aria-label="Nguồn gốc bản build" className="space-y-2">
    <h3 className="text-sm font-semibold">Nguồn gốc bản build</h3>
    {ci ? <Facts ci={ci} /> : <p className="text-sm text-text-secondary">Tải lên tay từ máy tính, không gắn với commit nào.</p>}
  </section>
}

function Facts({ ci }: { ci: Ci }) {
  return <dl className="grid gap-x-6 gap-y-2 rounded-control border border-border p-4 text-sm sm:grid-cols-2">
    <div className="sm:col-span-2"><dt className="text-text-secondary">Commit</dt>
      <dd className="font-medium"><code>{short(ci.commit_sha)}</code>{ci.commit_message && <> · {ci.commit_message}</>}</dd></div>
    <div><dt className="text-text-secondary">Nhánh</dt><dd className="font-medium">{ci.branch ?? '—'}</dd></div>
    <div><dt className="text-text-secondary">Người push</dt><dd className="font-medium">{ci.actor}</dd></div>
    <div><dt className="text-text-secondary">Repo</dt><dd className="break-all font-medium">{ci.repository}</dd></div>
    <div><dt className="text-text-secondary">Build xong</dt><dd className="font-medium"><EpochTime seconds={ci.built_at} /></dd></div>
    <div className="sm:col-span-2"><a className="read-link inline-flex items-center gap-1" href={ci.run_url} target="_blank" rel="noreferrer">
      Lần chạy #{ci.run_number} trên GitHub<ExternalLink size={14} aria-hidden="true" /></a></div>
  </dl>
}

/** Side-by-side origin of the installed and the proposed APK, for reviewers. */
export function ProvenanceCompare({ baseline, proposed }: { baseline: Artifact | null; proposed: Artifact }) {
  const url = compareUrl(baseline, proposed)
  const rows: [string, (ci: Ci) => React.ReactNode][] = [
    ['Commit', (ci) => <span><code>{short(ci.commit_sha)}</code>{ci.commit_message && <span className="block text-text-secondary">{ci.commit_message}</span>}</span>],
    ['Nhánh', (ci) => ci.branch ?? '—'],
    ['Người push', (ci) => ci.actor],
    ['Lần chạy CI', (ci) => <a className="read-link" href={ci.run_url} target="_blank" rel="noreferrer">#{ci.run_number}</a>],
    ['Build xong', (ci) => <EpochTime seconds={ci.built_at} />],
  ]
  const cell = (artifact: Artifact | null, render: (ci: Ci) => React.ReactNode) =>
    !artifact ? '—' : artifact.ci ? render(artifact.ci) : <span className="text-text-secondary">Tải tay</span>
  return <section className="panel space-y-4" aria-labelledby="provenance-compare">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 id="provenance-compare" className="section-title flex items-center gap-2"><GitBranch size={18} aria-hidden="true" />Nguồn gốc bản build</h2>
      {url && <a className="ui-button bg-primary text-white hover:bg-primary-hover" href={url} target="_blank" rel="noreferrer">
        <GitCompareArrows size={18} aria-hidden="true" />Xem thay đổi code trên GitHub</a>}
    </div>
    {!proposed.ci && <p className="rounded-control bg-warning-soft px-3 py-2 text-sm text-warning">
      Bản đề nghị được tải tay, không gắn với commit nào. Không đối chiếu được với mã nguồn.</p>}
    <div className="overflow-x-auto">
      <table className="read-table w-full text-sm" aria-label="So sánh nguồn gốc">
        <thead><tr><th scope="col"></th><th scope="col">Đang cài</th><th scope="col">Đề nghị</th></tr></thead>
        <tbody>
          <tr><th scope="row">Phiên bản</th><td>{baseline ? baseline.version_name || baseline.version_code : '—'}</td>
            <td className="font-semibold">{proposed.version_name || proposed.version_code}</td></tr>
          {rows.map(([label, render]) => <tr key={label}><th scope="row">{label}</th>
            <td>{cell(baseline, render)}</td><td>{cell(proposed, render)}</td></tr>)}
        </tbody>
      </table>
    </div>
  </section>
}

/** Compact line for the signing summary: "abc1234 → def5678" with the GitHub diff. */
export function ProvenanceLine({ baseline, proposed }: { baseline: Artifact | null; proposed: Artifact }) {
  const url = compareUrl(baseline, proposed)
  const from = baseline?.ci, to = proposed.ci
  return <p className="flex flex-wrap items-center gap-2 text-sm" aria-label="Nguồn gốc mã nguồn">
    <GitCommitHorizontal size={16} aria-hidden="true" className="text-text-secondary" />
    {to ? <>Commit {from && <><code>{short(from.commit_sha)}</code> →</>} <code className="font-semibold">{short(to.commit_sha)}</code>
      {to.branch && <span className="text-text-secondary">· {to.branch} · {to.actor}</span>}</>
      : <span className="text-warning">Bản đề nghị tải tay, không gắn commit</span>}
    {url && <a className="read-link inline-flex items-center gap-1" href={url} target="_blank" rel="noreferrer">
      Xem thay đổi trên GitHub<ExternalLink size={14} aria-hidden="true" /></a>}
  </p>
}
