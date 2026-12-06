import fs from 'node:fs';import path from 'node:path';import http from 'node:http';
import {openFrame,send,compare} from './compare.mjs';
import {createRequire}from'node:module';
const require=createRequire(import.meta.url);const {chromium}=require(process.env.STUDIO_PLAYWRIGHT_MODULE||'/opt/ui-check/node_modules/playwright');
const work=process.argv[2],dist=path.join(work,'dist'),catalog=JSON.parse(fs.readFileSync(path.join(work,'catalog.json'),'utf8'));
fs.copyFileSync(path.join(work,'catalog.json'),path.join(dist,'catalog.json'));
const comparisonOnly=process.argv.includes("--compare-only");
let verified=0,comparison=null;const failures=[];
const server=http.createServer((req,res)=>{
 const requestUrl=new URL(req.url,'http://localhost');
 if(requestUrl.searchParams.has('studio-host')){res.setHeader('Content-Type','text/html');res.end(`<style>html,body{margin:0}iframe{width:1920px;height:1080px;border:0}</style><iframe sandbox="allow-scripts" src="http://127.0.0.1:${server.address().port}${requestUrl.pathname}"></iframe>`);return;}
 const pathname=decodeURIComponent(requestUrl.pathname),file=path.join(dist,pathname);
 if(!file.startsWith(dist+'/')||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404).end();return;}
 res.setHeader('Access-Control-Allow-Origin','*');
 res.setHeader('Cache-Control','public,max-age=31536000,immutable');
 res.setHeader('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'none'; form-action 'none'");res.setHeader('Content-Type',file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':file.endsWith('.svg')?'image/svg+xml':file.endsWith('.ttf')?'font/ttf':'text/html');res.end(fs.readFileSync(file));
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const url=`http://127.0.0.1:${server.address().port}`;
const browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1920,height:1080},locale:'ko-KR',timezoneId:'Asia/Seoul'});
try{
 for(const entry of comparisonOnly?[]:catalog.screens){
  const errors=[];page.on('pageerror',onError);
  const consoleError=message=>{if(message.type()==='error'&&!message.text().includes('favicon.ico'))errors.push(message.text());};page.on('console',consoleError);function onError(e){errors.push(String(e.message));}
  let frame;try{frame=await openFrame(page,url+'/index.html');}catch(error){console.log('Frame diagnostics:',errors);throw error;}await frame.waitForFunction(()=>window.__studioCatalog,null,{timeout:10000});
  if(verified===0){const menus=await frame.evaluate(()=>window.__studioMenus);for(const menu of menus){if(!catalog.screens.some(screen=>screen.route===menu.id&&screen.render_app)&&!catalog.external_apps?.some(app=>app.route===menu.id))throw Error("Menu mapping missing: "+menu.id);}}
  await send(page,entry);
  await frame.evaluate(()=>document.fonts.ready);
  await page.waitForTimeout(300);
  await frame.waitForFunction(()=>!document.querySelector('[data-loading]'),null,{timeout:10000}).catch(()=>errors.push('loading timeout'));
  const alert=await frame.locator('[role=alert]').allTextContents();if(alert.some(t=>t.startsWith('원본 화면 오류')))errors.push(...alert);
  if(!await frame.locator('#root').innerText())errors.push('empty screen');
  if(entry.expected_headings?.length&&!entry.kind.includes('dialog'))await frame.waitForFunction(headings=>[...document.querySelectorAll('h1')].some(element=>headings.includes(element.textContent)),entry.expected_headings,{timeout:5000}).catch(()=>errors.push('declared source heading did not render: '+entry.expected_headings.join('|')));
  if(entry.kind==='inline_dialog')await frame.locator('[role=dialog],[role=alertdialog],.fixed.inset-0').first().waitFor({state:'visible',timeout:6000}).catch(()=>errors.push('declared popup did not open'));
  page.off('pageerror',onError);page.off('console',consoleError);
  if(errors.length)failures.push({id:entry.id,path:entry.path,errors});else verified++;
  fs.writeFileSync(path.join(work,"progress.json"),JSON.stringify({total:catalog.screens.length,verified}));
  console.log(`${verified}/${catalog.screens.length}: ${entry.path} errors=${errors.length}`);
 }
 try{comparison=await compare(page,url,catalog,work);}catch(error){failures.push({id:'source-comparison',errors:[String(error.message)]});}
}finally{await browser.close();server.close();}
fs.writeFileSync(path.join(work,comparisonOnly?'comparison.json':'validation.json'),JSON.stringify({passed:(comparisonOnly?!!comparison:verified===catalog.screens.length)&&!failures.length,comparison,total:catalog.screens.length,verified,failures},null,2));
console.log(`Native MES screen validation: ${verified}/${catalog.screens.length}`);
if(failures.length)process.exitCode=1;
