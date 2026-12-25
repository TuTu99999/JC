import { QueryClientProvider } from '@tanstack/react-query'
import { createQueryClient } from './lib/queryClient'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { isMockMode } from './config/features'
import { AuthProvider } from './auth/AuthProvider'
import { AppRoutes } from './routes'
import '@fontsource/be-vietnam-pro/400.css'
import '@fontsource/be-vietnam-pro/500.css'
import '@fontsource/be-vietnam-pro/600.css'
import '@fontsource/be-vietnam-pro/700.css'
import '@fontsource/be-vietnam-pro/800.css'
import './index.css'

async function start() {
  if (isMockMode) {
    const { worker } = await import('./mocks/browser')
    await worker.start({
      quiet: true,
      onUnhandledRequest(request, print) {
        if (new URL(request.url).pathname.startsWith('/api/')) print.error()
      },
    })
  }

  const container = document.getElementById('root')
  if (container === null) throw new Error('Missing application root')

  const queryClient = createQueryClient()
  createRoot(container).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AuthProvider><AppRoutes /></AuthProvider>
        </BrowserRouter>
      </QueryClientProvider>
    </StrictMode>,
  )
}

void start().catch(() => {
  const container = document.getElementById('root')
  if (container) container.textContent = 'Không thể khởi động ReleasePass.'
})
