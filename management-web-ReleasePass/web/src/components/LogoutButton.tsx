import { useState } from 'react'
import { LogOut } from 'lucide-react'
import { useSession } from '@/auth/session-context'
import { Button } from './ui/Button'

export function LogoutButton() {
  const { logout } = useSession()
  const [signingOut, setSigningOut] = useState(false)
  return <Button variant="ghost" className="w-full justify-start !px-3 text-sm !text-sidebar-foreground hover:!bg-sidebar-hover hover:!text-white md:flex-col md:gap-1 md:!px-0 md:text-[10px] xl:flex-row xl:gap-3 xl:!px-3 xl:text-sm"
    loading={signingOut} loadingLabel="Đang đăng xuất…" onClick={() => { if (!signingOut) { setSigningOut(true); void logout() } }}>
    <LogOut size={20} aria-hidden="true" className="shrink-0" /><span>Đăng xuất</span>
  </Button>
}
