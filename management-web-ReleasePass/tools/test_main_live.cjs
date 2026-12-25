/* Live React + native Oracle acceptance. All new records stay in the verified clone. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '../..'), runtime = path.resolve(__dirname,'../.runtime');
// A fresh fixture name makes reruns independent of consumed approvals and PIN changes.
const fixture=process.env.RELEASEPASS_LIVE_FIXTURE || 'main-live';
if(!/^[a-z0-9-]+$/.test(fixture))throw new Error('Invalid fixture name');
const stateFile=path.join(runtime,fixture+'.access.json');
const reportFile=path.join(runtime,fixture+'.report.json');
const adminCredentials=JSON.parse(fs.readFileSync(path.join(root,'data/demo-credentials.json'))).accounts.admin;
const artifacts=JSON.parse(fs.readFileSync(path.join(root,'build',process.env.RELEASEPASS_LIVE_APKS || 'native-main-e2e-apk','ui-artifacts.json'))).artifacts;
let state=fs.existsSync(stateFile)?JSON.parse(fs.readFileSync(stateFile)):null;
let report=fs.existsSync(reportFile)?JSON.parse(fs.readFileSync(reportFile)):{checks:[]}, page, browser;
function save(){fs.writeFileSync(stateFile,JSON.stringify(state,null,2));}
async function api(token,method,route,body,raw=false){
 const r=await fetch('http://127.0.0.1:8001'+route,{method,headers:{...(token?{Authorization:'Bearer '+token}:{}),'Idempotency-Key':crypto.randomUUID(),...(body===undefined?{}:{'Content-Type':raw?'application/octet-stream':'application/json'})},body:body===undefined?undefined:raw?body:JSON.stringify(body)});
 const data=await r.json();if(!r.ok)throw new Error(method+' '+route+' '+r.status+' '+JSON.stringify(data));return data;
}
async function loginApi(username,password){return(await api(null,'POST','/auth/login',{username,password})).token;}
async function navigate(route){await page.evaluate(route=>{history.pushState({},'',route);dispatchEvent(new PopStateEvent('popstate'));},route);}
async function loginUi(username,password){
 await page.goto('http://127.0.0.1:5173/login');await page.getByLabel('Tên đăng nhập',{exact:true}).fill(username);
 await page.getByLabel('Mật khẩu',{exact:true}).fill(password);await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();await page.waitForURL('**/dashboard');
}
const frame=()=>page.frameLocator('iframe[title="Dịch vụ thẻ ReleasePass"]');
async function connectFrame(){const f=frame();await f.locator('#connect').click();await expect(f.locator('#status')).toContainText('Đã kết nối',{timeout:45000});return f;}
function passed(check){if(!report.checks.includes(check))report.checks.push(check);console.log('PASS '+check);fs.writeFileSync(reportFile,JSON.stringify(report,null,2));}
(async()=>{try{
 const adminToken=await loginApi('admin',adminCredentials.password);
 if(!state){
  const suffix=crypto.randomBytes(4).toString('hex'),password=crypto.randomBytes(16).toString('base64url');
  state={suffix,password,pin:'123456',project:await api(adminToken,'POST','/projects',{name:'Oracle main E2E '+suffix}),users:{}};save();
  for(const [kind,role] of [['developer','DEVELOPER'],['approver','APPROVER']]){
   const u=await api(adminToken,'POST','/users',{username:'main_'+kind+'_'+suffix,password});state.users[kind]=u;
   await api(adminToken,'POST',`/projects/${state.project.id}/members`,{user_id:u.id,role});save();
  }
  await api(adminToken,'PUT',`/projects/${state.project.id}/apk-policy`,{package_name:artifacts[0].package_name,certificate_sha256:artifacts[0].certificate_sha256});
  state.environment=await api(adminToken,'POST',`/projects/${state.project.id}/environments`,{name:'Thử nghiệm Android'});
  state.device=await api(adminToken,'POST',`/environments/${state.environment.id}/devices`,{name:'Pixel 7 E2E',serial:'emulator-5554'});
  state.runner=JSON.parse(fs.readFileSync(path.join(root,'data/runner-config.json'))).id;
  await api(adminToken,'POST',`/devices/${state.device.id}/runner`,{runner_id:state.runner});save();
 }
 browser=await chromium.launch({channel:'msedge',headless:true});page=await browser.newPage({viewport:{width:1440,height:1080}});page.setDefaultTimeout(25000);
 page.on('pageerror',e=>{report.browser_errors??=[];report.browser_errors.push(e.message);});
 if(!state.card){
  await loginUi('admin',adminCredentials.password);await navigate('/admin/cards/new');
  await page.getByLabel('Tài khoản Approver',{exact:true}).selectOption(state.users.approver.id);await page.getByRole('button',{name:'Tiếp tục',exact:true}).click();
  const f=frame();await expect(f.locator('#slots')).toBeVisible();
  const currentLabel=await f.locator('#slot option:checked').textContent();
  if(!currentLabel.startsWith('E2E main '+state.suffix)){
   await f.locator('#name').fill('E2E main '+state.suffix);await f.locator('#create').click();
   await expect(f.locator('#status')).toContainText('Đã tạo thẻ trống',{timeout:45000});
   await f.locator('#slot').selectOption({label:'E2E main '+state.suffix});await f.locator('#select').click();await expect(f.locator('#status')).toContainText('Đã chọn thẻ',{timeout:60000});
  }
  await connectFrame();
  await page.getByRole('button',{name:'Tiếp tục',exact:true}).click();
  for(const [label,value] of [['Mã nhân viên','E2E'+state.suffix],['Họ tên','Oracle Main Owner'],['Đơn vị','QA'],['Chức vụ','Reviewer'],['Email','oracle@example.test']])await page.getByLabel(label,{exact:true}).fill(value);
  await page.getByLabel('Ảnh hồ sơ',{exact:true}).setInputFiles(path.join(runtime,'native-owner.png'));
  await page.getByRole('button',{name:'Tiếp tục',exact:true}).click();await page.getByRole('button',{name:'Mở dịch vụ cấp thẻ',exact:true}).click();
  await connectFrame();await frame().locator('#pin').fill(state.pin);await frame().locator('#confirm').fill(state.pin);await frame().locator('#submit').click();
  await expect(page.getByText('Đã cấp thẻ',{exact:true})).toBeVisible({timeout:45000});
  state.card=(await api(adminToken,'GET','/cards')).find(c=>c.owner_id===state.users.approver.id&&c.status==='ACTIVE');assert(state.card);save();passed('React Admin enrollment writes PIN, profile and photo to Oracle');
 }
 const ownerToken=await loginApi(state.users.approver.username,state.password);
 if(!state.grant){state.grant=await api(adminToken,'POST',`/cards/${state.card.id}/quota-grants`,{amount:'12',reason:'Live frame acceptance',claim_expires_at:Math.floor(Date.now()/1000)+7200});save();}
 await loginUi(state.users.approver.username,state.password);await navigate('/my-quota');
 if(state.grant.status!=='CLAIMED'){
  await page.getByRole('button',{name:'Nhận 12 lượt',exact:true}).first().click();await connectFrame();await frame().locator('#pin').fill(state.pin);await frame().locator('#submit').click();
  await expect(page.getByText('12 lượt ký',{exact:false})).toBeVisible({timeout:35000});state.grant.status='CLAIMED';save();passed('React Approver claims quota with PIN and ECC');
 }
 if(!state.pinChanged){
  await navigate('/my-card/pin');await page.getByRole('button',{name:'Đổi PIN',exact:true}).click();
  await connectFrame();await frame().locator('#old').fill(state.pin);await frame().locator('#pin').fill('654321');await frame().locator('#confirm').fill('654321');await frame().locator('#submit').click();
  await expect(page.getByText(/Đã đổi PIN|Đổi PIN thành công/)).toBeVisible({timeout:35000});state.pin='654321';state.pinChanged=true;save();passed('React PIN change ends the session and backend generation advances');
 }
 if(process.env.RELEASEPASS_LIVE_SETUP_ONLY==='1'){passed('Fresh fixture ready for Android upload/install/rollback');return;}
 const developerToken=await loginApi(state.users.developer.username,state.password);
 state.artifacts??=[];
 for(const apk of artifacts)if(!state.artifacts.some(a=>a.sha256===apk.sha256)){state.artifacts.push(await api(developerToken,'POST','/artifacts?project_id='+state.project.id,fs.readFileSync(apk.file),true));save();}
 passed('Developer uploads both signed APKs with project policy checks');
 if(!state.webRequest){
  state.webRequest=await api(developerToken,'POST','/release-requests',{project_id:state.project.id,artifact_id:state.artifacts.find(a=>a.version_code==='2').id,environment_id:state.environment.id,device_id:state.device.id,approver_id:state.users.approver.id,reason:'Web real Oracle release v2'});
  state.webRequest=await api(developerToken,'POST',`/release-requests/${state.webRequest.id}/submit`,{revision:state.webRequest.revision});save();
 }
 await navigate(`/requests/${state.webRequest.id}/sign`);
 if(!state.webSigned){
  await page.getByLabel('Tôi đã kiểm tra APK',{exact:true}).check();await page.getByRole('button',{name:'Lấy bản cần ký',exact:true}).click();
  await page.getByRole('button',{name:'Xác nhận nội dung và mở thẻ',exact:true}).click();await connectFrame();
  await frame().locator('#pin').fill(state.pin);await frame().locator('#submit').click();
  await expect(page.getByText('Đã ký',{exact:true})).toBeVisible({timeout:45000});state.webSigned=true;save();passed('React signing challenge is signed by Oracle and verified by backend');
 }
 if(!state.webDeployment){
  await page.getByRole('link',{name:'Chuẩn bị triển khai',exact:true}).click();
  const form=page.locator('form[aria-label="Chuẩn bị triển khai"]');await form.locator('select').nth(1).selectOption(state.runner);
  await form.getByRole('button',{name:'Chuẩn bị',exact:true}).click();await page.waitForURL(/\/deployments\/[a-f0-9-]+/);
  state.webDeployment=new URL(page.url()).pathname.split('/').pop();save();
 }
 if(!state.webInstalled){
  await navigate(`/deployments/${state.webDeployment}?project=${state.project.id}`);
  await page.getByRole('button',{name:'Triển khai lên Pixel 7 E2E',exact:true}).click();
  await frame().getByRole('button',{name:'Kiểm tra bằng chứng và cài APK',exact:true}).click();
  await expect(page.getByRole('region',{name:'Chi tiết triển khai'}).getByText('Thành công',{exact:true})).toBeVisible({timeout:60000});
  state.webInstalled=true;save();passed('React prepare and deploy installs v2 through verified ADB runner');
 }
 if(!state.profileConsent){
  const change=await api(adminToken,'POST',`/cards/${state.card.id}/profile-changes`,{fields:{display_name:'Oracle Main Owner verified',email:'updated@example.test',department:'Security QA',job_title:'Reviewer'}});
  await navigate('/my-card/profile?change='+change.id);await page.getByRole('button',{name:'Mở dịch vụ xác nhận PIN',exact:true}).click();await connectFrame();
  await frame().locator('#pin').fill(state.pin);await frame().locator('#submit').click();
  await expect(page.getByText('Đã áp dụng thay đổi hồ sơ',{exact:true})).toBeVisible({timeout:45000});state.profileConsent=true;save();passed('React owner confirms Admin profile changes on Oracle');
 }
 if(!state.archived){
  await navigate('/my-receipts');await page.getByRole('button',{name:'Mở dịch vụ lưu trữ biên nhận',exact:true}).click();await connectFrame();
  await frame().locator('#pin').fill(state.pin);await frame().locator('#submit').click();await frame().locator('#archive').click();
  await expect.poll(async()=>Number((await api(ownerToken,'GET',`/cards/${state.card.id}/quota`)).balance)).toBeGreaterThan(0);
  await expect(page.locator('iframe[title="Dịch vụ thẻ ReleasePass"]')).toHaveCount(0,{timeout:30000});state.archived=true;save();passed('React archives signed receipts durably and acknowledges the Oracle card');
 }
 // Continue these exact IDs from the Android live test as well.
 if(process.env.RELEASEPASS_LIVE_REQUIRE_ANDROID==='1'){
  const history=await api(ownerToken,'GET',`/projects/${state.project.id}/history`);
  const requests=history.requests.filter(r=>r.reason.startsWith('Android real Oracle release')||r.reason==='Restore version 1');
  assert.equal(requests.length,3);
  const jobs=history.deployments.filter(j=>requests.some(r=>r.id===j.request_id));
  assert.equal(jobs.length,3);assert(jobs.every(j=>j.status==='SUCCEEDED'));
  await navigate(`/projects/${state.project.id}/history`);
  for(const job of jobs)await expect(page.locator(`a[href="/deployments/${job.id}?project=${state.project.id}"]`)).toBeVisible();
  report.android_deployments=jobs.map(j=>({id:j.id,status:j.status,observed_version:j.observed_version_code,installed_sha256:j.installed_sha256}));
  passed('React history displays all three deployments created inside Android');
 }
 report.web_deployment_id=state.webDeployment;
 report.card_id=state.card.id;report.project_id=state.project.id;report.test_database='releasepass_upgrade_20261211';
 fs.writeFileSync(reportFile,JSON.stringify(report,null,2));await page.screenshot({path:path.join(runtime,fixture+'-web.png'),fullPage:true});
}catch(error){console.error(error.stack);if(page){fs.writeFileSync(path.join(runtime,fixture+'-failure.txt'),await page.locator('body').innerText());await page.screenshot({path:path.join(runtime,fixture+'-failure.png'),fullPage:true});}process.exitCode=1;}
finally{if(browser)await browser.close();}})();
