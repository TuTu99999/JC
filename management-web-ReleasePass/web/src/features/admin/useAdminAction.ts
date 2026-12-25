import { useRef, useState } from 'react'

export function useAdminAction() {
  const running = useRef(false)
  const [state, setState] = useState<{ pending: boolean; error: unknown; success?: boolean }>({ pending: false, error: null })
  async function run<T>(action: () => Promise<T>, saved?: (result: T) => void) {
    if (running.current) return
    running.current = true
    setState({ pending: true, error: null })
    try {
      const result = await action()
      setState({ pending: false, error: null, success: true })
      saved?.(result)
    } catch (error) { setState({ pending: false, error }) }
    finally { running.current = false }
  }
  return { ...state, run }
}

