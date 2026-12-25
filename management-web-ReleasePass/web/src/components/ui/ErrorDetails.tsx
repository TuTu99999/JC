import { CopyControl } from './CopyId'

export function ErrorDetails({ code, correlationId }: { code: string; correlationId?: string | null }) {
  return <details className="mt-2">
    <summary className="min-h-11 cursor-pointer py-3 font-semibold">Chi tiết lỗi</summary>
    <p>Mã lỗi <code className="break-all text-xs">{code}</code></p>
    {correlationId && <div className="flex flex-wrap items-center gap-2">
      <span>Mã tra cứu <code className="break-all text-xs">{correlationId}</code></span>
      <CopyControl value={correlationId} label="mã tra cứu" />
    </div>}
  </details>
}
