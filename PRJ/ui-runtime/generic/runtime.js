// Reviewed source adapters mount originals; only this owned bridge applies proposed changes.
import catalog from './catalog.js';
let all=[],key='',pending=Promise.resolve(),observer,restorers=[],owned=new WeakSet(),activeEntry=null,activeChanges=[],sourceTransition=null;
const post=value=>parent.postMessage(value,'*');
function reset(){for(const restore of restorers)restore();restorers=[];owned=new WeakSet();}
function element(entry,id){
 const binding=entry.elements.find(e=>e.id===id);if(!binding)throw Error('존재하지 않는 원본 요소입니다.');
 const nodes=document.querySelectorAll(binding.selector);if(nodes.length!==1)throw Error('원본 요소 연결은 한 개여야 합니다: '+binding.label);
 const node=nodes[0];if(['SCRIPT','STYLE','LINK','META','HTML','BODY','IFRAME','OBJECT','EMBED'].includes(node.tagName))throw Error('업무 요소가 아닌 원본 연결입니다.');
 return {binding,node};
}
function apply(entry,changes){
 for(const change of changes){
  const {binding,node}=element(entry,change.element_id);
  if(!binding.operations.includes(change.operation))throw Error('지원하지 않는 원본 변경입니다.');
  if(!owned.has(node)){
   owned.add(node);const text=node.textContent,required=node.required,visibility=node.style.visibility,focus=node.focus,style=node.style.cssText;
   restorers.push(()=>{if(change.operation==='label'){if(node.textContent===change.label)node.textContent=text;node.style.cssText=style;}else{node.required=required;node.style.visibility=visibility;node.focus=focus;}});
   if(change.operation==='label'&&getComputedStyle(node).display!=='inline'){
    const box=node.getBoundingClientRect();Object.assign(node.style,{width:box.width+'px',height:box.height+'px',boxSizing:'border-box',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis'});
   }
  }
  if(change.operation==='label'){
   if(node.children.length||['INPUT','SELECT','TEXTAREA'].includes(node.tagName))throw Error('텍스트만 있는 원본 요소의 라벨 변경만 지원합니다.');
   if(node.textContent!==change.label)node.textContent=change.label;
  }else{
   if(!(node instanceof HTMLInputElement))throw Error('입력 방식 변경은 선언된 원본 input만 지원합니다.');
   const required=changes.find(c=>c.element_id===binding.id&&c.operation==='required');
   if(required)node.required=required.required;
   const control=changes.find(c=>c.element_id===binding.id&&c.operation==='control');
   if(control?.control==='select'){
    if(!['text','search'].includes(node.type))throw Error('선택 목록 변경은 원본 text/search 입력만 지원합니다.');
    let select=document.querySelector('[data-studio-control="'+CSS.escape(binding.id)+'"]');
    if(select&&select.__studioOriginalInput!==node){select.remove();select=null;}
    if(!select){
     const appearance=getComputedStyle(node);
     select=document.createElement('select');select.__studioOriginalInput=node;select.setAttribute('aria-label',binding.label);for(const attr of node.attributes)if(!['type','value','id'].includes(attr.name))select.setAttribute(attr.name,attr.value);
     select.dataset.studioControl=binding.id;for(const property of appearance)select.style.setProperty(property,appearance.getPropertyValue(property));
     select.addEventListener('change',()=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(node,select.value);node.dispatchEvent(new Event('input',{bubbles:true}));node.dispatchEvent(new Event('change',{bubbles:true}));});
     const original=node;select.__studioPosition=()=>{const box=original.getBoundingClientRect();Object.assign(select.style,{position:'fixed',left:box.left+'px',top:box.top+'px',width:box.width+'px',height:box.height+'px',boxSizing:'border-box',margin:'0',visibility:'visible',zIndex:'1000'});};
     node.before(select);node.style.visibility='hidden';node.focus=()=>select.focus();select.disabled=node.disabled||node.readOnly;
     restorers.push(()=>select.remove());
    }
    const options=changes.find(c=>c.element_id===binding.id&&c.operation==='options')?.options||[];
    if(select.dataset.options!==JSON.stringify(options)){select.replaceChildren(...['',...options].map(value=>new Option(value||'선택',value)));select.dataset.options=JSON.stringify(options);}
    select.value=node.value;select.required=node.required;select.__studioPosition();
   }
  }
 }
}
function followSource(route){
 const routeKey=value=>{const url=new URL(value,'https://source-ui.invalid');return url.pathname+url.search+url.hash;};
 const headings=[...document.querySelectorAll('h1,[role="dialog"] h2,dialog h2')].filter(node=>node.getClientRects().length&&getComputedStyle(node).visibility!=='hidden').map(node=>node.textContent.trim());
 const routes=route?catalog.screens.filter(candidate=>routeKey(candidate.route)===routeKey(route)):[];
 const matches=(routes.length?routes:catalog.screens).filter(candidate=>headings.includes(candidate.title?.trim())||headings.includes(candidate.expected_text.trim()));
 const entry=routes.length===1?routes[0]:matches.length===1?matches[0]:null;
 if(!entry){
  if(route&&activeEntry&&routeKey(route)!==routeKey(activeEntry.route)){reset();key='';activeEntry=null;activeChanges=[];sourceTransition=null;}
  return;
 }
 if(entry.id===activeEntry?.id)return;
 reset();key='';activeEntry=entry;activeChanges=[];sourceTransition=entry.id;
 const planned=all.find(item=>item.source_screen_id===entry.id);
 if(planned)post({type:'studio-navigate',screenId:planned.id});
}
async function mount(screen,changes){
 const entry=catalog.screens.find(s=>s.id===screen.source_screen_id);if(!entry)throw Error('고정된 원본 화면이 없습니다.');
 const next=JSON.stringify([entry.id,changes]);if(key===next)return;key=next;
 observer?.disconnect();reset();
 if(sourceTransition!==entry.id)await window.__studioMountOriginal(entry);
 sourceTransition=null;activeEntry=entry;activeChanges=changes;
 await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
 apply(entry,changes);
 observer=new MutationObserver(()=>{observer.disconnect();try{
  followSource(window.__studioBrowser?.active?window.__studioBrowser.location.pathname+window.__studioBrowser.location.search+window.__studioBrowser.location.hash:null);
  apply(activeEntry,activeChanges);
 }catch(error){post({type:'studio-error',message:error.message});}finally{observer.observe(document.body,{childList:true,subtree:true,characterData:true});}});
 observer.observe(document.body,{childList:true,subtree:true,characterData:true});
 window.__studioLastRendered=entry.id;
 post({type:'studio-rendered',screenId:screen.id});
}
const reposition=()=>document.querySelectorAll('[data-studio-control]').forEach(control=>control.__studioPosition?.());
window.addEventListener('resize',reposition);window.addEventListener('scroll',reposition,true);
window.__studioSourceNavigation=route=>{
 try{followSource(route);}catch(error){post({type:'studio-error',message:error.message});}
};
window.addEventListener('message',event=>{
 if(event.source!==parent||event.data?.type!=='studio-screen'||event.data?.version!==2)return;
 all=event.data.screens||[];
 pending=pending.then(()=>mount(event.data.screen,event.data.screen.native_changes||[])).catch(error=>{key='';post({type:'studio-error',message:String(error.message)});});
});
for(let attempt=0;typeof window.__studioMountOriginal!=='function';attempt++){
 if(attempt>100)throw Error('원본 앱 마운트 연결이 없습니다.');await new Promise(r=>setTimeout(r,50));
}
post({type:'studio-ready',version:2});
