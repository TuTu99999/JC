/* Exercise the real frame script: only a unique Oracle reader may connect. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const vm=require('node:vm');
const source=readFileSync(join(__dirname,'oracle_bridge/frame_assets/frame.js'),'utf8');
const oracle='Oracle Java Card PCSC Reader 0';
async function open(readers, compact=false){
 const elements=new Map(), calls=[], listeners=new Map();
 const element=id=>{
  if(!elements.has(id))elements.set(id,{textContent:'',hidden:false,disabled:false,value:'',replaceChildren(){},add(){}});
  return elements.get(id);
 };
 const parent={postMessage(){}};
 vm.runInNewContext(source,{
  location:{pathname:'/frame/connect',search:'?op=test'+(compact?'&presentation=compact':'')},URLSearchParams,parent,
  document:{body:{classList:{add(){}}},getElementById:element,querySelector:element,querySelectorAll:()=>[]},
  ResizeObserver:class{observe(){}},
  window:{addEventListener:(name,listener)=>listeners.set(name,listener)},
  fetch:async(url,options)=>{
   calls.push({url,body:options.body&&JSON.parse(options.body)});
   const result=url.endsWith('auth/context')?{user:{is_admin:!compact}}
    :url.endsWith('virtual-cards/list')?{slots:[],active:'original'}
    :url.endsWith('bridge/readers')?{readers}
    :url.endsWith('bridge/session')?{personalized:true,card_id:'test',user_id:'owner',retries:3}
    :url.endsWith('bridge/connect')?{personalized:false,retries:3}:{};
   const ok=compact||!url.endsWith('bridge/session');
   return {ok,json:async()=>ok?{result}:{detail:{code:'NOT_CONNECTED'}}};
  },
 });
 listeners.get('message')({source:parent,origin:'http://127.0.0.1:5173',data:{
  type:'releasepass.bridge.authorize',version:1,flow:'connect',operation_id:'test',token:'test-only',
 }});
 await new Promise(setImmediate);
 return{element,calls};
}
test('auto-connects the unique Oracle reader even when JCIDE is first',async()=>{
 const {element,calls}=await open(['JCIDE Virtual Reader 0',oracle]);
 assert.deepEqual(calls.find(c=>c.url.endsWith('bridge/connect')).body,{reader:oracle});
 assert.equal(element('status').textContent,'Đã kết nối thẻ trống.');
});
test('never falls back to JCIDE when Oracle is absent',async()=>{
 const {element,calls}=await open(['JCIDE Virtual Reader 0']);
 assert.match(element('status').textContent,/ORACLE_READER_NOT_FOUND/);
 assert.equal(calls.some(c=>c.url.endsWith('bridge/connect')),false);
});
test('does not choose an arbitrary card when multiple Oracle readers exist',async()=>{
 const {element,calls}=await open([oracle,'Oracle Java Card PCSC Reader 1']);
 assert.match(element('status').textContent,/ORACLE_READER_AMBIGUOUS/);
 assert.equal(calls.some(c=>c.url.endsWith('bridge/connect')),false);
});
test('both shared UIs remove reader selection and keep distinct card-image selection',()=>{
 const frame=readFileSync(join(__dirname,'oracle_bridge/frame_assets/index.html'),'utf8');
 const console=readFileSync(join(__dirname,'oracle_bridge/console_assets/index.html'),'utf8');
 assert.doesNotMatch(frame,/id="reader"/);assert.doesNotMatch(console,/id="reader"/);
 assert.doesNotMatch(frame,/id="connect"|id="cancel"/);
 assert.match(frame,/id="slot"/);assert.match(console,/id="virtual-card-select"/);
});
test('personal read form uses existing connection and hides Oracle header, identity, APDU and redundant status',async()=>{
 const {element,calls}=await open([oracle],true);
 assert.equal(element('.frame-heading').hidden,true);
 assert.equal(element('.reader-section').hidden,true);
 assert.equal(element('.apdu').hidden,true);
 assert.equal(element('status').hidden,true);
 assert.equal(element('form').hidden,false);
 assert.equal(calls.some(c=>c.url.endsWith('bridge/connect')),false);
});
