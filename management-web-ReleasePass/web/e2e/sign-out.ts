import type { Page } from '@playwright/test'

export async function signOut(page: Page) {
  const button = page.getByRole('button', { name: 'Đăng xuất', exact: true })
  if (!await button.isVisible()) await page.getByRole('button', { name: 'Mở điều hướng' }).click()
  await button.click()
}
