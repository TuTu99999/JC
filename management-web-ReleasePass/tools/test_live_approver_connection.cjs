const fs=require('node:fs');
const {chromium,expect}=require('../web/node_modules/@playwright/test');
(async()=>{
 const entries=fs.readFileSync('.runtime/DEMO_ACCESS.txt','utf8').split(/\r?\n/).filter(l=>/password|mật khẩu|mat khau/i.test(l)&&l.includes(':'));
 if(entries.length!==1)throw Error('Stored demo credentials format needs inspection');
 const password=entries[0].slice(entries[0].lastIndexOf(':')+1).trim().replace(/^`|`$/g,'');
 const browser=await chromium.launch({channel:'msedge',headless:true});
 const context=await browser.newContext();let signedIn=false;
 try{
  const page=await context.newPage();await page.goto('http://127.0.0.1:5173/login');
  await page.getByLabel('Tên đăng nhập').fill('approver');await page.getByLabel('Mật khẩu',{exact:true}).fill(password);
  await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();
  await expect(page.getByRole('navigation',{name:'Điều hướng chính'})).toBeVisible();signedIn=true;
  await page.getByRole('navigation').getByRole('link',{name:'Thẻ của tôi',exact:true}).click();
  await expect(page.getByRole('tab',{name:'Biên nhận thẻ',exact:true})).toHaveCount(0);
  const response=page.waitForResponse(r=>r.url().includes('/card-console/connection/connect')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Kết nối thẻ',exact:true}).click();
  const result=await response;
  if(result.status()!==200){const data=await result.json();throw Error('Connect HTTP '+result.status()+' '+(data.detail?.code||data.error?.code||'unknown'));}
  await expect(page.getByText('Đã nhận diện thẻ của bạn',{exact:true})).toBeVisible();
  console.log(JSON.stringify({approver_web_connect:200,receipts_tab_removed:true,pin_entered:false}));
  await page.locator('summary').filter({hasText:'Tài khoản'}).click();
  await page.getByRole('button',{name:'Đăng xuất',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Đăng nhập',exact:true})).toBeVisible();signedIn=false;
 }finally{
  if(signedIn){const p=context.pages()[0];if(p){try{await p.locator('summary').filter({hasText:'Tài khoản'}).click();await p.getByRole('button',{name:'Đăng xuất',exact:true}).click();}catch{}}}
  await context.close();await browser.close();
 }
})().catch(e=>{console.error(e.message);process.exitCode=1;});
