// A virtual browser for original SPA modules; the signed iframe URL never changes.
(() => {
 const origin='https://source-ui.invalid';
 let entries=[{url:new URL('/',origin),state:null}],index=0,initialized=null,pending=Promise.resolve(),mounting=false,active=false;
 const url=()=>entries[index].url;
 const route=()=>url().pathname+url().search+url().hash;
 const target=value=>{
  const next=new URL(String(value),url());
  if(next.origin!==origin||next.username||next.password)throw new DOMException('원본 시안의 외부 이동은 허용하지 않습니다.','SecurityError');
  return next;
 };
 const notify=()=>{if(!mounting)queueMicrotask(()=>{if(!mounting)window.__studioSourceNavigation?.(route());});};
 function change(value,state,replace){
  const entry={url:value==null?new URL(url()):target(value),state:structuredClone(state)};
  if(replace)entries[index]=entry;else{entries.splice(index+1);entries.push(entry);index++;}
  notify();
 }
 function pop(){window.dispatchEvent(new PopStateEvent('popstate',{state:history.state}));notify();}
 function go(delta=0){
  const next=index+Math.trunc(Number(delta)||0);
  if(!delta||next<0||next>=entries.length||next===index)return;
  index=next;queueMicrotask(pop);
 }
 const history=Object.freeze({
  get length(){return entries.length;},get state(){return structuredClone(entries[index].state);},
  pushState:(state,_title,href)=>change(href,state,false),replaceState:(state,_title,href)=>change(href,state,true),
  back:()=>go(-1),forward:()=>go(1),go,
 });
 const location={assign:href=>{change(href,null,false);pop();},replace:href=>{change(href,null,true);pop();},
  reload:()=>{throw Error('이 원본 연결은 문서 재로딩을 지원하지 않습니다.');},toString:()=>url().href};
 for(const name of ['href','pathname','search','hash'])Object.defineProperty(location,name,{
  get:()=>url()[name],set:value=>{const next=new URL(url());next[name]=value;location.assign(next.href);},enumerable:true,
 });
 for(const name of ['origin','protocol','host','hostname','port'])Object.defineProperty(location,name,{get:()=>url()[name],enumerable:true});
 Object.freeze(location);
 function mount(screen,loadOriginal){
  pending=pending.then(async()=>{
   const next=target(screen.route||'/');mounting=true;
   try{
    const changed=next.href!==url().href;
    entries[index]={url:next,state:entries[index].state};
    if(!initialized){active=true;initialized=Promise.resolve().then(loadOriginal);await initialized;}
    else{await initialized;if(changed)pop();}
   }finally{mounting=false;}
  });
  return pending;
 }
 Object.defineProperty(window,'__studioBrowser',{value:Object.freeze({location,history,mount,get active(){return active;}})});
 // Original delegated handlers run first. Any remaining link uses virtual navigation only.
 window.addEventListener('click',event=>{
  if(!active||event.defaultPrevented||event.button!==0)return;
  const link=event.target instanceof Element?event.target.closest('a[href]'):null;
  if(!link)return;event.preventDefault();
  try{location.assign(link.getAttribute('href'));}catch(error){window.dispatchEvent(new ErrorEvent('error',{message:error.message,error}));}
 });
})();
