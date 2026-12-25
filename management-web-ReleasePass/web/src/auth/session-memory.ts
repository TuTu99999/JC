// Vite retains this object only across hot module replacements in the same
// document. JS never writes this token to browser storage or URLs. Full reload
// recovery uses an HttpOnly cookie set and validated only by the backend.
type MemorySession = { token: string | null; expiresAt: number }
export const memorySession: MemorySession = import.meta.hot?.data?.session ?? { token: null, expiresAt: 0 }
if (import.meta.hot?.data) {
  import.meta.hot.data.session = memorySession
  import.meta.hot.accept()
}
