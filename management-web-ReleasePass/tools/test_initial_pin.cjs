/* Exercise real frame assets with intercepted card APIs, never a live card/PIN. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
(async () => {
 const browser = await chromium.launch({channel:'msedge',headless:true});
 const results=[];
 try { for(const width of [1440,390]) {
  const context=await browser.newContext({viewport:{width,height:900}});
  const cid='RP-2026A-0001', changes=[];
  await context.route('http://127.0.0.1:8766/card-console/**', async route=>{
   const path=new URL(route.request().url()).pathname;
   let result={};
   if(path.endsWith('/auth/context')) result={user:{id:'fixture-owner',card_activation_required:true,is_admin:false}};
   if(path.endsWith('/connection/connect')) result={personalized:true,card_id:cid,user_id:'fixture-owner',retries:3};
   if(path.endsWith('/bridge/change-pin')) { changes.push(route.request().postDataJSON()); result={pin_changed:true}; }
   await route.fulfill({json:{result}});
  });
  try {
   const page=await context.newPage();
   await page.goto('http://127.0.0.1:5173/login');
   await page.setContent('<html><body style="margin:0"><iframe id="frame" style="border:0;width:100%;height:700px"></iframe></body></html>');
   await page.evaluate(cid=>{
    const frame=document.getElementById('frame');
    window.completed=false;
    addEventListener('message',e=>{
     if(e.source!==frame.contentWindow||e.origin!=='http://127.0.0.1:8766')return;
     if(e.data.status==='ready')frame.contentWindow.postMessage({type:'releasepass.bridge.authorize',version:1,flow:'change-pin',operation_id:cid,token:'test-only'},e.origin);
     if(e.data.status==='completed')window.completed=true;
    });
    frame.src='http://127.0.0.1:8766/frame/change-pin?op='+cid+'&presentation=compact';
   },cid);
   const f=page.frameLocator('#frame');
   await expect(f.locator('#old')).toBeVisible();
   await expect(f.locator('#old')).toHaveAttribute('placeholder','111111');
   await f.locator('#pin').fill('654321');await f.locator('#confirm').fill('654320');
   await f.locator('#submit').click();await expect(f.getByRole('status')).toContainText('PIN_CONFIRM_MISMATCH');
   expect(changes).toHaveLength(0);
   await f.locator('#pin').fill('654321');await f.locator('#confirm').fill('654321');
   await f.locator('#submit').click();
   await expect.poll(()=>page.evaluate(()=>window.completed)).toBe(true);
   expect(changes).toEqual([{old_pin:'111111',new_pin:'654321'}]);
   for(const id of ['old','pin','confirm'])await expect(f.locator('#'+id)).toHaveValue('');
   results.push({width,confirmation_checked:true,default_pin_applied_locally:true,pin_inputs_cleared:true});
  } finally {await context.close();}
 }} finally {await browser.close();}
 console.log(JSON.stringify({results}));
})().catch(e=>{console.error(e.message);process.exitCode=1;});
