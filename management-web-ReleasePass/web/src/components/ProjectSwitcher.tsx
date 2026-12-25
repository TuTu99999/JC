import { ChevronDown, Search } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Project } from '@/types/phase-one'

export function ProjectSwitcher({ projects, value, loading, onChange }: {
  projects: (Project & { roles: string })[] | undefined
  value: string
  loading: boolean
  onChange: (id: string) => void
}) {
  const [search, setSearch] = useState('')
  const [searchOpen, setSearchOpen] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (searchOpen) input.current?.focus()
  }, [searchOpen])
  const query = search.trim().toLocaleLowerCase('vi')
  const matches = projects?.filter((item) => item.name.toLocaleLowerCase('vi').includes(query))
  const options = projects?.filter((item) => item.id === value || matches?.includes(item))
  return (
    <div className="flex min-w-0 flex-1 items-center gap-1 sm:gap-2">
      <label htmlFor="workspace-project" className="sr-only font-semibold text-text-secondary lg:not-sr-only">Dự án</label>
      <div className="relative min-w-0 max-w-64 flex-1">
        <ChevronDown aria-hidden="true" size={16} className="pointer-events-none absolute top-1/2 right-2 -translate-y-1/2 text-text-secondary" />
        <select id="workspace-project" className="read-select appearance-none truncate pe-7" value={value}
          disabled={!projects?.length} onChange={(event) => { setSearch(''); onChange(event.target.value) }}>
          {!projects?.length && <option value="">{loading ? 'Đang tải…' : 'Chưa có dự án'}</option>}
          {options?.map((item) => <option key={item.id} value={item.id}>{[item.name, item.roles].filter(Boolean).join(' · ')}</option>)}
        </select>
      </div>
      {!!projects && projects.length > 1 && <details className="relative shrink-0" onToggle={(event) => {
        setSearchOpen(event.currentTarget.open)
        if (!event.currentTarget.open) setSearch('')
      }} onKeyDown={(event) => {
        if (event.key === 'Escape' && event.currentTarget.open) {
          event.currentTarget.open = false
          event.currentTarget.querySelector('summary')?.focus()
        }
      }}>
        <summary className="grid size-11 cursor-pointer list-none place-items-center rounded-control hover:bg-surface-subtle"
          title="Tìm dự án"><Search size={20} aria-hidden="true" /><span className="sr-only">Tìm dự án</span></summary>
        {searchOpen && <div className="absolute end-0 z-20 mt-2 w-56 max-w-[70vw] space-y-1 rounded-panel border border-border bg-surface p-3 shadow-lg">
          <label htmlFor="project-search" className="font-semibold">Tìm theo tên dự án</label>
          <input ref={input} id="project-search" type="search" className="read-select" value={search} onChange={(event) => setSearch(event.target.value)} />
          {matches?.length === 0 && <p role="status">Không tìm thấy dự án.</p>}
          <ul className="max-h-52 overflow-auto">{matches?.map((item) => <li key={item.id}>
            <button type="button" className="min-h-11 w-full rounded-control px-2 text-start hover:bg-primary-soft"
              onClick={(event) => { onChange(item.id); const details = event.currentTarget.closest('details'); if (details) { details.open = false; details.querySelector('summary')?.focus() } }}>
              {item.name}{item.roles && <span className="block text-xs text-text-secondary">{item.roles}</span>}
            </button>
          </li>)}</ul>
        </div>}
      </details>}
    </div>
  )
}
