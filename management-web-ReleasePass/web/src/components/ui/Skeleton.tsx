export function Skeleton({ label = 'Đang tải dữ liệu…', rows = 3 }: { label?: string; rows?: number }) {
  return <div role="status" className="space-y-3">
    <span className="sr-only">{label}</span>
    {Array.from({ length: rows }, (_, index) => <div key={index} aria-hidden="true"
      className="h-8 rounded-control bg-surface-subtle motion-safe:animate-pulse first:w-2/3" />)}
  </div>
}
