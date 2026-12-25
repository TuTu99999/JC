import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { PinRecovery } from './PinRecovery'
const state=vi.hoisted(()=>({ status:'PENDING', purpose:'PIN_RESET' as 'PIN_RESET'|'PIN_UNLOCK', calls:[] as string[] }))
vi.mock('@/api/client',()=>({ apiJson:vi.fn(async(path:string)=>{
  state.calls.push(path)
  if(path.endsWith('recovery-capability'))return {supported:true,unlock_supported:true}
  if(path.includes('/decision')){state.status='APPROVED';return {id:'req'}}
  if(path.endsWith('/open'))return {id:'op',card_id:'card',expires_at:9999999999}
  return {items:[{id:'req',purpose:state.purpose,card_id:'card',owner_id:'owner',admin_id:null,reason:'Test',status:state.status,version:1,created_at:1,expires_at:9999999999}],has_more:false}
}) }))
vi.mock('@/bridge/BridgeFrame',()=>({BridgeFrame:({flow,onStatus}:{flow:string;onStatus:(v:{status:string})=>void})=><button onClick={()=>{state.status='COMPLETED';onStatus({status:'completed'})}}>{flow==='unlock-pin'?'Thực hiện mở khóa thẻ':'Nhập PIN trong ứng dụng thẻ'}</button>}))
afterEach(()=>{cleanup();state.status='PENDING';state.purpose='PIN_RESET';state.calls=[]})
function setup(admin=false,purpose:'PIN_RESET'|'PIN_UNLOCK'='PIN_RESET'){const cache=new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}});render(<QueryClientProvider client={cache}><MemoryRouter><PinRecovery cardId="card" admin={admin} purpose={purpose}/></MemoryRouter></QueryClientProvider>);return cache}
it('Admin only approves and never receives a PIN form or recovery frame',async()=>{
 const cache=setup(true)
 cache.setQueryData(['admin-overview'], {pending_recovery:1})
 fireEvent.click(await screen.findByRole('button',{name:'Duyệt đặt lại PIN'}))
 await screen.findByText('Đã duyệt')
 await waitFor(()=>expect(cache.getQueryState(['admin-overview'])?.isInvalidated).toBe(true))
 expect(state.calls.some(p=>p.endsWith('/decision'))).toBe(true)
 expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
 expect(screen.queryByRole('button',{name:'Tự đặt PIN mới'})).not.toBeInTheDocument()
 expect(screen.queryByRole('button',{name:'Nhập PIN trong ứng dụng thẻ'})).not.toBeInTheDocument()
 cache.clear()
})
it('Owner cannot approve and opens their own PIN frame only after approval',async()=>{
 state.status='APPROVED';const cache=setup()
 fireEvent.click(await screen.findByRole('button',{name:'Tự đặt PIN mới'}))
 fireEvent.click(await screen.findByRole('button',{name:'Nhập PIN trong ứng dụng thẻ'}))
 await screen.findByText('Đã đặt PIN mới. Hồ sơ và ảnh được giữ nguyên.')
 await waitFor(()=>expect(state.calls.some(p=>p.endsWith('/open'))).toBe(true))
 expect(state.calls.some(p=>p.endsWith('/decision'))).toBe(false)
 expect(screen.queryByLabelText(/PIN mới/)).not.toBeInTheDocument()
 cache.clear()
})

it('unlock is its own flow with no new PIN entry and an explicit keep-old-PIN result',async()=>{
 state.status='APPROVED';state.purpose='PIN_UNLOCK';const cache=setup(false,'PIN_UNLOCK')
 await screen.findByRole('region',{name:'Mở khóa thẻ'})
 expect(screen.queryByRole('button',{name:'Tự đặt PIN mới'})).not.toBeInTheDocument()
 fireEvent.click(await screen.findByRole('button',{name:'Tiếp tục mở khóa thẻ'}))
 fireEvent.click(await screen.findByRole('button',{name:'Thực hiện mở khóa thẻ'}))
 await screen.findByText('Đã mở khóa thẻ. Tiếp tục dùng PIN cũ; dữ liệu được giữ nguyên.')
 expect(screen.queryByLabelText(/PIN mới/)).not.toBeInTheDocument()
 cache.clear()
})
