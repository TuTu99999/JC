import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import { ReadTable } from '@/components/ReadUI'
import { DataTable } from './DataTable'
import { PaginatedItems } from './Pagination'

afterEach(cleanup)
const rows = Array.from({ length: 21 }, (_, i) => `Item ${i + 1}`)

describe.each(['read table', 'data table', 'timeline'] as const)('%s pagination', (kind) => {
  function list(items: string[], resetKey = '') {
    if (kind === 'read table') return <ReadTable label="Items" headings={['Name']} resetKey={resetKey}>
      {items.map((item) => <tr key={item}><td>{item}</td></tr>)}
    </ReadTable>
    if (kind === 'data table') return <DataTable label="Items" rows={items} resetKey={resetKey}
      rowKey={(row) => row} columns={[{ id: 'name', label: 'Name', render: (row) => row }]} />
    return <PaginatedItems label="Items" as="ol" resetKey={resetKey}>
      {items.map((item) => <li key={item}>{item}</li>)}
    </PaginatedItems>
  }
  function visible() {
    return within(screen.queryByRole('table', { name: 'Items' }) ?? screen.getByRole('list'))
  }
  it.each([0, 1, 10])('hides pagination for %i records', (count) => {
    render(list(rows.slice(0, count)))
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  })
  it('shows all 21 records once across three pages and returns to the first page', async () => {
    const user = userEvent.setup()
    render(list(rows))
    for (let page = 0; page < 3; page++) {
      const expected = rows.slice(page * 10, (page + 1) * 10)
      const cells = kind === 'timeline' ? visible().getAllByRole('listitem') : visible().getAllByRole('cell')
      expect(cells.map((cell) => cell.textContent)).toEqual(expected)
      if (page < 2) await user.click(screen.getByRole('button', { name: 'Trang sau' }))
    }
    expect(screen.getByRole('button', { name: 'Trang sau' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Trang trước' }))
    await user.click(screen.getByRole('button', { name: 'Trang trước' }))
    expect(visible().getByText('Item 1', { exact: true })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Trang trước' })).toBeDisabled()
  })
  it('resets for a changed filter and clamps when the last page disappears', async () => {
    const user = userEvent.setup()
    const view = render(list(rows, 'all'))
    await user.click(screen.getByRole('button', { name: 'Trang sau' }))
    view.rerender(list(rows, 'filtered'))
    expect(visible().getByText('Item 1', { exact: true })).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Trang sau' }))
    await user.click(screen.getByRole('button', { name: 'Trang sau' }))
    view.rerender(list(rows.slice(0, 11), 'filtered'))
    expect(visible().getByText('Item 11', { exact: true })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Trang sau' })).toBeDisabled()
    view.rerender(list(rows.slice(0, 10), 'filtered'))
    expect(visible().getByText('Item 1', { exact: true })).toBeVisible()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  })
})
