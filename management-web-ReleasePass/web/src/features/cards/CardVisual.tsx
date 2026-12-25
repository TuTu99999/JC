import { hasAnyProjectRole } from '@/auth/permissions'
import { useCallback, useEffect, useRef, type PointerEvent } from 'react'
import { Cpu, ShieldCheck, UserRound } from 'lucide-react'
import { StatusBadge } from '@/components/ui/StatusBadge'
import type { Card, Me } from '@/types/phase-one'
import type { Profile } from '@/types/extended'
import { ProfilePhoto } from '@/features/extended/ProfilePage'

export function CardVisual({ card, user, profile }: { card: Card; user: Me; profile?: Profile }) {
  const stage = useRef<HTMLDivElement>(null)
  const face = useRef<HTMLElement>(null)
  const frame = useRef<number | null>(null)
  const pointer = useRef({ x: 0, y: 0 })
  const motion = useRef<MediaQueryList | null>(null)
  const resetTilt = useCallback(() => {
    if (frame.current !== null) cancelAnimationFrame(frame.current)
    frame.current = null
    for (const property of ['--card-rotate-x', '--card-rotate-y', '--card-light-x', '--card-light-y']) face.current?.style.removeProperty(property)
    face.current?.removeAttribute('data-tilting')
  }, [])
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const preference = window.matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)')
    motion.current = preference
    preference.addEventListener('change', resetTilt)
    return () => { preference.removeEventListener('change', resetTilt); resetTilt() }
  }, [resetTilt])
  function followPointer(event: PointerEvent<HTMLDivElement>) {
    if (event.pointerType !== 'mouse' || !motion.current?.matches) { resetTilt(); return }
    pointer.current = { x: event.clientX, y: event.clientY }
    if (frame.current !== null) return
    frame.current = requestAnimationFrame(() => {
      frame.current = null
      if (!stage.current || !face.current || !motion.current?.matches) return
      // Measure the stationary wrapper so the tilted face cannot feed back into its coordinates.
      const bounds = stage.current.getBoundingClientRect()
      if (!bounds.width || !bounds.height) return
      const x = Math.max(0, Math.min(1, (pointer.current.x - bounds.left) / bounds.width))
      const y = Math.max(0, Math.min(1, (pointer.current.y - bounds.top) / bounds.height))
      face.current.style.setProperty('--card-rotate-x', `${((0.5 - y) * 4).toFixed(2)}deg`)
      face.current.style.setProperty('--card-rotate-y', `${((x - 0.5) * 4).toFixed(2)}deg`)
      face.current.style.setProperty('--card-light-x', `${(x * 100).toFixed(1)}%`)
      face.current.style.setProperty('--card-light-y', `${(y * 100).toFixed(1)}%`)
      face.current.setAttribute('data-tilting', '')
    })
  }
  const developerOnly = hasAnyProjectRole(user, 'DEVELOPER') && !hasAnyProjectRole(user, 'APPROVER')
  return <div ref={stage} className="card-visual-stage min-w-0" onPointerEnter={followPointer} onPointerMove={followPointer} onPointerLeave={resetTilt} onPointerCancel={resetTilt}>
    <section ref={face} aria-label="Thẻ phát hành của bạn" className={`card-visual ${developerOnly ? 'card-visual--developer' : ''} relative isolate flex h-full min-h-72 min-w-0 flex-col justify-between overflow-hidden rounded-3xl bg-linear-to-br from-slate-950 ${developerOnly ? 'via-indigo-950 to-indigo-800' : 'via-teal-950 to-teal-800'} p-6 text-white shadow-lg sm:p-7`}>
    <div aria-hidden="true" className="pointer-events-none absolute -end-20 -top-24 -z-10 size-80 rounded-full border-[36px] border-white/5" />
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex items-center gap-2 text-sm font-bold tracking-wide"><ShieldCheck size={23} aria-hidden="true" /> RELEASEPASS</div>
      <div className="flex flex-col items-end gap-2"><StatusBadge status={card.status} label={card.status === 'ACTIVE' ? 'Còn hiệu lực' : undefined} /><span className="text-xs font-medium text-teal-100">{hasAnyProjectRole(user, 'DEVELOPER') && hasAnyProjectRole(user, 'APPROVER') ? 'Developer · Approver' : hasAnyProjectRole(user, 'DEVELOPER') ? 'Developer' : 'Approver'}</span></div>
    </div>
    <div className="my-6 flex min-w-0 items-center gap-4">
      <div className="flex size-20 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-white/20 bg-white/10">
        {profile?.photo_sha256 ? <ProfilePhoto profile={profile} /> : <UserRound size={36} aria-hidden="true" />}
      </div>
      <div className="min-w-0 space-y-1">
        <h2 className="break-words text-xl font-semibold">{profile?.display_name || user.username}</h2>
        <p className="break-words text-sm text-teal-100">{profile?.employee_code || 'Chưa có mã nhân viên'}</p>
        {profile?.department && <p className="break-words text-xs text-teal-100">{profile.department}</p>}
      </div>
    </div>
    <div className="flex min-w-0 items-end justify-between gap-4">
      <div className="min-w-0"><p className="mb-1 text-xs text-teal-100">CARD ID</p><p className="break-all font-mono text-xs leading-relaxed tracking-wide">{card.id}</p></div>
      <Cpu size={34} aria-hidden="true" className="shrink-0 text-teal-200" />
    </div>
    </section>
  </div>
}
