/* Real local recovery frame with intercepted APIs; never touches a user's card. */
const {chromium,expect}=require('../web/node_modules/@playwright/test');
const {randomUUID}=require('node:crypto');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});const results=[];
 try{for(const width of [1440,390]){
  const context=await browser.newContext({viewport:{width,height:900}});const op=randomUUID(),calls=[];
  await context.route('http://127.0.0.1:8766/card-console/**',async route=>{
   const path=new URL(route.request().url()).pathname;let result={};
   if(path.endsWith('/auth/context'))result={user:{id:'test-owner',is_admin:false}};
   if(path.includes('/pin-reset-context/'))result={id:op,card_id:'RP-2026A-0001',resume_only:false};
   if(path.endsWith('/connection/connect'))result={personalized:true,card_id:'RP-2026A-0001',user_id:'test-owner',retries:0};
   if(path.endsWith('/pin-reset')){calls.push(route.request().postDataJSON());result={reset:true};}
   await route.fulfill({json:{result}});
  });
  try{const page=await context.newPage();await page.goto('http://127.0.0.1:5173/login');
   await page.setContent('<html><body style="margin:0"><iframe id="frame" style="border:0;width:100%;height:700px"></iframe></body></html>');
   await page.evaluate(op=>{const f=document.getElementById('frame');window.messages=[];
    addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='http://127.0.0.1:8766')return;window.messages.push(e.data);
     if(e.data.status==='ready')f.contentWindow.postMessage({type:'releasepass.bridge.authorize',version:1,flow:'reset-pin',operation_id:op,token:'synthetic-ui-session'},e.origin);
    });f.src='http://127.0.0.1:8766/frame/reset-pin?op='+op+'&presentation=compact';
   },op);
   const f=page.frameLocator('#frame');await expect(f.locator('#pin')).toBeVisible();await expect(f.locator('#old')).toBeHidden();
   await f.locator('#pin').fill('654321');await f.locator('#confirm').fill('654320');await f.locator('#submit').click();
   await expect(f.getByRole('status')).toContainText('PIN_CONFIRM_MISMATCH');expect(calls).toHaveLength(0);
   await f.locator('#pin').fill('654321');await f.locator('#confirm').fill('654321');await f.locator('#submit').click();
   await expect.poll(()=>page.evaluate(()=>window.messages.some(m=>m.status==='completed'))).toBe(true);
   expect(calls).toEqual([{operation_id:op,pin:'654321',restart:true}]);
   expect(await page.evaluate(()=>JSON.stringify(window.messages).includes('654321'))).toBe(false);
   await expect(f.locator('#pin')).toHaveValue('');await expect(f.locator('#confirm')).toHaveValue('');
   results.push({width,owner_enters_pin_locally:true,pin_absent_from_parent_messages:true,confirmation_checked:true});
  }finally{await context.close();}
 }}finally{await browser.close();}console.log(JSON.stringify({results}));
})().catch(e=>{console.error(e.message);process.exitCode=1;});
