// Trusted verification outside the generated adapter. No model-produced validation is accepted.
import fs from 'node:fs';import path from 'node:path';import http from 'node:http';
import {createRequire}from'node:module';const require=createRequire(import.meta.url),{chromium}=require('/opt/ui-check/node_modules/playwright');
const {PNG}=require('/opt/ui-check/node_modules/playwright-core/lib/utilsBundle.js');
function pixelsEqual(before,after){
 if(before.equals(after))return true;
 const a=PNG.sync.read(before),b=PNG.sync.read(after);if(a.width!==b.width||a.height!==b.height)return false;
 let rounding=0;
 for(let index=0;index<a.data.length;index+=4){
  let changed=false;
  for(let channel=0;channel<4;channel++){
   const delta=Math.abs(a.data[index+channel]-b.data[index+channel]);
   if(delta>(channel===3?0:1))return false;if(delta)changed=true;
  }
  // Chromium can round a handful of adjacent antialiased border pixels by one RGB level.
  if(changed&&++rounding>16)return false;
 }
 return true;
}
const work=process.argv[2],dist=path.join(work,'dist'),catalog=JSON.parse(fs.readFileSync(path.join(dist,'catalog.json'),'utf8'));
const reports=path.join(work,'reports');fs.mkdirSync(reports,{recursive:true});
const server=http.createServer((req,res)=>{
 const url=new URL(req.url,'http://localhost');
 if(url.pathname==='/host'){res.setHeader('Content-Type','text/html');res.end('<style>html,body{margin:0}iframe{width:1920px;height:1080px;border:0}</style><iframe sandbox="allow-scripts" src="http://127.0.0.1:'+server.address().port+url.searchParams.get('file')+'"></iframe>');return;}
 const file=path.resolve(dist,'.'+decodeURIComponent(url.pathname));
 if(!file.startsWith(dist+'/')||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404).end();return;}
 res.setHeader('Access-Control-Allow-Origin','*');res.setHeader('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'none'; form-action 'none'");
 const type={'.html':'text/html','.js':'application/javascript','.mjs':'application/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.svg':'image/svg+xml','.woff2':'font/woff2','.ttf':'font/ttf'}[path.extname(file)]||'application/octet-stream';
 res.setHeader('Content-Type',type);res.end(fs.readFileSync(file));
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const base='http://localhost:'+server.address().port;
// Fix software rendering and glyph positioning for both captures, including antialiased edges.
const browser=await chromium.launch({headless:true,args:['--use-angle=swiftshader','--disable-font-subpixel-positioning']});const failures=[],comparisons=[];let verified=0;
const page=await browser.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:2,locale:'ko-KR',timezoneId:'Asia/Seoul',reducedMotion:'reduce'});
const errors=[];page.on('pageerror',e=>errors.push(String(e.message)));
page.on('console',message=>{if(message.type()==='error'&&!message.text().includes('favicon'))errors.push(message.text());});
async function open(file){
 await page.goto(base+'/host?file='+file);const frame=await(await page.locator('iframe').elementHandle()).contentFrame();
 await frame.waitForFunction(()=>typeof window.__studioMountOriginal==='function',null,{timeout:10000});return frame;
}
async function settle(frame){await frame.evaluate(()=>document.fonts.ready);await page.waitForTimeout(150);}
async function shape(frame,ignore){return frame.evaluate(ignore=>[...document.body.querySelectorAll('*')].filter(e=>!['SCRIPT','STYLE'].includes(e.tagName)&&(!ignore||!e.closest(ignore))).map(e=>{
 const r=e.getBoundingClientRect();return {tag:e.tagName,text:[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join(''),class:e.getAttribute('class'),box:[r.x,r.y,r.width,r.height].map(x=>Math.round(x*100)/100),value:e.value,disabled:e.hasAttribute('disabled'),required:e.hasAttribute('required')};}),ignore);}
function mismatch(before,after){const index=before.findIndex((value,index)=>JSON.stringify(value)!==JSON.stringify(after[index]));return JSON.stringify({index,before:before[index],after:after[index]}).slice(0,600);}
async function send(entry,changes=[]){
 const target=await(await page.locator('iframe').elementHandle()).contentFrame();await target.evaluate(()=>window.__studioLastRendered=null);
 await page.evaluate(({entry,changes})=>document.querySelector('iframe').contentWindow.postMessage({type:'studio-screen',version:2,screen:{id:entry.id,source_screen_id:entry.id,native_changes:changes},screens:[]},'*'),{entry,changes});
 const frame=await(await page.locator('iframe').elementHandle()).contentFrame();await frame.waitForFunction(id=>window.__studioLastRendered===id,entry.id,{timeout:8000});return frame;
}
try{
 for(let index=0;index<catalog.screens.length;index++){
  const entry=catalog.screens[index];errors.length=0;
  try{
   const original=await open('/baseline.html');await original.evaluate(entry=>window.__studioMountOriginal(entry),entry);await settle(original);
   if(!await original.getByText(entry.expected_text,{exact:false}).evaluateAll(nodes=>nodes.some(node=>node.getClientRects().length&&getComputedStyle(node).visibility!=='hidden')))throw Error('원본 화면에 표시된 제목/요소가 없습니다.');
   if(entry.kind==='inline_dialog')await original.locator('[role=dialog],[role=alertdialog],dialog,.fixed.inset-0').first().waitFor({timeout:4000});
   const heading=original.locator('h1:visible');
   if(await heading.count()===1&&await heading.evaluate(node=>node.children.length===0)){
    const connected=await heading.evaluate((node,entry)=>entry.elements.some(e=>e.operations.includes('label')&&document.querySelector(e.selector)===node),entry);
    if(!connected)throw Error('원본 제목의 라벨 변경 연결이 누락됐습니다.');
   }
   const originalShape=await shape(original),originalPixels=await page.screenshot({path:path.join(reports,'original-'+index+'.png'),animations:'disabled',caret:'hide'});
   const labels=entry.elements.filter(e=>e.operations.includes('label')),labelEvidence=[];
   for(const element of entry.elements){
    const target=original.locator(element.selector);
    if(await target.count()!==1)throw Error('원본 요소 연결은 한 개여야 합니다: '+element.id);
    if(element.operations.includes('label')){
     if(!await target.evaluate(node=>!node.children.length&&!['INPUT','SELECT','TEXTAREA','SCRIPT','STYLE','HTML','BODY','IFRAME'].includes(node.tagName)))throw Error('텍스트만 있는 라벨 연결이 아닙니다: '+element.id);
     if((await target.textContent()).trim()!==element.label.trim())throw Error('선언한 라벨이 원본 요소와 일치하지 않습니다: '+element.id);
     labelEvidence.push({element,masks:await page.screenshot({mask:[target],animations:'disabled',caret:'hide'}),outside:await shape(original,element.selector)});
    }
    if(element.operations.some(op=>['control','options','required'].includes(op))&&!await target.evaluate(node=>node instanceof HTMLInputElement&&!node.readOnly&&!node.disabled))throw Error('원본의 편집 가능한 input 연결이 아닙니다: '+element.id);
    if(element.operations.includes('control')&&!await target.evaluate(node=>['text','search'].includes(node.type)))throw Error('선택 목록은 원본 text/search 입력만 지원합니다: '+element.id);
   }
   const controls=entry.elements.filter(e=>['control','options'].every(op=>e.operations.includes(op)));
   const controlShapes=new Map();for(const control of controls)controlShapes.set(control.id,await shape(original,control.selector+', [data-studio-control]'));
   const native=await open('/index.html');
   await send(entry);await settle(native);
   const nativeShape=await shape(native);
   if(JSON.stringify(originalShape)!==JSON.stringify(nativeShape))throw Error('변경 없는 원본 DOM이 일치하지 않습니다: '+mismatch(originalShape,nativeShape));
   const nativePixels=await page.screenshot({path:path.join(reports,'native-'+index+'.png'),animations:'disabled',caret:'hide'});
   if(!pixelsEqual(originalPixels,nativePixels))throw Error('변경 없는 원본 픽셀이 일치하지 않습니다.');
   for(const {element:changed,masks,outside}of labelEvidence){
    const label=changed.label.length>1?changed.label.slice(0,-1)+changed.label[0]:(/[가-힣]/.test(changed.label)?'가':changed.label==='A'?'B':'A');
    await send(entry,[{element_id:changed.id,operation:'label',label}]);await settle(native);
    if(await native.locator(changed.selector).textContent()!==label)throw Error('선언된 라벨 변경이 반영되지 않았습니다.');
    const actualOutside=await shape(native,changed.selector);
    if(JSON.stringify(outside)!==JSON.stringify(actualOutside))throw Error('요청한 라벨 외 DOM·배치가 바뀌었습니다: '+changed.id+' '+mismatch(outside,actualOutside));
    const changedPixels=await page.screenshot({mask:[native.locator(changed.selector)],animations:'disabled',caret:'hide'});
    if(!pixelsEqual(masks,changedPixels)){
     fs.writeFileSync(path.join(reports,'label-expected-'+index+'.png'),masks);fs.writeFileSync(path.join(reports,'label-actual-'+index+'.png'),changedPixels);
     throw Error('요청한 라벨 외 픽셀이 바뀌었습니다: '+changed.id);
    }
   }
   for(const control of controls){
    // Each independent input check starts with its own original fixture/session.
    const native=await open('/index.html');
    const changes=[{element_id:control.id,operation:'control',control:'select'},{element_id:control.id,operation:'options',options:['일반','긴급']}];
    if(control.operations.includes('required'))changes.push({element_id:control.id,operation:'required',required:true});
    await send(entry,changes);await settle(native);
    const select=native.locator('[data-studio-control="'+control.id+'"]');
    const actual=await shape(native,control.selector+', [data-studio-control]');
    if(JSON.stringify(controlShapes.get(control.id))!==JSON.stringify(actual))throw Error('입력 변경 외 원본 필드·배치가 달라졌습니다: '+control.id+' '+mismatch(controlShapes.get(control.id),actual));
    await select.selectOption('긴급');await page.waitForTimeout(100);
    if(await native.locator(control.selector).inputValue()!=='긴급')throw Error('선택 목록이 원본 입력 상태와 연결되지 않았습니다.');
   }
   if(errors.length)throw Error(errors.join('\n').slice(0,1500));
   verified++;comparisons.push({id:entry.id,source_path:entry.path,original_pixels:true,label_preserved:!!labels.length,labels_checked:labels.length,controls_checked:controls.length,original_image:'original-'+index+'.png',native_image:'native-'+index+'.png'});
  }catch(error){const message=String(error.message).slice(0,1500);failures.push({id:entry.id,path:entry.path,errors:[message]});console.log('Failure '+entry.id+': '+message);}
  const temporary=path.join(reports,'progress.tmp');fs.writeFileSync(temporary,JSON.stringify({total:catalog.screens.length,verified}));fs.renameSync(temporary,path.join(reports,'progress.json'));
  console.log(verified+'/'+catalog.screens.length+': '+entry.path);
 }
}finally{await browser.close();server.close();}
fs.writeFileSync(path.join(reports,'validation.json'),JSON.stringify({passed:!!catalog.screens.length&&verified===catalog.screens.length&&!failures.length,total:catalog.screens.length,verified,comparisons,failures},null,2));
if(failures.length)process.exitCode=1;
