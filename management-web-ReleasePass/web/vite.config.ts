import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { fileURLToPath, URL } from 'node:url'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'
import { mockSessionPlugin } from './mock-session-plugin'

function mockBridge() {
  return {
    name: 'releasepass-mock-bridge',
    configureServer(server: import('vite').ViteDevServer) {
      const html = readFileSync(new URL('./src/mocks/bridge-frame.html', import.meta.url), 'utf8')
      const statusHtml = readFileSync(new URL('./src/mocks/status-frame.html', import.meta.url), 'utf8')
      server.middlewares.use((request, response, next) => {
        const pathname = request.url?.split('?')[0] ?? ''
        if (!pathname.startsWith('/mock-bridge/frame/')) { next(); return }
        if (!/^\/mock-bridge\/frame\/(status|reset-pin|unlock-pin|connect|enroll|sign|submit-release|revoke-approval|claim-quota|change-pin|profile-consent)$/.test(pathname)) {
          response.writeHead(404).end()
          return
        }
        response.writeHead(200, {
          'Content-Type': 'text/html; charset=utf-8',
          'Cache-Control': 'no-store',
          'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'",
        }).end(pathname.endsWith('/status') ? statusHtml : html)
      })
    },
  }
}

export default defineConfig(({ mode }) => ({
  define: ['mock', 'real'].includes(mode) ? { 'import.meta.env.VITE_API_MODE': JSON.stringify(mode) } : {},
  plugins: [react(), tailwindcss(), ...(mode === 'mock' ? [mockBridge(), mockSessionPlugin()] : [])],
  assetsInclude: ['**/*.apk'],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: {
    host: '127.0.0.1',
    fs: ['mock', 'test'].includes(mode) || loadEnv(mode, process.cwd()).VITE_API_MODE === 'mock'
      ? { allow: [
        fileURLToPath(new URL('.', import.meta.url)),
        fileURLToPath(new URL('../backend/tests/fixtures/apk', import.meta.url)),
      ] }
      : undefined,
    proxy: {
      '/api': {
        target: loadEnv(mode, process.cwd()).VITE_BACKEND_PROXY || 'http://127.0.0.1:8000',
        rewrite: (path) => path.replace(/^\/api(?=\/|\?|$)/, ''),
      },
    },
  },
  test: { include: ['src/**/*.{test,spec}.{ts,tsx}'], environment: 'jsdom', setupFiles: ['./src/test/setup.ts'] },
}))
