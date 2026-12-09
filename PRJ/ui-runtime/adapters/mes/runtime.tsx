import './boot';
import React,{Suspense,useState} from 'react';import {createRoot}from'react-dom/client';
import App from '../src/app/App';
import {MENU_STRUCTURE} from '../src/app/constants/menu-structure';
import {MainLayout}from'../src/app/components/layout/MainLayout';
import {UserContext}from'../src/app/context/UserContext';
import {SystemConfigProvider}from'../src/app/context/SystemConfigContext';
import {Toaster}from'../src/app/components/ui/sonner';
import {registry}from'./registry';import catalog from './catalog.json';
import '../src/styles/index.css';
let root=createRoot(document.getElementById('root')!);
let instance=0,renderedEntry:any=null,pendingNavigation:string|null=null,movedAway=false;
const post=(value:any)=>parent.postMessage(value,'*');
const completionDateLabel='생산완료예정일';
const completionDateScreens=catalog.screens.filter(s=>s.kind==='page'&&s.path.endsWith('/ProductionPlanEntryPage.tsx')).map(s=>s.id);
class Boundary extends React.Component<any,{error:string|null}>{state={error:null};static getDerivedStateFromError(e:any){return{error:String(e.message)}};componentDidCatch(e:any){post({type:'studio-error',message:String(e.message)});}render(){return this.state.error?<p role="alert">원본 화면 오류: {this.state.error}</p>:this.props.children;}}
const user={staffSq:1,staffNo:'DEMO',staffName:'합성 관리자',userId:'preview',role:'ROLE_ADMIN'};
function Screen({entry,screen,all}:any){
 if(entry.route&&entry.render_app) return <SystemConfigProvider><App/></SystemConfigProvider>;
 const Component=(registry as any)[entry.host?.id||entry.id];
 const navigate=(target:string)=>{const match=catalog.screens.find(s=>s.route===target);if(match)render(match.id,[],{id:match.id},all);};
 const props:any={id:1,planId:1,orderId:1,workOrderId:1,inspectionId:'1',equipmentId:1,instrumentId:1,
   collectionId:1,nonConformanceId:1,open:true,isOpen:true,onOpenChange:()=>{},onClose:()=>{},onBack:()=>{},
   onSave:()=>{},onSuccess:()=>{},onSubmit:()=>{},onSelect:()=>{},onConfirm:()=>{},onEdit:()=>{},onDelete:()=>{},onNavigate:navigate,
   registerLabel:'검사표준서 등록',stdNoLabel:'표준서 번호',onRegister:()=>{},fetchFn:async()=>[],fetchItems:async()=>[],columns:[],fetchRows:async()=>[],searchText:()=>'',rowKey:(row:any)=>row.id,title:'합성 선택',
   candidateInbounds:[],targetInboundSq:null,qtyInput:'0',direction:'plus',qty:'0',type:'plus',
   onSelectTarget:()=>{},onChangeQty:()=>{},onChangeDirection:()=>{},
   customerName:'합성 거래처',itemCode:'DEMO-001',itemName:'합성 품목',message:'합성 확인 안내',onCancel:()=>{},
   options:[],isAlreadyAdded:()=>false,onPick:()=>{},offset:{x:0,y:0},onDragStart:()=>{},
   group:{customerName:'합성 거래처',shipDate:'2026-12-06',orderDate:'2026-12-06'},
   target:{orderNo:'DEMO-001',itemName:'합성 품목',lotNo:'DEMO-LOT',inboundQty:100},
   item:{id:1,name:'합성 품목'},selectedItem:{id:1,name:'합성 품목'},data:[],items:[],mode:'create'};
 if(entry.standalone)return <Suspense fallback={<p data-loading>원본 화면 준비 중</p>}><Component {...props}/></Suspense>;
 return <UserContext.Provider value={{userInfo:user,isAdmin:true,permissions:{},getPermission:()=>({readAuth:true,createAuth:true,updateAuth:true,deleteAuth:true})} as any}>
 <SystemConfigProvider><Toaster/><MainLayout currentPage={entry.route} sessionTimer="30:00" onNavigate={navigate}>
 <Suspense fallback={<p data-loading>원본 화면 준비 중</p>}><Component {...props}/></Suspense>
 </MainLayout></SystemConfigProvider></UserContext.Provider>;
}
function render(id:string,changes:any[],screen:any,all:any,preserve=false){
 const entry=catalog.screens.find(s=>s.id===id);if(!entry)throw Error('원본 화면 연결을 찾을 수 없습니다.');
 for(const change of changes){const element=entry.elements.find(e=>e.id===change.element_id);if(!element||!element.operations.includes(change.operation))throw Error('지원하지 않는 원본 요소 변경입니다.');}
 (window as any).__studioNavigateState=(file:string,key:string,value:any)=>{
  let target;
  if(file==='app/App.tsx'&&key==='currentPage')target=catalog.screens.find(s=>s.route===value&&!s.host);
  else target=[entry,...catalog.screens.filter(s=>s.owner_screen_id===entry.id),...catalog.screens].find(s=>(s.host?.chain||(s.host?[s.host]:[])).some((h:any)=>h.path===file&&h.state===key&&h.value===value));
  if(!target&&value===false&&entry.kind==='inline_dialog')target=catalog.screens.find(s=>s.id===entry.owner_screen_id);
  if(!target&&value===false){const popup=catalog.screens.find(s=>s.kind==='inline_dialog'&&(s.host?.chain||[]).some((h:any)=>h.path===file&&h.state===key&&h.value===true));const owner=popup?.host?.chain?.find((h:any)=>h.path===file&&h.state===key);target=owner?catalog.screens.find(s=>s.id===owner.id):undefined;}
  if(!target&&value==='list'){
   const host=catalog.screens.find(s=>(s.host?.chain||(s.host?[s.host]:[])).some((h:any)=>h.path===file&&h.state===key));
   target=host?.host?catalog.screens.find(s=>s.id===host.host.id):undefined;
  }
  const planned=target&&all.find((s:any)=>s.source_screen_id===target.id);
  if(planned&&planned.id!==screen.id){pendingNavigation=planned.id;post({type:'studio-navigate',screenId:planned.id});}
  if(target&&!planned){movedAway=true;(window as any).__studioChanges=[];(window as any).__studioPlannedPath=null;(window as any).__studioCompletionDate=false;}
 };
 const keep=(!movedAway&&renderedEntry?.id===entry.id)||(preserve&&renderedEntry?.render_app&&entry.render_app);
 if(!keep){instance++;(window as any).__studioConsumed=new Set();}
 renderedEntry=entry;movedAway=false;
 (window as any).__studioPlannedPath=entry.path.slice("mes_fe/src/".length);
 (window as any).__studioChanges=changes;
 (window as any).__studioCompletionDate=completionDateScreens.includes(id)&&
  Array.isArray(screen.preview_inputs)&&screen.preview_inputs.includes(completionDateLabel);
 (window as any).__studioHosts=entry.host?.chain||(entry.host?[entry.host]:[]);
 const group=MENU_STRUCTURE.find(menu=>menu.subItems?.some(item=>entry.route===item.id||entry.route?.startsWith(item.id+"-")))?.id;
 (window as any).__studioStates={"app/components/layout/Sidebar.tsx":{expandedItems:["sales",...(group&&group!=="sales"?[group]:[])]},"app/App.tsx":{currentPage:entry.route,selectedOrderId:1,selectedShippingInspectionId:"1",selectedCollectionId:1,selectedNonConformanceItem:{ncrSq:1,occurType:"INCOMING",occurDate:"2026-12-06",occurPlace:"합성 장소",finderNm:"합성 담당",badQty:1,defectType:"합성 불량",lotNo:"DEMO-LOT",actionDate:"2026-12-06",itemCode:"DEMO-001",itemName:"합성 품목"}}};
 root.render(<Boundary key={instance}><Screen entry={entry} screen={screen} all={all}/></Boundary>);
 (window as any).__studioScreen=id;
 if(entry.kind==='inline_dialog'){
  const bindings=(entry.host?.chain||[]).filter((binding:any)=>binding.value===true);
  const open=async(attempt:number)=>{
   if((window as any).__studioScreen!==id)return;
   if(!bindings.every((binding:any)=>typeof (window as any).__studioSetters?.[binding.path+':'+binding.state]==='function')){if(attempt<50)setTimeout(()=>void open(attempt+1),100);return;}
   await document.fonts.ready;
   await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   if((window as any).__studioScreen===id)for(const binding of bindings)(window as any).__studioSetters[binding.path+':'+binding.state](true);
  };
  setTimeout(()=>void open(0),250);
 }
}
window.addEventListener('message',event=>{
 if(event.source!==parent||event.data?.type!=='studio-screen'||event.data?.version!==2)return;
 try{const preserve=pendingNavigation===event.data.screen.id;pendingNavigation=null;render(event.data.screen.source_screen_id,event.data.screen.native_changes||[],event.data.screen,event.data.screens,preserve);}
 catch(e){post({type:'studio-error',message:String(e)});}
});
// The validator uses exactly the same public message protocol as Studio.
(window as any).__studioCatalog=catalog;
(window as any).__studioMenus=MENU_STRUCTURE.flatMap(menu=>menu.subItems||[]).map(item=>({id:item.id,label:item.label}));
post({type:'studio-ready',version:2,inlinePreviewInputs:Object.fromEntries(
 completionDateScreens.map(id=>[id,[completionDateLabel]]))});
