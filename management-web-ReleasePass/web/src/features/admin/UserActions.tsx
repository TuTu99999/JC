import { Ban, KeyRound, MoreHorizontal, Trash2, UserCheck } from 'lucide-react'
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { canManageAccountState, canManageUsers } from '@/auth/permissions'
import type { User } from '@/types/admin'
import type { Me } from '@/types/phase-one'

export type UserAction = 'password' | 'state' | 'archive'

function menuPosition(rect: DOMRect, count: number) {
  const height = count * 44 + 24
  return { left: Math.max(12, Math.min(window.innerWidth - 252, rect.right - 240)),
    top: Math.max(12, rect.bottom + height + 8 > window.innerHeight ? rect.top - height - 8 : rect.bottom + 8) }
}

export function UserActions({ item, actor, disabled, onAction }: {
  item: User; actor: Me; disabled?: boolean; onAction: (action: UserAction) => void
}) {
  const trigger = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const id = useId()
  const [position, setPosition] = useState<{ left: number; top: number }>()
  const isOpen = !!position
  const actions = [
    ...(!item.archived_at && actor.id !== item.id && canManageUsers(actor)
      ? [{ value: 'password' as const, label: 'Đặt lại mật khẩu', icon: KeyRound }] : []),
    ...(!item.archived_at && canManageAccountState(actor, item.id, !item.active)
      ? [{ value: 'state' as const, label: item.active ? 'Vô hiệu hóa' : 'Kích hoạt', icon: item.active ? Ban : UserCheck }] : []),
    ...(!item.archived_at && actor.id !== item.id && canManageUsers(actor)
      ? [{ value: 'archive' as const, label: 'Xóa tài khoản', icon: Trash2 }] : []),
  ]

  useEffect(() => {
    if (!isOpen) return
    function outside(event: PointerEvent) {
      if (event.target instanceof Node && !trigger.current?.contains(event.target) && !menu.current?.contains(event.target)) setPosition(undefined)
    }
    function align() {
      const rect = trigger.current?.getBoundingClientRect()
      if (!rect || rect.bottom < 0 || rect.top > window.innerHeight) { setPosition(undefined); return }
      const next = menuPosition(rect, actions.length)
      setPosition((previous) => previous && (previous.left !== next.left || previous.top !== next.top) ? next : previous)
    }
    document.addEventListener('pointerdown', outside)
    window.addEventListener('resize', align)
    window.addEventListener('scroll', align, true)
    return () => {
      document.removeEventListener('pointerdown', outside)
      window.removeEventListener('resize', align)
      window.removeEventListener('scroll', align, true)
    }
  }, [isOpen, actions.length])
  useLayoutEffect(() => { if (isOpen) menu.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus({ preventScroll: true }) }, [isOpen])

  if (!actions.length) return <span className="text-text-muted">—</span>
  function open() {
    if (position) { setPosition(undefined); return }
    const rect = trigger.current!.getBoundingClientRect()
    setPosition(menuPosition(rect, actions.length))
  }
  return <>
    <button ref={trigger} type="button" aria-label={`Thao tác cho ${item.username}`} aria-haspopup="menu"
      aria-controls={position ? id : undefined} aria-expanded={!!position} disabled={disabled}
      onClick={open} onKeyDown={(event) => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); if (!position) open() }
      }} className="inline-flex size-11 items-center justify-center rounded-control text-text-secondary transition-colors hover:bg-surface-subtle hover:text-text-primary disabled:opacity-40">
      <MoreHorizontal size={22} aria-hidden="true" />
    </button>
    {position && createPortal(<div ref={menu} id={id} role="menu" aria-label={`Thao tác cho ${item.username}`}
      style={position} className="fixed z-[60] w-60 max-w-[calc(100vw-24px)] rounded-panel border border-border bg-surface p-1.5 shadow-xl"
      onKeyDown={(event) => {
        const items = [...menu.current!.querySelectorAll<HTMLButtonElement>('[role="menuitem"]')]
        const index = items.indexOf(document.activeElement as HTMLButtonElement)
        if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
          event.preventDefault()
          const target = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1
            : (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length
          items[target]?.focus()
        } else if (event.key === 'Escape') { event.preventDefault(); setPosition(undefined); trigger.current?.focus({ preventScroll: true }) }
        else if (event.key === 'Tab') setPosition(undefined)
      }}>
      {actions.map(({ value, label, icon: Icon }) => <button type="button" role="menuitem" tabIndex={-1} key={value}
        onClick={() => { setPosition(undefined); trigger.current?.focus({ preventScroll: true }); onAction(value) }}
        className={`flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-left text-sm font-medium hover:bg-surface-subtle ${value === 'archive' ? 'mt-1 border-t border-border text-danger' : 'text-text-primary'}`}>
        <Icon size={18} aria-hidden="true" />{label}
      </button>)}
    </div>, document.body)}
  </>
}
