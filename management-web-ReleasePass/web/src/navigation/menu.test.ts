import { expect, it } from 'vitest'
import { accounts, projects } from '@/mocks/seed'
import { buildMenu, type MenuLink } from './menu'

const cases = [
  ['admin', 0], ['dev1', 0], ['appr1', 0], ['dev_appr', 0],
  ['multi1', 0], ['multi1', 1], ['admin_appr', 0],
] as const

function routes(links: MenuLink[]): string[] {
  return links.flatMap(({ to, children }) => [to, ...routes(children ?? [])])
}

it.each(cases)('builds the menu for %s in project %i', (username, index) => {
  const user = accounts.find((item) => item.username === username)!
  const menu = buildMenu(user, projects[index].id)
  const allRoutes = menu.flatMap(({ links }) => routes(links))
  expect(new Set(allRoutes).size).toBe(allRoutes.length)
  expect(menu.map(({ title, links }) => [title, links.map(({ to, children }) =>
    children ? { to, children: routes(children) } : to)])).toMatchSnapshot()
})
