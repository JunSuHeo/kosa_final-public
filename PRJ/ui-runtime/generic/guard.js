// Runs before source/bootstrap code, in an opaque iframe with connect-src 'none'.
(() => {
 const store=new Map();const storage={getItem:k=>store.get(String(k))??null,setItem:(k,v)=>store.set(String(k),String(v)),removeItem:k=>store.delete(String(k)),clear:()=>store.clear(),key:i=>[...store.keys()][i]??null,get length(){return store.size;}};
 Object.defineProperty(window,'localStorage',{value:storage});Object.defineProperty(window,'sessionStorage',{value:storage});
 const fixed='2026-12-06T09:00:00+09:00',NativeDate=Date;
 class FixedDate extends NativeDate{constructor(...args){super(...(args.length?args:[fixed]));}static now(){return new NativeDate(fixed).valueOf();}}
 window.Date=FixedDate;
 window.__studioWrites=[];
 const synthetic=async(url,init={})=>{
  const request=url instanceof Request?url:null;
  const path=new URL(request?request.url:String(url),location.href).pathname,method=(init.method||request?.method||'GET').toUpperCase();
  const fixture=(window.__studioFixtures||[]).find(item=>(item.method||'GET').toUpperCase()===method&&(item.prefix?path.startsWith(item.path):path===item.path));
  if(!fixture)throw Error('합성 API fixture가 없습니다: '+method+' '+path);
  const body=init.body??(request&&method!=='GET'?await request.clone().text():undefined);
  if(fixture.write)window.__studioWrites.push({path,method,body});
  const payload=fixture.handle?await fixture.handle({path,method,body}):fixture.body;
  return new Response(JSON.stringify(payload??null),{status:fixture.status||200,headers:{'Content-Type':'application/json'}});
 };
 Object.defineProperty(window,'fetch',{value:synthetic,writable:false,configurable:false});
 class FixtureXHR extends EventTarget{
  readyState=0;status=0;response=null;responseText='';responseType='';headers={};
  open(method,url){this.method=method;this.url=url;this.readyState=1;}
  setRequestHeader(name,value){this.headers[name]=value;}
  getAllResponseHeaders(){return 'content-type: application/json\r\n';}
  getResponseHeader(name){return name.toLowerCase()==='content-type'?'application/json':null;}
  send(body){synthetic(this.url,{method:this.method,body}).then(async response=>{this.status=response.status;this.responseText=await response.text();this.response=this.responseType==='json'?JSON.parse(this.responseText):this.responseText;this.readyState=4;
   for(const name of ['readystatechange','load','loadend']){this['on'+name]?.(new Event(name));this.dispatchEvent(new Event(name));}
  }).catch(error=>{this.onerror?.(error);this.dispatchEvent(new Event('error'));});}
  abort(){this.onabort?.(new Event('abort'));}
  upload=new EventTarget();
 }
 Object.defineProperty(window,'XMLHttpRequest',{value:FixtureXHR,writable:false});
 for(const name of ['WebSocket','EventSource'])Object.defineProperty(window,name,{value:class{constructor(){throw Error('원본 시안의 외부 통신은 비활성화되어 있습니다.');}},writable:false});
 navigator.sendBeacon=()=>false;window.open=()=>null;
 document.addEventListener('submit',event=>event.preventDefault(),true);
 // Keep allow-scripts-only sandboxing while delivering original React/Vue form handlers.
 function submit(form,submitter,event){
  if(!form||event.defaultPrevented||submitter?.disabled)return;
  event.preventDefault();
  if(form.reportValidity())form.dispatchEvent(new SubmitEvent('submit',{bubbles:true,cancelable:true,submitter:submitter||null}));
 }
 document.addEventListener('click',event=>{
  const control=event.target instanceof Element?event.target.closest('button,input'):null;
  if(control&&['submit','image'].includes(control.type))submit(control.form,control,event);
 });
 document.addEventListener('keydown',event=>{
  const control=event.target;
  if(event.key==='Enter'&&!event.isComposing&&control instanceof HTMLInputElement&&['text','search','email','password','number','url','tel'].includes(control.type))submit(control.form,control.form?.querySelector('button[type="submit"],button:not([type]),input[type="submit"]'),event);
 });
})();
