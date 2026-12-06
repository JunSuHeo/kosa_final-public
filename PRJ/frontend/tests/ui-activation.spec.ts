import {readFileSync} from 'node:fs';
import {expect,test,type Page} from '@playwright/test';
const id='66222222-2222-4222-8222-222222222222',snapshot='66333333-3333-4333-8333-333333333333',workflow='66444444-4444-4444-8444-444444444444';
const permission=['plans.read','plans.create','plans.edit','plans.confirm','plans.export','sources.manage','sources.assign','accounts.manage','roles.manage','audit.read'];
const identity={account:{id:'it-owner',loginId:'admin',name:'IT 관리자',role:'ADMINISTRATOR',active:true},policy:Object.fromEntries(['ADMINISTRATOR','USER1','USER2','DEVELOPER'].map(role=>[role,Object.fromEntries(permission.map(key=>[key,role==='ADMINISTRATOR']))]))};
const profile={primary:'#334c8f',background:'#ffffff',surface:'#f3f5f8',text:'#142c58',font:'system',shell:'sidebar',spacing:16,radius:8,evidence:[]};
async function open(page:Page,initial='app_selection'){
 let stage=initial,previews=0,approved=false,retried=false,selected='';let poll=0;
 const state=()=>({id:stage==='ready'?workflow:null,workflow_id:workflow,status:stage,stage,error:stage==='unsupported'?'원본 프레임워크 실행 환경이 필요합니다.':null,retryable:stage==='unsupported',total_screens:stage==='app_selection'?0:1,verified_screens:['review','ready'].includes(stage)?1:0,adapter_hash:'a'.repeat(64),validation_hash:'b'.repeat(64),apps:[{path:'apps/public',name:'사용자 웹',framework:'react',files:10,lockfile:'package-lock.json'},{path:'apps/admin',name:'관리자 웹',framework:'react',files:20,lockfile:'package-lock.json'}]});
 const source=()=>({id,name:'Custom repository',description:'원본 웹 앱',kind:'github',repository:'https://github.com/fixture/native-app',ref:'main',current_snapshot_id:snapshot,commit_sha:'c'.repeat(40),working_tree_dirty:false,status:'ready',error:null,last_error:null,publication_id:null,can_manage:true,prepare_ui:true,ui_preparation:state()});
 const detail=()=>({...state(),model:{provider:'openai',model:'unchanged-model',ai_mode:'mock'},snapshot_id:snapshot,files:['apps/public/src/App.tsx','apps/admin/src/App.tsx'],adapter:['review','ready'].includes(stage)?{summary:'원본 App·메뉴·스타일을 사용하는 어댑터',fixture_summary:'메모리 합성 API',limitations:[],original_entrypoints:['apps/admin/src/App.tsx'],screens:[{id:'page-admin',title:'원본 관리자',path:'apps/admin/src/App.tsx'}],files:[{path:'build.mjs',content:'// <script>never execute model code in Studio</script>'}]}:null,validation:['review','ready'].includes(stage)?{passed:true,total:1,verified:1,comparisons:[{id:'page-admin',source_path:'apps/admin/src/App.tsx',original_image:'original-0.png',native_image:'native-0.png'}],failures:[]}:null});
 await page.route('**/health',route=>route.fulfill({json:{status:'ok',auth_mode:'supabase',ai_mode:'mock'}}));
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/login')return route.fulfill({json:{access_token:'fixture',refresh_token:'refresh',expires_in:3600,identity}});
  if(path==='/api/auth/me')return route.fulfill({json:identity});
  if(path==='/api/sources'){
   if(stage==='drafting'){poll++;if(poll>1)stage='review';}
   return route.fulfill({json:[source()]});
  }
  if(path.endsWith('/ui-activation/select-app')){
   const body=route.request().postDataJSON();expect(body.consent).toBe(true);expect(body.app_path).toBe('apps/admin');selected=body.app_path;stage='drafting';return route.fulfill({json:state()});
  }
  if(path.endsWith('/ui-activation/approve')){
   const body=route.request().postDataJSON();expect(body).toEqual({setup_id:workflow,adapter_hash:'a'.repeat(64),validation_hash:'b'.repeat(64),confirmed_original:true});approved=true;stage='ready';return route.fulfill({json:state()});
  }
  if(path.endsWith('/ui-activation/retry')){expect(route.request().postDataJSON().feedback).toContain('원본');retried=true;stage='app_selection';return route.fulfill({json:state()});}
  if(path.endsWith('/ui-activation'))return route.fulfill({json:detail()});
  if(path.includes('/reports/')){expect(route.request().headers().authorization).toBe('Bearer fixture');return route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jF1sAAAAASUVORK5CYII=','base64')});}
  if(path.endsWith('/publication-preview')){
   previews++;expect(approved).toBe(true);
   return route.fulfill({json:{context:{evidence:[]},model:null,fingerprint:'d'.repeat(64),scope:[],design_profile:profile,consent_scope:'plan+stage_packs+native_ui.v1',ui_scope:[],ui_runtime:{url:'http://ui-runtime.test/native/index.html',protocol:2,required:true},ui_screen:{id:'sample',node_id:'sample',title:'원본 관리자',device:'desktop',blocks:[],source_screen_id:'page-admin',native_changes:[]}}});
  }
  return route.fulfill({json:[]});
 });
 await page.route('http://ui-runtime.test/**',route=>route.fulfill({contentType:new URL(route.request().url()).pathname.endsWith('.js')?'application/javascript':'text/html',body:readFileSync(new URL('./fixtures/ui-runtime/'+(new URL(route.request().url()).pathname.endsWith('.js')?'frame.js':'index.html'),import.meta.url)),headers:{'Access-Control-Allow-Origin':'*'}}));
 await page.goto('/?view=settings&source='+id);
 await page.getByLabel('아이디',{exact:true}).fill('admin');await page.getByLabel('비밀번호',{exact:true}).fill('fixture');await page.getByRole('button',{name:'로그인',exact:true}).click();
 return {state:()=>({previews,approved,retried,selected})};
}

test('IT가 웹 앱·코드 범위를 선택하고 어댑터와 원본 비교를 검토해야 활성화된다',async({page})=>{
 const fixture=await open(page);
 const panel=page.getByRole('region',{name:'원본 UI 준비',exact:true});
 await expect(panel.getByRole('button',{name:'이 앱으로 어댑터 준비'})).toBeDisabled();
 await panel.getByLabel('준비할 웹 앱').selectOption('apps/admin');await panel.getByRole('checkbox',{name:'선택한 앱과 원본 코드 전송 범위를 확인했습니다.'}).check();await panel.getByRole('button',{name:'이 앱으로 어댑터 준비'}).click();
 await expect(panel.getByRole('heading',{name:'어댑터 초안',exact:true})).toBeVisible({timeout:15000});
 expect(fixture.state().selected).toBe('apps/admin');expect(fixture.state().previews).toBe(0);
 await panel.getByText('어댑터 코드 1개 파일',{exact:true}).click();await panel.getByText('build.mjs',{exact:true}).click();await expect(panel.locator('pre')).toContainText('<script>never execute');
 await expect(panel.getByAltText('고정 커밋의 원본 화면')).toBeVisible();await expect(panel.getByAltText('원본과 비교한 시안')).toBeVisible();
 await expect(panel.getByRole('button',{name:'검토 승인하고 원본 UI 활성화'})).toBeDisabled();
 await panel.getByRole('checkbox',{name:'원본 화면·어댑터 코드·합성 데이터·전체 검증 결과를 admin(IT)으로 검토했습니다.'}).check();await panel.getByRole('button',{name:'검토 승인하고 원본 UI 활성화'}).click();
 await expect(panel.getByText(/원본 UI가 활성화됐습니다/)).toBeVisible();await expect(page.locator('iframe.source-ui-frame')).toHaveAttribute('sandbox','allow-scripts');expect(fixture.state().approved).toBe(true);expect(fixture.state().previews).toBeGreaterThan(0);
});

test('미지원 원본은 기본 시안이나 게시로 넘기지 않고 수정 요청·재시도를 제공한다',async({page})=>{
 const fixture=await open(page,'unsupported');const panel=page.getByRole('region',{name:'원본 UI 준비',exact:true});
 await expect(panel.getByRole('alert')).toContainText('실행 환경');await expect(page.getByRole('heading',{name:'화면 디자인',exact:true})).toHaveCount(0);await expect(page.locator('iframe.source-ui-frame')).toHaveCount(0);
 await panel.getByLabel('어댑터 수정 요청').fill('원본 진입점과 실행 환경을 확인해 주세요.');await panel.getByRole('button',{name:'원본 준비 재시도',exact:true}).click();await expect(panel.getByLabel('준비할 웹 앱')).toBeVisible();expect(fixture.state().retried).toBe(true);expect(fixture.state().previews).toBe(0);
});
