import { createContext, useContext } from 'react'
import type { BridgeEvent } from './BridgeFrame'

export const CardConnectionContext = createContext<{
  connection: BridgeEvent | undefined
  updateConnection: (event: BridgeEvent | undefined) => void
  disconnect: () => void
}>({ connection: undefined, updateConnection: () => undefined, disconnect: () => undefined })

export const useCardConnection = () => useContext(CardConnectionContext)
