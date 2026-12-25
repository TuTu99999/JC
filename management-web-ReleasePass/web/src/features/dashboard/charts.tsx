export type DailyPoint = { key: string; label: string; value: number }
export type DonutSegment = { key: string; value: number; color: string }

const WIDTH = 640
const HEIGHT = 200

export function InstallChart({ data }: { data: DailyPoint[] }) {
  const max = Math.max(...data.map((item) => item.value), 0)
  const top = Math.max(3, Math.ceil(max / 3) * 3)
  const ticks = [top, (top * 2) / 3, top / 3, 0]
  const step = data.length > 1 ? WIDTH / (data.length - 1) : WIDTH
  const points = data.map((item, index) => [index * step, HEIGHT - (item.value / top) * (HEIGHT - 4)] as const)
  const line = points.map(([x, y], index) => `${index ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')
  const area = `${line} L${WIDTH} ${HEIGHT} L0 ${HEIGHT} Z`
  const labelEvery = data.length > 10 ? Math.ceil(data.length / 5) : 1
  const xLabels = data.filter((_, index) => index % labelEvery === 0 || index === data.length - 1)
  const total = data.reduce((sum, item) => sum + item.value, 0)
  const summary = `Biểu đồ lượt cài đặt hoàn tất từ ${data[0]?.label} đến ${data.at(-1)?.label}: tổng ${total} lượt, cao nhất ${max} lượt một ngày.`

  return <div className="flex h-60 gap-3">
    <div aria-hidden="true" className="flex w-6 flex-col justify-between pb-6 text-right text-xs font-semibold text-muted-foreground tabular-nums">
      {ticks.map((tick, index) => <span key={index}>{tick}</span>)}
    </div>
    <div className="flex min-w-0 flex-1 flex-col gap-2">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" role="img" aria-label={summary} className="block h-full w-full">
        {[1, HEIGHT / 3, (HEIGHT * 2) / 3].map((y) => <line key={y} x1="0" x2={WIDTH} y1={y} y2={y}
          stroke="var(--border)" strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />)}
        <line x1="0" x2={WIDTH} y1={HEIGHT - 1} y2={HEIGHT - 1} stroke="var(--border)" vectorEffect="non-scaling-stroke" />
        <path d={area} fill="var(--primary)" fillOpacity="0.16" />
        <path d={line} fill="none" stroke="var(--primary)" strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      </svg>
      <div aria-hidden="true" className="flex justify-between text-xs font-semibold text-muted-foreground">
        {xLabels.map((item) => <span key={item.key}>{item.label}</span>)}
      </div>
    </div>
  </div>
}

const RADIUS = 64
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

export function StatusDonut({ segments, total }: { segments: DonutSegment[]; total: number }) {
  let offset = 0
  const arcs = segments.filter((item) => item.value > 0).map((item) => {
    const length = (CIRCUMFERENCE * item.value) / total
    const visible = Math.max(length - (segments.length > 1 ? 3 : 0), 0)
    const arc = { ...item, dash: `${visible} ${CIRCUMFERENCE - visible}`, offset: -offset }
    offset += length
    return arc
  })
  return <div aria-hidden="true" className="relative size-44 shrink-0">
    <svg viewBox="0 0 180 180" className="size-full -rotate-90">
      <circle cx="90" cy="90" r={RADIUS} fill="none" stroke="var(--surface-subtle)" strokeWidth="22" />
      {arcs.map((arc) => <circle key={arc.key} cx="90" cy="90" r={RADIUS} fill="none" stroke={arc.color}
        strokeWidth="22" strokeDasharray={arc.dash} strokeDashoffset={arc.offset} />)}
    </svg>
    <div className="absolute inset-0 flex flex-col items-center justify-center">
      {total > 0
        ? <span className="text-3xl font-extrabold tabular-nums">{total}</span>
        : <span className="px-8 text-center text-xs font-semibold text-muted-foreground">Chưa có yêu cầu</span>}
      {total > 0 && <span className="text-xs font-semibold text-muted-foreground">Yêu cầu</span>}
    </div>
  </div>
}
