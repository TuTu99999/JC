import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { developerApi } from '@/api/endpoints/developer'
import type { BridgeEvent } from '@/bridge/BridgeFrame'
import type { ReleaseRequest } from '@/types/phase-one'
import { DeveloperSubmitDialog } from './DeveloperSubmitDialog'

vi.mock('@/bridge/BridgeFrame', () => ({ BridgeFrame: ({ onStatus, flow }: {
  onStatus: (event: BridgeEvent) => void; flow: string
}) => <button onClick={() => onStatus({ status: 'completed' })}>Local frame {flow}</button> }))

const request = { id: 'request', project_id: 'project', revision: 1, status: 'DRAFT' } as ReleaseRequest
const prepared = { id: 'operation', request_id: request.id, revision: 1, action: 'submit' as const,
  card_id: 'card', expires_at: 1000, descriptor: { package_name: 'com.example', version_name: '2.0', reason: 'New version' } }
const evidence = { operation_id: 'operation', developer_id: 'dev', card_id: 'card', key_version: 1,
  descriptor_hash: 'a'.repeat(64), confirmed_at: 900 }

beforeEach(() => {
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true, value(this: HTMLDialogElement) { this.open = true },
  })
  vi.spyOn(developerApi, 'prepareSubmission').mockResolvedValue(prepared)
})
afterEach(() => { cleanup(); vi.restoreAllMocks() })

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={client}><DeveloperSubmitDialog request={request} action="submit" onClose={vi.fn()} /></QueryClientProvider>)
}

it('shows success only after backend confirms the matching Developer proof', async () => {
  vi.spyOn(developerApi, 'request').mockResolvedValue({ ...request, status: 'PENDING_APPROVAL', developer_confirmation: evidence })
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Local frame submit-release' }))
  expect(await screen.findByText('Đã ký xác nhận và gửi duyệt.')).toBeInTheDocument()
  expect(document.querySelector('input')).toBeNull()
})

it.each(['missing', 'different'])('does not trust a completed frame event with %s backend evidence', async (kind) => {
  vi.spyOn(developerApi, 'request').mockResolvedValue({ ...request, status: 'PENDING_APPROVAL',
    developer_confirmation: kind === 'missing' ? null : { ...evidence, operation_id: 'another' } })
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Local frame submit-release' }))
  expect(await screen.findByText('Đang đối soát. Kiểm tra trạng thái yêu cầu trước khi thử lại.')).toBeInTheDocument()
  expect(screen.queryByText('Đã ký xác nhận và gửi duyệt.')).not.toBeInTheDocument()
})

it('explains when a Developer has no active card and never opens the PIN frame', async () => {
  vi.mocked(developerApi.prepareSubmission).mockRejectedValue(new ApiError(409, 'DEVELOPER_CARD_REQUIRED', 'Missing card'))
  show()
  expect(await screen.findByText('Bạn cần thẻ Developer còn hiệu lực để gửi duyệt.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Local frame submit-release' })).not.toBeInTheDocument()
})
