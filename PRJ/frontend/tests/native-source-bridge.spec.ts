import {readFileSync} from 'node:fs';
import {expect,test,type Page} from '@playwright/test';

const screens=[
 {id:'register',path:'src/RegisterPage.jsx',title:'Register plan',kind:'page',route:'/new',expected_text:'Register plan',elements:[{id:'heading',label:'Register plan',selector:'h1',operations:['label']},{id:'remark',label:'Remark',selector:'input[name="remark"]',operations:['control','options','required']}]},
 {id:'list',path:'src/ListPage.jsx',title:'Production plans',kind:'page',route:'/',expected_text:'Production plans',elements:[{id:'heading',label:'Production plans',selector:'h1',operations:['label']}]},
];
const planned=screens.map(screen=>({id:'planned-'+screen.id,source_screen_id:screen.id,native_changes:screen.id==='register'?[
 {element_id:'heading',operation:'label',label:'Changed plan'},
 {element_id:'remark',operation:'control',control:'select'},
 {element_id:'remark',operation:'options',options:['일반','긴급']},
 {element_id:'remark',operation:'required',required:true},
]:[]}));
const bootstrap=`let rows=[];
window.__studioFixtures=[{path:'/api/plans',method:'POST',write:true,body:{saved:true}}];
function list(){document.querySelector('#app').innerHTML='<aside>Original menu</aside><main><h1>Production plans</h1><table><tbody>'+rows.map(row=>'<tr><td>'+row+'</td></tr>').join('')+'</tbody></table></main>';}
window.__studioMountOriginal=async screen=>{
 rows=[];
 if(screen.id==='list'){list();return;}
 document.querySelector('#app').innerHTML='<aside>Original menu</aside><main><h1>Register plan</h1><form><label>Batch<input name="batch"></label><label>Remark<input name="remark"></label><output></output><button type="submit">Save plan</button><button type="submit" id="cancel">Cancel submit</button></form></main>';
 document.querySelector('#cancel').onclick=event=>event.preventDefault();
 document.querySelector('input[name="remark"]').oninput=event=>document.querySelector('output').textContent=event.target.value;
 document.querySelector('form').onsubmit=async event=>{event.preventDefault();const value=document.querySelector('input[name="remark"]').value;await fetch('/api/plans',{method:'POST',body:JSON.stringify({value})});rows.push(value);list();};
};`;

for(const action of ['click','enter'])test(`원본 폼 ${action}은 sandbox 권한을 늘리지 않고 합성 저장·선택 상태·화면 이동을 보존한다`,async({page})=>{
 await page.route('http://native-bridge.test/**',route=>{
  const file=new URL(route.request().url()).pathname;
  const body=file==='/index.html'?'<meta charset="utf-8"><script src="/guard.js"></script><div id="app"></div><script src="/bootstrap.js"></script><script type="module" src="/runtime.js"></script>':
   file==='/bootstrap.js'?bootstrap:file==='/catalog.js'?'export default '+JSON.stringify({screens})+';':
   file==='/guard.js'||file==='/runtime.js'?readFileSync(new URL('../../ui-runtime/generic'+file,import.meta.url),'utf8'):'';
  return route.fulfill({contentType:file.endsWith('.html')?'text/html; charset=utf-8':'application/javascript; charset=utf-8',body,headers:{'Access-Control-Allow-Origin':'*','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'none'; form-action 'none'"}});
 });
 await page.setContent(`<meta charset="utf-8"><script>window.events=[];const screens=${JSON.stringify(planned)};window.addEventListener('message',event=>{events.push(event.data);const frame=document.querySelector('iframe');const selected=event.data.type==='studio-ready'?screens[0]:event.data.type==='studio-navigate'?screens.find(screen=>screen.id===event.data.screenId):null;if(selected)frame.contentWindow.postMessage({type:'studio-screen',version:2,screen:selected,screens},'*');});</script><iframe title="Original application" sandbox="allow-scripts" src="http://native-bridge.test/index.html"></iframe>`);
 const frame=page.frameLocator('iframe');
 await expect(frame.getByRole('heading',{name:'Changed plan',exact:true})).toBeVisible();
 await expect(page.locator('iframe')).toHaveAttribute('sandbox','allow-scripts');
 await frame.locator('[data-studio-control="remark"]').selectOption('긴급');
 await expect(frame.locator('output')).toHaveText('긴급');
 await frame.getByRole('button',{name:'Cancel submit',exact:true}).click();
 await expect(frame.getByRole('heading',{name:'Changed plan',exact:true})).toBeVisible();
 if(action==='click')await frame.getByRole('button',{name:'Save plan',exact:true}).click();
 else await frame.getByLabel('Batch',{exact:true}).press('Enter');
 await expect(frame.getByRole('heading',{name:'Production plans',exact:true})).toBeVisible();
 await expect(frame.getByRole('cell',{name:'긴급',exact:true})).toBeVisible();
 const source=page.frames().find(item=>item.parentFrame())!;
 expect(await source.evaluate(()=>((window as unknown as {__studioWrites:unknown[]}).__studioWrites).length)).toBe(1);
 const events=await page.evaluate(()=>(window as unknown as {events:{type:string}[]}).events);
 expect(events.some(event=>event.type==='studio-navigate')).toBe(true);
 expect(events.filter(event=>event.type==='studio-error')).toEqual([]);
});

const vanillaScreens=[
 {id:'home',path:'src/main.js',route:'/',expected_text:'Original home',elements:[]},
 {id:'product',path:'src/shop.js',route:'/product/1?tab=details',expected_text:'Original product',elements:[{id:'heading',selector:'main h1',label:'Original product',operations:['label']},...['first','second'].map(id=>({id,selector:'input[name="'+id+'"]',label:id,operations:['control','options','required']}))]},
 {id:'other-product',path:'src/shop.js',route:'/product/2?tab=상세',expected_text:'Original product',elements:[]},
 {id:'basket',path:'src/shop.js',route:'/cart',expected_text:'Original basket',elements:[]},
];
const vanillaPlanned=vanillaScreens.map(screen=>({id:'planned-'+screen.id,source_screen_id:screen.id,native_changes:screen.id==='product'?[{element_id:'heading',operation:'label',label:'Changed product'}]:[]}));
async function vanillaPage(page:Page){
 const entry='/signed/bundle/index.html';
 await page.route('http://vanilla-source.test/**',route=>{
  const file=new URL(route.request().url()).pathname.split('/').at(-1)!;
  const body=file==='index.html'?'<meta charset="utf-8"><script src="./guard.js"></script><script src="./browser.js"></script><header>Original header</header><div id="home"><h1>Original home</h1></div><main></main><script type="module" src="./bootstrap.js"></script><script type="module" src="./runtime.js"></script>':
   file==='bootstrap.js'?`window.__studioMountOriginal=screen=>window.__studioBrowser.mount(screen,()=>import('./original.js'));`:
   file==='original.js'?`const {location,history}=window.__studioBrowser;window.originalBoots=(window.originalBoots||0)+1;window.originalTimers=(window.originalTimers||0)+1;setInterval(()=>{},1000);
let quantity=Number(localStorage.getItem('basket')||0),names={first:'',second:''};
function render(){const home=location.pathname==='/',cart=location.pathname==='/cart';document.querySelector('#home').hidden=!home;document.querySelector('main').innerHTML='<h1>'+(cart?'Original basket':'Original product')+'</h1><output>'+quantity+'</output><p id="query">'+location.search+'</p><label>First<input name="first" value="'+names.first+'"></label><label>Second<input name="second" value="'+names.second+'"></label><button id="add">Add once</button><a href="/cart" data-route>Basket</a><a href="/product/2?tab=상세" data-route>Other product</a><button id="back">Back</button>';}
document.addEventListener('input',event=>{if(event.target.name in names)names[event.target.name]=event.target.value;});
document.addEventListener('click',event=>{const link=event.target.closest('[data-route]');if(link){event.preventDefault();history.pushState({},'',link.getAttribute('href'));render();}else if(event.target.id==='add'){quantity++;localStorage.setItem('basket',quantity);document.querySelector('output').textContent=quantity;}else if(event.target.id==='back')history.back();});window.addEventListener('popstate',render);render();`:
   file==='catalog.js'?'export default '+JSON.stringify({screens:vanillaScreens})+';':
   ['guard.js','browser.js','runtime.js'].includes(file)?readFileSync(new URL('../../ui-runtime/generic/'+file,import.meta.url),'utf8'):'';
  return route.fulfill({contentType:file.endsWith('.html')?'text/html; charset=utf-8':'application/javascript; charset=utf-8',body,headers:{'Access-Control-Allow-Origin':'*','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'none'; form-action 'none'"}});
 });
 await page.setContent(`<script>window.events=[];const screens=${JSON.stringify(vanillaPlanned)};window.selectOriginal=(id,changes)=>{const screen=screens.find(item=>item.id===id);document.querySelector('iframe').contentWindow.postMessage({type:'studio-screen',version:2,screen:changes?{...screen,native_changes:changes}:screen,screens},'*');};window.addEventListener('message',event=>{events.push(event.data);if(event.data.type==='studio-ready')selectOriginal('planned-product');else if(event.data.type==='studio-navigate')selectOriginal(event.data.screenId);});</script><iframe sandbox="allow-scripts" src="http://vanilla-source.test${entry}"></iframe>`);
 await expect(page.frameLocator('iframe').getByRole('heading',{name:'Changed product',exact:true})).toBeVisible();
 return page.frames().find(item=>item.parentFrame())!;
}

test('바닐라 원본은 한 번 초기화하고 합성 장바구니·query·뒤로가기·서명 URL을 보존한다',async({page})=>{
 const source=await vanillaPage(page),originalUrl=source.url(),frame=page.frameLocator('iframe');
 await frame.getByRole('button',{name:'Add once',exact:true}).click();
 await expect(frame.locator('output')).toHaveText('1');
 await page.evaluate(`selectOriginal('planned-product',[{element_id:'heading',operation:'label',label:'Changed product'},...['first','second'].flatMap(element_id=>[{element_id,operation:'control',control:'select'},{element_id,operation:'options',options:['일반','긴급']}])])`);
 await frame.locator('[data-studio-control="first"]').selectOption('일반');
 await frame.locator('[data-studio-control="second"]').selectOption('긴급');
 await page.evaluate(`selectOriginal('planned-product',[{element_id:'heading',operation:'label',label:'Changed again'}])`);
 await expect(frame.getByRole('heading',{name:'Changed again',exact:true})).toBeVisible();
 await expect(frame.locator('output')).toHaveText('1');
 await expect(frame.locator('input[name="first"]')).toHaveValue('일반');
 await expect(frame.locator('input[name="second"]')).toHaveValue('긴급');
 await frame.getByRole('link',{name:'Basket',exact:true}).click();
 await expect(frame.getByRole('heading',{name:'Original basket',exact:true})).toBeVisible();
 await expect(frame.locator('output')).toHaveText('1');
 await frame.getByRole('button',{name:'Back',exact:true}).click();
 await expect(frame.getByRole('heading',{name:'Changed product',exact:true})).toBeVisible();
 await expect(frame.locator('#query')).toHaveText('?tab=details');
 await expect(frame.locator('input[name="first"]')).toHaveValue('일반');
 await expect(frame.locator('input[name="second"]')).toHaveValue('긴급');
 await frame.getByRole('link',{name:'Other product',exact:true}).click();
 await expect.poll(()=>source.evaluate('window.__studioLastRendered')).toBe('other-product');
 expect(source.url()).toBe(originalUrl);
 expect(await source.evaluate('({boots:window.originalBoots,timers:window.originalTimers})')).toEqual({boots:1,timers:1});
 const events=await page.evaluate('window.events');
 expect(events.some((event:{screenId:string})=>event.screenId==='planned-home')).toBe(false);
 expect(events.filter((event:{type:string})=>event.type==='studio-error')).toEqual([]);
});

test('바닐라 새 iframe은 모의 상태를 초기화하고 외부 이동과 모호한 제목 대응을 허용하지 않는다',async({page})=>{
 let source=await vanillaPage(page);const frame=page.frameLocator('iframe');
 await frame.getByRole('button',{name:'Add once',exact:true}).click();
 expect(await source.evaluate(`(()=>{try{window.__studioBrowser.history.pushState({},'','https://external.invalid/');return 'allowed';}catch(error){return error.name;}})()`)).toBe('SecurityError');
 const before=await page.evaluate('window.events.filter(event=>event.type==="studio-navigate").length');
 await source.evaluate(`window.__studioBrowser.history.replaceState({},'','/unknown');document.querySelector('main h1').textContent='Original product';window.__studioSourceNavigation('/unknown')`);
 expect(await page.evaluate('window.events.filter(event=>event.type==="studio-navigate").length')).toBe(before);
 await expect(frame.getByRole('heading',{name:'Original product',exact:true})).toBeVisible();
 await frame.locator('input[name="first"]').fill('previous session');
 await page.locator('iframe').evaluate(node=>node.replaceWith(node.cloneNode()));
 await expect(frame.getByRole('heading',{name:'Changed product',exact:true})).toBeVisible();
 source=page.frames().find(item=>item.parentFrame())!;
 await expect(frame.locator('output')).toHaveText('0');
 await expect(frame.locator('input[name="first"]')).toHaveValue('');
 expect(await source.evaluate('window.originalBoots')).toBe(1);
});
