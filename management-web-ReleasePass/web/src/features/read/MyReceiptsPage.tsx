import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { readApi } from '@/api/endpoints/phase-two'
import { CopyField, EmptyState, EpochTime, HashText, QueryView, ReadPage } from '@/components/ReadUI'
import { PAGE_SIZE as limit } from '@/lib/pagination'
import { Pagination } from '@/components/ui/Pagination'

export function MyReceiptsPage({ stored, pending }: { stored?: number; pending?: boolean } = {}) {
  const [offset, setOffset] = useState(0)
  const [checked, setChecked] = useState<{ total: number; at: number }>()
  const [checking, setChecking] = useState(false)
  const receipts = useQuery({
    queryKey: ['my-receipts', offset, limit],
    queryFn: ({ signal }) => readApi.receipts(offset, limit, signal),
  })
  return <ReadPage title="Biên nhận đã lưu">
    <section className="panel space-y-4">
      <p>Biên nhận đang lưu trên thẻ: {stored === undefined ? 'Chưa đọc từ thẻ' : `${stored}/32`}</p>
      {(pending || (stored !== undefined && stored > 0)) && <p role="status">Chờ đối soát</p>}
      <button className="read-button" type="button" disabled={checking} onClick={() => {
        setChecking(true)
        setChecked(undefined)
        void receipts.refetch().then((result) => {
          if (result.isSuccess) setChecked({ total: result.data.total, at: Math.floor(Date.now() / 1000) })
        }).finally(() => setChecking(false))
      }}>{checking ? 'Đang kiểm tra…' : 'Kiểm tra biên nhận đã lưu'}</button>
      {checked && <p role="status" className="text-sm">{checked.total > 0
        ? `Đã kiểm tra: ${checked.total} biên nhận đã được lưu trên hệ thống.`
        : 'Đã kiểm tra: chưa có biên nhận được lưu trên hệ thống.'} · <EpochTime seconds={checked.at} /></p>}
      <QueryView query={receipts}>{(page) => <>
        {page.items.length === 0 ? <EmptyState>Trang này chưa có biên nhận.</EmptyState> : (
          <ul className="divide-y divide-border rounded-lg border border-border">
            {page.items.map((item) => <li key={item.id}>
              <details className="px-4">
                <summary className="min-h-11 cursor-pointer py-3">
                  <span className="font-medium">Biên nhận #{item.sign_counter}</span>
                  <span className="ml-3 text-sm text-muted-foreground"><EpochTime seconds={item.archived_at} /></span>
                </summary>
                <dl className="space-y-3 pb-4 text-sm">
                  <div><dt className="text-muted-foreground">Card ID</dt><dd className="break-all font-mono">{item.card_id}</dd></div>
                  <div><dt className="text-muted-foreground">Phiên bản khóa</dt><dd>{item.key_version}</dd></div>
                  <div><dt className="text-muted-foreground">SHA-256 descriptor</dt><dd><HashText hash={item.descriptor_hash} label="SHA-256 descriptor" /></dd></div>
                  <div><dt className="text-muted-foreground">Chữ ký</dt><dd><code className="break-all">{item.signature_hex}</code><CopyField value={item.signature_hex} label="chữ ký" /></dd></div>
                </dl>
              </details>
            </li>)}
          </ul>
        )}
        <Pagination label="Phân trang biên nhận" page={offset / limit} total={page.total}
          onPageChange={(page) => setOffset(page * limit)} busy={receipts.isFetching} />
      </>}</QueryView>
    </section>
  </ReadPage>
}
