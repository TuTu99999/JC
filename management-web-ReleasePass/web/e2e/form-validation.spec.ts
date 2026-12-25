import { expect, test, type Page } from '@playwright/test'
import { signOut } from './sign-out'

async function login(page: Page, username: string) {
  await page.goto('/login')
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
}

async function navigate(page: Page, label: string) {
  const item = page.getByRole('navigation').getByRole('link', { name: label, exact: true })
  if (!await item.isVisible()) await page.getByRole('button', { name: 'Mở điều hướng' }).click()
  await item.click()
}

for (const width of [1440, 390]) {
  test(`account and profile errors stay beside their fields at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 })
    await login(page, 'admin')
    await navigate(page, 'Người dùng')
    await page.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click()
    const account = page.getByRole('dialog', { name: 'Tạo tài khoản', exact: true })
    await account.getByLabel('Tên đăng nhập', { exact: true }).fill('   ')
    await account.getByLabel('Mật khẩu', { exact: true }).fill('long-password')
    await account.getByLabel('Nhập lại mật khẩu', { exact: true }).fill('long-password')
    await account.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click()
    await expect(account.getByLabel('Tên đăng nhập', { exact: true })).toHaveAttribute('aria-invalid', 'true')
    await expect(account.getByLabel('Tên đăng nhập', { exact: true })).toBeFocused()
    await account.getByLabel('Tên đăng nhập', { exact: true }).fill('bad name')
    await account.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click()
    await expect(account.getByText('Chỉ dùng chữ không dấu, số và dấu . _ -; bắt đầu bằng chữ hoặc số.')).toBeVisible()
    await account.getByLabel('Tên đăng nhập', { exact: true }).fill('appr1')
    await account.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click()
    await expect(account.getByText('Tên đăng nhập đã được sử dụng.')).toBeVisible()
    await expect(account.getByLabel('Tên đăng nhập', { exact: true })).toBeFocused()
    await page.keyboard.press('Escape')
    await signOut(page)
    await login(page, 'appr1')
    await navigate(page, 'Thẻ của tôi')
    await page.getByRole('tab', { name: 'Hồ sơ', exact: true }).click()
    await page.getByRole('button', { name: 'Sửa hồ sơ', exact: true }).click()
    const card = page.getByRole('region', { name: 'Sửa hồ sơ của tôi', exact: true })
    await card.getByLabel('Họ tên', { exact: true }).fill('ấ'.repeat(43))
    await card.getByLabel('Email', { exact: true }).fill('bad-email')
    await expect(card.getByRole('button', { name: 'Xem trước thay đổi', exact: true })).toHaveCount(0)
    await card.getByRole('button', { name: 'Tiếp tục', exact: true }).click()
    await expect(card.getByLabel('Họ tên', { exact: true })).toHaveAttribute('aria-invalid', 'true')
    await expect(card.getByText('Tối đa 128 byte UTF-8 khi lưu lên thẻ; hãy rút gọn.')).toBeVisible()
    await expect(card.getByLabel('Email', { exact: true })).toHaveAttribute('aria-invalid', 'true')
    await page.screenshot({ path: `../.runtime/validation-profile-${width}.png`, fullPage: true })
    await card.getByLabel('Họ tên', { exact: true }).fill('Phạm Khắc Tú')
    await card.getByLabel('Email', { exact: true }).fill('tu@example.test')
    await card.getByRole('button', { name: 'Tiếp tục', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Xác nhận cập nhật hồ sơ', exact: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
  })

  test(`APK rejects empty and wrong-extension files beside the input at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 })
    await login(page, 'dev1')
    await navigate(page, 'Kho APK')
    await page.getByRole('button', { name: 'Tải APK', exact: true }).click()
    const file = page.getByLabel('Tệp APK', { exact: true })
    for (const [name, buffer] of [['empty.apk', Buffer.alloc(0)], ['wrong.txt', Buffer.from('wrong')]] as const) {
      await file.setInputFiles({ name, mimeType: 'application/octet-stream', buffer })
      await page.getByRole('button', { name: 'Tải lên', exact: true }).click()
      await expect(file).toHaveAttribute('aria-invalid', 'true')
      await expect(page.getByText('Chọn một tệp .apk hợp lệ.', { exact: true })).toBeVisible()
    }
  })
}
