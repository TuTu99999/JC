import type { Me, LoginResponse } from '@/types/phase-one'

type SavedSession = LoginResponse & { user: Me }
const mockBrowser = import.meta.env.MODE === 'mock'

export async function saveBrowserSession(request: Request, session: SavedSession) {
  if (!mockBrowser || request.headers.get('X-ReleasePass-Browser') !== '1') return
  const response = await fetch('/__mock/browser-session', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'X-ReleasePass-Browser': '1', 'Content-Type': 'application/json' },
    body: JSON.stringify(session),
  })
  if (!response.ok) throw new Error('Mock browser session unavailable')
}

export async function restoreBrowserSession(request: Request): Promise<SavedSession | null> {
  if (!mockBrowser || request.headers.get('X-ReleasePass-Browser') !== '1') return null
  const response = await fetch('/__mock/browser-session', {
    credentials: 'same-origin', headers: { 'X-ReleasePass-Browser': '1' },
  })
  return response.ok ? response.json() as Promise<SavedSession> : null
}

export async function clearBrowserSession(request: Request) {
  if (!mockBrowser || request.headers.get('X-ReleasePass-Browser') !== '1') return
  await fetch('/__mock/browser-session', {
    method: 'DELETE', credentials: 'same-origin', headers: { 'X-ReleasePass-Browser': '1' },
  })
}
