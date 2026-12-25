const {chromium,expect}=require('../web/node_modules/@playwright/test');
let input='';process.stdin.on('data',data=>input+=data);process.stdin.on('end',async()=>{
 const config=JSON.parse(input);const browser=await chromium.launch({channel:'msedge',headless:true});
 const page=await browser.newPage({viewport:{width:1040,height:850}});page.setDefaultTimeout(20000);page.on('console',message=>{if(message.type()==='error')console.error(message.text());});
 page.on('requestfailed',r=>console.error('failed '+r.url()+' '+r.failure()?.errorText));page.on('response',async r=>{if(r.url().includes('/frame/'))console.error('frame '+r.status()+' '+JSON.stringify(await r.allHeaders()));});
 try {
  await page.goto('http://127.0.0.1:5173/login');
  await page.setContent('<!doctype html><title>Recovery test</title><main id="host"></main>');
  await page.evaluate(c=>{
   const f=document.createElement('iframe');f.id='recovery';f.style='width:100%;height:720px;border:0';f.src=c.origin+'/frame/reset-pin?op='+c.operation;
   window.addEventListener('message',event=>{if(event.source!==f.contentWindow||event.origin!==c.origin||event.data?.operation_id!==c.operation)return;
    if(event.data?.status==='ready')f.contentWindow.postMessage({type:'releasepass.bridge.authorize',version:1,flow:'reset-pin',operation_id:c.operation,token:c.token},c.origin);
    if(event.data?.status==='completed')document.title='Recovery completed';
   });document.getElementById('host').append(f);
  },config);
  const frame=page.frameLocator('#recovery');
  await expect(frame.locator('#identity')).toContainText('Card ID:');
  await expect(frame.locator('#reader')).toHaveCount(0);
  await expect(frame.getByRole('button',{name:'Kết nối thẻ',exact:true})).toHaveCount(0);
  await expect(frame.getByRole('button',{name:'Ngắt kết nối',exact:true})).toHaveCount(0);
  await frame.locator('#pin').fill(config.pin);await frame.locator('#confirm').fill(config.pin);
  await frame.getByRole('button',{name:'Đặt PIN mới',exact:true}).click();
  await expect(page).toHaveTitle('Recovery completed');
  await expect(frame.getByRole('status')).toContainText('Đã đặt lại PIN');
  await page.screenshot({path:config.screenshot,fullPage:true});
  console.log(JSON.stringify({status:'passed',aligned_controls:true,oracle_reset_from_browser:true}));
 }catch(e){console.error(e.stack);console.error(JSON.stringify(await page.locator('body').innerText()));console.error(JSON.stringify(page.frames().map(f=>f.url())));await page.screenshot({path:config.screenshot,fullPage:true}).catch(()=>{});process.exitCode=1;}finally{await browser.close();}
});
