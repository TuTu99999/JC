import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router-dom'
import { accounts } from '@/mocks/seed'
import { AccountPage } from './AccountPage'

afterEach(cleanup)

it('shows the compact account card and pages 21 assigned projects without duplicates', () => {
  const base = accounts.find((user) => user.username === 'appr1')!
  const projects = Array.from({ length: 21 }, (_, i) => ({ ...base.projects[0], project_id: `project-${i}`,
    project_name: `Dự án ${String(i + 1).padStart(2, '0')}` }))
  render(<MemoryRouter><Routes><Route element={<Outlet context={{ user: { ...base, projects } }} />}>
    <Route index element={<AccountPage />} />
  </Route></Routes></MemoryRouter>)
  expect(screen.getByRole('heading', { name: base.username })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Đổi mật khẩu' })).toBeVisible()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  const region = screen.getByRole('region', { name: 'Quyền truy cập của tôi' })
  const visited: string[] = []
  for (const size of [10, 10, 1]) {
    const items = within(region).getAllByRole('listitem')
    expect(items).toHaveLength(size)
    visited.push(...items.map((item) => item.textContent!))
    const next = within(region).getByRole('button', { name: 'Trang sau' })
    if (size === 1) expect(next).toBeDisabled(); else fireEvent.click(next)
  }
  expect(new Set(visited).size).toBe(21)
})
