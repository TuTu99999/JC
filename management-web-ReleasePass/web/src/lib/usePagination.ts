import { useState } from 'react'
import { PAGE_SIZE } from './pagination'

export function usePagination<T>(items: readonly T[], resetKey = '', size = PAGE_SIZE) {
  const [position, setPosition] = useState({ resetKey, page: 0 })
  const pageSize = Math.max(1, Math.floor(size) || 1)
  const last = Math.max(0, Math.ceil(items.length / pageSize) - 1)
  const page = position.resetKey === resetKey ? Math.min(position.page, last) : 0
  if (position.resetKey !== resetKey || position.page !== page) setPosition({ resetKey, page })
  const setPage = (next: number) => setPosition({ resetKey, page: Math.max(0, Math.min(next, last)) })
  return { page, pageSize, setPage, visible: items.slice(page * pageSize, (page + 1) * pageSize) }
}
