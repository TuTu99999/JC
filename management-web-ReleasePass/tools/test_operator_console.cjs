const { chromium } = require('../web/node_modules/@playwright/test');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage();
    await page.goto(process.argv[2] + '/card-console');
    await page.getByLabel('Tài khoản', {exact:true}).fill('deployer');
    await page.getByLabel('Mật khẩu', {exact:true}).fill('test');
    await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();
    await page.getByRole('heading', {name:'Approver · Chạy triển khai lên Emulator',exact:true}).waitFor();
    assert.equal(await page.getByLabel('PIN hiện tại',{exact:true}).isVisible(),true);
    await page.getByLabel('Mã triển khai',{exact:true}).fill(process.argv[3]);
    await page.getByRole('button',{name:'Xem lượt triển khai',exact:true}).click();
    await page.getByText('Đã tải lượt triển khai. Kiểm tra thiết bị và xác nhận trước khi cài.',{exact:true}).waitFor();
    await page.getByLabel('Tôi xác nhận cài APK này lên thiết bị được chỉ định.',{exact:true}).check();
    await page.getByRole('button',{name:'Chạy triển khai lên Emulator',exact:true}).click();
    await page.getByText('Đã cài APK thành công và kiểm tra lại SHA-256 trên Emulator.',{exact:true}).waitFor();
    assert.equal(await page.getByRole('button',{name:'Chạy triển khai lên Emulator',exact:true}).isDisabled(),true);
    await page.getByRole('button',{name:'Đăng xuất',exact:true}).click();
    await page.getByRole('heading',{name:'Đăng nhập ứng dụng thẻ',exact:true}).waitFor();
    process.stdout.write('Deploying Approver browser: verified native evidence, prepare-owner binding, run, report and repeat prevention passed.\n');
  } finally { await browser.close(); }
})().catch(error=>{process.stderr.write(error.stack+'\n');process.exitCode=1;});
