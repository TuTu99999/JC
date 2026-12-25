import { ArrowUpRight, KeyRound, LockKeyhole, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import { pinAssistance, type PinPurpose } from './pin-assistance'

export function PinAssistanceOptions({ onChoose, includeChange = false }: { onChoose?: (purpose: PinPurpose) => void; includeChange?: boolean }) {
  return <section aria-label="Hỗ trợ mã PIN" className={`mx-auto grid w-full gap-4 sm:grid-cols-2 ${includeChange ? 'max-w-2xl' : 'max-w-xl'}`}>
    {includeChange && <Link to="/my-card/change-pin" className="group flex items-center gap-4 rounded-panel border border-border bg-surface p-5 hover:border-primary/60 hover:bg-primary-soft/30 sm:col-span-2">
      <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-primary-soft text-primary"><RefreshCw size={23} aria-hidden="true" /></span>
      <div className="min-w-0 flex-1"><h3 className="mb-1 font-semibold">Đổi PIN</h3>
      <p className="text-xs leading-relaxed text-text-secondary">Dùng PIN hiện tại để đặt PIN mới.</p></div>
      <ArrowUpRight size={18} aria-hidden="true" className="shrink-0 text-text-muted group-hover:text-primary" />
    </Link>}
    {(['PIN_RESET', 'PIN_UNLOCK'] as const).map((purpose) => {
      const item = pinAssistance[purpose]
      const Icon = purpose === 'PIN_RESET' ? KeyRound : LockKeyhole
      return <Link key={purpose} to={item.path} onClick={onChoose ? (event) => { event.preventDefault(); onChoose(purpose) } : undefined} className="group rounded-panel border border-border bg-surface p-5 hover:border-primary/60 hover:bg-primary-soft/30">
        <div className="mb-4 flex items-center justify-between"><span className={`grid size-10 place-items-center rounded-xl ${purpose === 'PIN_RESET' ? 'bg-blue-50 text-blue-700' : 'bg-amber-50 text-amber-700'}`}><Icon size={21} aria-hidden="true" /></span><ArrowUpRight size={18} aria-hidden="true" className="text-text-muted group-hover:text-primary" /></div>
        <h3 className="mb-2 font-semibold">{item.title}</h3>
        <p className="text-xs leading-relaxed text-text-secondary">{item.description}</p>
      </Link>
    })}
  </section>
}
