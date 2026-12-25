import { PinRecovery } from '@/features/cards/PinRecovery'
import { useQuery, type UseQueryResult } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { PinAssistanceOptions } from '@/features/cards/PinAssistanceOptions'
import type { PinPurpose } from '@/features/cards/pin-assistance'
import { extendedApi } from '@/api/endpoints/phase-six'
import { readApi } from '@/api/endpoints/phase-two'
import { EmptyState, EpochTime, QueryView, ReadPage, StatusBadge } from '@/components/ReadUI'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { Tabs } from '@/components/ui/Tabs'
import { PersonalCardFrame } from '@/features/cards/PersonalCardFrame'
import { ProfileConsentPage } from '@/features/cards/ProfileConsentPage'
import { PendingProfileChanges } from '@/features/cards/PendingProfileChanges'
import { OwnerProfileEditor } from '@/features/cards/CardProfile'
import { ProfileDetails } from '@/features/extended/ProfilePage'
import { CardVisual } from '@/features/cards/CardVisual'
import { useCardConnection } from '@/bridge/card-connection-context'
import type { Profile } from '@/types/extended'
import type { Card, Me } from '@/types/phase-one'

const paths = { overview: '/my-card', profile: '/my-card/profile', pin: '/my-card/pin' }

export function MyCardPage({ user }: { user: Me }) {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const change = search.get('change')
  const tab = ['/my-card/change-pin', '/my-card/forgot-pin', '/my-card/unlock'].includes(pathname) ? 'pin'
    : Object.entries(paths).find(([, path]) => path === pathname)?.[0] ?? 'overview'
  const cards = useQuery({ queryKey: ['cards'], queryFn: ({ signal }) => readApi.cards(signal) })
  const profile = useQuery({ queryKey: ['my-profile'], queryFn: ({ signal }) => extendedApi.profile(signal),
    enabled: cards.data?.some((card) => card.owner_id === user.id) === true })
  return <ReadPage title="Thẻ của tôi">
    <QueryView query={cards}>{(items) => {
      const owned = items.filter((card) => card.owner_id === user.id)
      const card = owned.find((card) => card.status === 'ACTIVE') ?? owned[0]
      return card ? <CardWorkspace key={card.id} card={card} user={user} tab={tab} change={change} profile={profile}
        onTab={(id) => navigate(paths[id as keyof typeof paths])}
        reload={() => cards.refetch().then((result) => result.isSuccess ? result.data.find((item) => item.id === card.id) : undefined)} />
        : <section className="panel"><EmptyState>Bạn chưa có thẻ.</EmptyState></section>
    }}</QueryView>
  </ReadPage>
}

function CardWorkspace({ card, user, tab, onTab, change, profile, reload }: {
  card: Card; user: Me; tab: string; onTab: (id: string) => void; change: string | null
  profile: UseQueryResult<Profile>; reload: () => Promise<Card | undefined>
}) {
  const location = useLocation()
  const support: PinPurpose | undefined = location.pathname === '/my-card/unlock' ? 'PIN_UNLOCK'
    : location.pathname === '/my-card/forgot-pin' || new URLSearchParams(location.search).get('recover') === '1' ? 'PIN_RESET' : undefined
  const changingPin = location.pathname === '/my-card/change-pin'
  const [connect, setConnect] = useState(false)
  const [editingProfile, setEditingProfile] = useState(false)
  const navigate = useNavigate()
  const [connectError, setConnectError] = useState<string>()
  const { connection, updateConnection: setConnection, disconnect } = useCardConnection()
  const [pinChanged, setPinChanged] = useState(false)
  const [pendingPinSince, setPendingPinSince] = useState<number>()
  const ownsConnected = connection?.status === 'card_connected' && connection.card_id === card.id
    && connection.owner_user_id === user.id
  function openConnection() {
    setConnectError(undefined)
    setConnection(undefined)
    setConnect(true)
    onTab('overview')
  }
  function checkPin(previous: number) {
    void reload().then((updated) => {
      if (updated && updated.pin_changed_at > previous) {
        setPinChanged(true)
        setPendingPinSince(undefined)
      }
    })
  }
  const profileView = profile.data
  return <>
    <Tabs label="Thẻ của tôi" value={tab} onChange={onTab} items={[
      { id: 'overview', label: 'Thông tin thẻ', content: <div className="space-y-5">
        <div className="grid items-stretch gap-5 xl:grid-cols-2">
          <CardVisual card={card} user={user} profile={profileView} />
        <section className="panel space-y-3">
          <h2 className="section-title">Kết nối với thẻ Oracle</h2>
          <p role="status"><StatusBadge status={ownsConnected ? 'CONNECTED' : connection?.status === 'offline' ? 'SERVICE_OFFLINE' : connection?.status === 'card_connected' ? 'CARD_OWNER_MISMATCH' : 'DISCONNECTED'} label={ownsConnected ? 'Đã nhận diện thẻ của bạn'
            : connection?.status === 'offline' ? 'Không kết nối được dịch vụ thẻ'
            : connection?.status === 'card_connected' ? 'Thẻ trong đầu đọc không khớp tài khoản'
            : 'Chưa kết nối thẻ trong phiên này'} /></p>
          <dl className="grid gap-3 text-sm">
            <div className="flex flex-wrap justify-between gap-2"><dt className="text-text-secondary">Đầu đọc</dt><dd className="break-words">{connection?.reader_name ?? 'Chưa đọc'}</dd></div>
            <div className="flex flex-wrap justify-between gap-2"><dt className="text-text-secondary">Thẻ trong đầu đọc</dt><dd className="min-w-0 break-all">{connection?.image_name || connection?.card_id || 'Chưa đọc'}</dd></div>
          </dl>
          <div className="flex flex-wrap gap-2">
            {!ownsConnected && <button type="button" className="read-button" disabled={connect} onClick={openConnection}>{connect ? 'Đang kết nối…' : 'Kết nối thẻ'}</button>}
            {connection?.status === 'card_connected' && <button type="button" className="read-button" onClick={() => {
              disconnect()
              setConnect(false)
            }}>Ngắt kết nối</button>}
          </div>
        </section>
        </div>
          {connectError && <InlineFeedback state="warning">{connectError === 'CARD_IMAGE_NOT_INDEXED'
            ? 'Chưa tìm thấy ảnh thẻ đã cấp cho tài khoản này. Admin cần kiểm tra thẻ đã cấp.'
            : connectError === 'READER_BUSY' ? 'Đầu đọc đang được tài khoản khác sử dụng. Hãy ngắt kết nối phiên đó trước.'
            : 'Chưa kết nối được đúng thẻ của bạn. Vui lòng thử lại.'}</InlineFeedback>}
          {connect && tab === 'overview' && <PersonalCardFrame connectionOnly autoOpen flow="connect" id={card.id} label="Kết nối thẻ"
            onStatus={(event) => {
              if (event.status === 'card_connected') {
                setConnection(event)
                setConnect(false)
                if (event.card_id === card.id && event.owner_user_id === user.id) setPinChanged(false)
                else setConnectError('CARD_OWNER_MISMATCH')
              }
              if (['failed', 'unknown', 'offline'].includes(event.status)) {
                setConnect(false)
                setConnectError(event.error_code ?? 'BACKEND_UNAVAILABLE')
              }
            }} reconcile={() => void reload()} />}
        <section className="grid gap-4 sm:grid-cols-2" aria-label="Tình trạng bảo mật">
          <div className="panel space-y-3"><h2 className="section-title">Mã PIN</h2>
            <Expiry label="Hạn đổi PIN" status={card.pin_status} expires={card.pin_expires_at} />
          </div>
          <div className="panel space-y-3"><h2 className="section-title">Khóa ký</h2>
            <Expiry label="Hạn sử dụng" status={card.key_status} expires={card.key_expires_at} />
          </div>
        </section>

      </div> },
      { id: 'profile', label: 'Hồ sơ', content: tab === 'profile' && <>
        {change ? <ProfileConsentPage key={change} id={change} ownerId={user.id} /> : <>
          {!editingProfile && card.status === 'ACTIVE' && <PendingProfileChanges cardId={card.id} />}
          <QueryView query={profile}>{(item) => editingProfile ? <OwnerProfileEditor cardId={card.id} status={card.status} profile={item}
            onCancel={() => setEditingProfile(false)} onCreated={(created) => {
              setEditingProfile(false)
              navigate(`/my-card/profile?change=${encodeURIComponent(created.id)}`)
            }} /> : <div className="space-y-4"><ProfileDetails profile={item} />
            {card.status === 'ACTIVE' && <button type="button" className="read-button" onClick={() => setEditingProfile(true)}>Sửa hồ sơ</button>}
          </div>}</QueryView>
        </>}
      </> },
      { id: 'pin', label: 'PIN & bảo mật', content: tab === 'pin' && (support ? <div className="mx-auto w-full max-w-2xl space-y-4">
        <Link className="read-link inline-flex min-h-11 items-center gap-2" to="/my-card/pin"><ArrowLeft size={17} aria-hidden="true" />PIN & bảo mật</Link>
        <section className="panel"><PinRecovery key={support} cardId={card.id} purpose={support} /></section>
      </div> : changingPin ? <div className="mx-auto w-full max-w-xl space-y-4">
        <Link className="read-link inline-flex min-h-11 items-center gap-2" to="/my-card/pin"><ArrowLeft size={17} aria-hidden="true" />PIN & bảo mật</Link>
        <section className="panel space-y-5">
        <h2 className="section-title">Đổi PIN</h2>
        {card.status === 'ACTIVE' && !pinChanged && pendingPinSince === undefined &&
          <PersonalCardFrame autoOpen flow="change-pin" id={card.id} label="Đổi PIN" reconcile={() => {
            setPendingPinSince(card.pin_changed_at)
            setConnect(false)
            checkPin(card.pin_changed_at)
          }} />}
        {pendingPinSince !== undefined && <>
          <InlineFeedback state="warning">Đang chờ backend xác nhận kết quả đổi PIN.</InlineFeedback>
          <button type="button" className="read-button" onClick={() => checkPin(pendingPinSince)}>Kiểm tra trạng thái PIN</button>
        </>}
        {pinChanged && <InlineFeedback state="success">Đã đổi PIN. Thẻ vẫn kết nối; dùng PIN mới cho lần xác thực tiếp theo.</InlineFeedback>}
      </section></div> : <PinAssistanceOptions includeChange />) },
    ]} />
  </>
}

function Expiry({ label, status, expires }: { label: string; status: Card['pin_status']; expires: number }) {
  return <p>{label} · <EpochTime seconds={expires} /> · <StatusBadge status={status} />{status === 'EXPIRING' && ' · Sắp hết hạn'}</p>
}
