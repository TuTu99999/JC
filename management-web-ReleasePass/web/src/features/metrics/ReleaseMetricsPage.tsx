import { useQuery } from '@tanstack/react-query'
import { AlertTriangle } from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'
import { apiJson } from '@/api/client'
import { QueryView } from '@/components/ReadUI'
import type { components } from '@/types/generated/api'

type Metrics = components['schemas']['ReleaseMetrics']
type Week = Metrics['weeks'][number]
type Point = { label: string; value: number | null; detail: string }

const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 })
const percent = new Intl.NumberFormat('vi-VN', { style: 'percent', maximumFractionDigits: 0 })
const day = new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' })
const ranges = [4, 12, 26] as const

function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return '—'
  if (seconds <= 0) return '0'
  if (seconds < 3600) return `${Math.max(1, Math.round(seconds / 60))} phút`
  if (seconds < 2 * 86400) return `${number.format(seconds / 3600)} giờ`
  return `${number.format(seconds / 86400)} ngày`
}

const hours = (seconds: number | null) => seconds === null ? null : seconds / 3600
const weekLabel = (week: Week) => day.format(week.start * 1000)

export function ReleaseMetricsPage({ projectId }: { projectId: string }) {
  const [weeks, setWeeks] = useState<(typeof ranges)[number]>(12)
  const [table, setTable] = useState(false)
  const query = useQuery({ queryKey: ['release-metrics', projectId, weeks],
    queryFn: ({ signal }) => apiJson<Metrics>(`/projects/${encodeURIComponent(projectId)}/release-metrics?weeks=${weeks}`, { signal }) })
  return <div className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div role="radiogroup" aria-label="Khoảng thời gian" className="inline-flex rounded-control border border-border bg-surface p-1">
        {ranges.map((value) => <button key={value} type="button" role="radio" aria-checked={weeks === value} onClick={() => setWeeks(value)}
          className={`rounded-[6px] px-3 py-1.5 text-sm font-medium ${weeks === value ? 'bg-primary text-white' : 'text-text-secondary hover:bg-surface-subtle'}`}>
          {value} tuần</button>)}
      </div>
      <label className="inline-flex items-center gap-2 text-sm font-medium">
        <input type="checkbox" checked={table} onChange={(event) => setTable(event.target.checked)} />Xem dạng bảng</label>
    </div>
    <QueryView query={query}>{(data) => <MetricsView data={data} table={table} />}</QueryView>
  </div>
}

function MetricsView({ data, table }: { data: Metrics; table: boolean }) {
  const { summary } = data
  const finished = summary.deployments + summary.failed
  const charts: { title: string; note: string; kind: 'column' | 'line'; unit: (value: number) => string; points: Point[] }[] = [
    { title: 'Số lần phát hành mỗi tuần', note: 'Lượt triển khai thành công', kind: 'column', unit: (value) => `${number.format(value)} lượt`,
      points: data.weeks.map((week) => ({ label: weekLabel(week), value: week.deployments,
        detail: week.failed ? `${week.failed} lượt lỗi` : 'Không có lượt lỗi' })) },
    { title: 'Thời gian chờ duyệt', note: 'Trung vị, giờ', kind: 'line', unit: (value) => duration(value * 3600),
      points: data.weeks.map((week) => ({ label: weekLabel(week), value: hours(week.approval_wait_median ?? null),
        detail: `${week.approvals} lượt duyệt` })) },
    { title: 'Tỉ lệ triển khai lỗi', note: 'Lỗi trên tổng lượt đã kết thúc', kind: 'line', unit: (value) => percent.format(value),
      points: data.weeks.map((week) => ({ label: weekLabel(week), value: week.failure_rate ?? null,
        detail: `${week.failed}/${week.deployments + week.failed} lượt` })) },
    { title: 'Thời gian khôi phục', note: 'Trung vị từ lúc lỗi tới lần cài thành công kế tiếp, giờ', kind: 'column', unit: (value) => duration(value * 3600),
      points: data.weeks.map((week) => ({ label: weekLabel(week), value: hours(week.recovery_median ?? null),
        detail: `${week.recoveries} lần khôi phục` })) },
  ]
  return <div className="space-y-5">
    <section aria-label="Chỉ số tổng hợp" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Tile label="Tần suất phát hành" value={`${number.format(summary.per_week)} lượt/tuần`} note={`${summary.deployments} lượt thành công`} />
      <Tile label="Thời gian chờ duyệt" value={duration(summary.approval_wait_median)} note={`Trung vị · ${summary.approvals} lượt duyệt`} />
      <Tile label="Tỉ lệ triển khai lỗi" value={summary.failure_rate === null || summary.failure_rate === undefined ? '—' : percent.format(summary.failure_rate)}
        note={`${summary.failed}/${finished} lượt lỗi`} />
      <Tile label="Thời gian khôi phục" value={duration(summary.recovery_median)} note={`Trung vị · ${summary.recoveries} lần khôi phục`}
        warning={summary.unrecovered ? `${summary.unrecovered} lỗi chưa khôi phục` : undefined} />
    </section>
    {table ? <MetricsTable weeks={data.weeks} /> : <div className="grid gap-4 lg:grid-cols-2">
      {charts.map((chart) => <section key={chart.title} aria-label={chart.title} className="panel min-w-0 space-y-3">
        <div><h2 className="section-title">{chart.title}</h2><p className="text-sm text-text-secondary">{chart.note}</p></div>
        <WeeklyChart title={chart.title} kind={chart.kind} points={chart.points} format={chart.unit} />
      </section>)}
    </div>}
  </div>
}

function Tile({ label, value, note, warning }: { label: string; value: string; note: string; warning?: string }) {
  return <div className="panel space-y-1">
    <p className="text-sm font-medium text-text-secondary">{label}</p>
    <p className="text-3xl font-bold tracking-tight">{value}</p>
    <p className="text-sm text-text-secondary">{note}</p>
    {warning && <p className="flex items-center gap-1.5 text-sm font-medium text-warning"><AlertTriangle size={16} aria-hidden="true" />{warning}</p>}
  </div>
}

function MetricsTable({ weeks }: { weeks: Week[] }) {
  return <div className="panel overflow-x-auto">
    <table className="read-table w-full text-sm" aria-label="Chỉ số theo tuần">
      <thead><tr><th>Tuần bắt đầu</th><th>Thành công</th><th>Lỗi</th><th>Tỉ lệ lỗi</th><th>Chờ duyệt (trung vị)</th><th>Khôi phục (trung vị)</th></tr></thead>
      <tbody>{weeks.map((week) => <tr key={week.start}>
        <td>{weekLabel(week)}</td><td>{week.deployments}</td><td>{week.failed}</td>
        <td>{week.failure_rate === null || week.failure_rate === undefined ? '—' : percent.format(week.failure_rate)}</td>
        <td>{duration(week.approval_wait_median)}</td><td>{duration(week.recovery_median)}</td>
      </tr>)}</tbody>
    </table>
  </div>
}

const HEIGHT = 200
const PAD = { top: 16, right: 16, bottom: 28, left: 52 }

function niceMax(value: number) {
  if (value <= 0) return 1
  const step = 10 ** Math.floor(Math.log10(value))
  return [1, 2, 2.5, 5, 10].map((factor) => factor * step).find((candidate) => candidate >= value) ?? value
}

export function WeeklyChart({ title, kind, points, format }: {
  title: string; kind: 'column' | 'line'; points: Point[]; format: (value: number) => string
}) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(560)
  const [active, setActive] = useState<number>()
  useLayoutEffect(() => {
    const element = box.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width)))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  const values = points.map((point) => point.value).filter((value): value is number => value !== null)
  if (!values.length) return <div ref={box}><p className="grid h-[200px] place-items-center rounded-control bg-surface-subtle text-sm text-text-secondary">Chưa có dữ liệu trong khoảng này.</p></div>
  const top = niceMax(Math.max(...values))
  const plot = { width: width - PAD.left - PAD.right, height: HEIGHT - PAD.top - PAD.bottom }
  const band = plot.width / points.length
  const x = (index: number) => PAD.left + band * index + band / 2
  const y = (value: number) => PAD.top + plot.height * (1 - value / top)
  const every = Math.max(1, Math.ceil(points.length * 44 / plot.width))
  const bar = Math.min(24, band * 0.6)
  const segments: string[] = []
  let path = ''
  points.forEach((point, index) => {
    if (point.value === null) { if (path) segments.push(path); path = ''; return }
    path += `${path ? 'L' : 'M'}${x(index)},${y(point.value)}`
  })
  if (path) segments.push(path)
  const last = points.map((point, index) => ({ point, index })).filter(({ point }) => point.value !== null).at(-1)
  const hovered = active === undefined ? undefined : points[active]
  return <div ref={box} className="relative" onMouseLeave={() => setActive(undefined)}>
    <svg role="img" aria-label={`Biểu đồ ${title.toLowerCase()} theo tuần`} width={width} height={HEIGHT} className="block overflow-visible">
      {[0, 0.5, 1].map((ratio) => <g key={ratio}>
        <line x1={PAD.left} x2={width - PAD.right} y1={y(top * ratio)} y2={y(top * ratio)} stroke="#e5e7eb" strokeWidth={1} />
        <text x={PAD.left - 8} y={y(top * ratio)} dy="0.32em" textAnchor="end" className="fill-text-secondary text-xs">{format(top * ratio)}</text>
      </g>)}
      {points.map((point, index) => index % every === 0 && <text key={point.label} x={x(index)} y={HEIGHT - 8} textAnchor="middle" className="fill-text-secondary text-xs">{point.label}</text>)}
      {kind === 'line' && active !== undefined && <line x1={x(active)} x2={x(active)} y1={PAD.top} y2={PAD.top + plot.height} stroke="#9ca3af" strokeWidth={1} />}
      {kind === 'column' ? points.map((point, index) => {
        if (!point.value) return null
        const height = plot.height * point.value / top
        const left = x(index) - bar / 2
        const base = PAD.top + plot.height
        const radius = Math.min(4, height)
        return <path key={point.label} fill="#257de0" opacity={active === undefined || active === index ? 1 : 0.55}
          d={`M${left},${base}V${base - height + radius}Q${left},${base - height} ${left + radius},${base - height}H${left + bar - radius}Q${left + bar},${base - height} ${left + bar},${base - height + radius}V${base}Z`} />
      }) : <>
        {segments.map((segment) => <path key={segment} d={segment} fill="none" stroke="#257de0" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />)}
        {points.map((point, index) => point.value !== null && <circle key={point.label} cx={x(index)} cy={y(point.value)} r={active === index ? 5 : 4}
          fill="#257de0" stroke="#ffffff" strokeWidth={2} />)}
        {last && last.point.value !== null && <text x={x(last.index)} y={y(last.point.value) - 10} textAnchor="middle" className="fill-text-primary text-xs font-semibold">{format(last.point.value)}</text>}
      </>}
      {points.map((point, index) => <rect key={point.label} x={PAD.left + band * index} y={PAD.top} width={band} height={plot.height}
        fill="transparent" onMouseEnter={() => setActive(index)} />)}
    </svg>
    {hovered && active !== undefined && <div role="tooltip" className="pointer-events-none absolute z-10 min-w-36 -translate-x-1/2 rounded-control border border-border bg-surface px-3 py-2 text-sm shadow-lg"
      style={{ left: Math.min(Math.max(x(active), 80), width - 80), top: 0 }}>
      <p className="font-semibold">Tuần {hovered.label}</p>
      <p>{hovered.value === null ? 'Chưa có dữ liệu' : format(hovered.value)}</p>
      <p className="text-text-secondary">{hovered.detail}</p>
    </div>}
  </div>
}
