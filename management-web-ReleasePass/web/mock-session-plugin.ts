// Development-only HTTP cookie support for the MSW browser acceptance tests.
// Kept in the Vite process so a document reload can restore its mock login.
import { randomUUID } from 'node:crypto'
import type { Plugin } from 'vite'

export function mockSessionPlugin(): Plugin {
  const sessions = new Map<string, { token: string; expires_at: number; user: unknown }>()
  const cookie = 'releasepass_mock_session'
  return {
    name: 'releasepass-mock-session',
    configureServer(server) {
      server.middlewares.use(async (request, response, next) => {
        if (request.url !== '/__mock/browser-session') { next(); return }
        const origin = `http://${request.headers.host}`
        if (!/^http:\/\/(127\.0\.0\.1|localhost):\d+$/.test(origin)
          || request.headers['x-releasepass-browser'] !== '1'
          || (request.headers.origin && request.headers.origin !== origin)
          || request.headers['sec-fetch-site'] === 'cross-site') {
          response.writeHead(403).end(); return
        }
        response.setHeader('Cache-Control', 'no-store')
        response.setHeader('Content-Type', 'application/json')
        const now = Math.floor(Date.now() / 1000)
        for (const [key, value] of sessions) if (value.expires_at <= now) sessions.delete(key)
        const id = request.headers.cookie?.split('; ').find((part) => part.startsWith(cookie + '='))?.slice(cookie.length + 1) ?? ''
        const clear = () => response.setHeader('Set-Cookie', `${cookie}=; Path=/__mock; Max-Age=0; HttpOnly; SameSite=Strict`)
        if (request.method === 'DELETE') {
          sessions.delete(id); clear(); response.writeHead(204).end(); return
        }
        if (request.method === 'GET') {
          const session = sessions.get(id)
          if (!session) { clear(); response.writeHead(401).end('{}'); return }
          response.end(JSON.stringify(session)); return
        }
        if (request.method !== 'POST') { response.writeHead(405).end(); return }
        try {
          let body = ''
          for await (const chunk of request) {
            body += String(chunk)
            if (body.length > 65536) { response.writeHead(413).end(); return }
          }
          const data = JSON.parse(body) as { token: string; expires_at: number; user: unknown }
          if (typeof data.token !== 'string' || !Number.isSafeInteger(data.expires_at) || !data.user) throw new Error('Invalid mock session')
          sessions.delete(id)
          const nextId = randomUUID()
          sessions.set(nextId, data)
          response.setHeader('Set-Cookie', `${cookie}=${nextId}; Path=/__mock; Max-Age=${Math.max(0, data.expires_at - now)}; HttpOnly; SameSite=Strict`)
          response.writeHead(204).end()
        } catch { response.writeHead(400).end('{}') }
      })
    },
  }
}
