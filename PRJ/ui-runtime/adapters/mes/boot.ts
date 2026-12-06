import stateFixtures from './state-fixtures.json';
// Memory-only storage and transport. The opaque iframe never receives a real session.
const memory=new Map<string,string>();
Object.defineProperty(window,'localStorage',{value:{getItem:(k:string)=>memory.get(k)??null,setItem:(k:string,v:string)=>memory.set(k,String(v)),removeItem:(k:string)=>memory.delete(k),clear:()=>memory.clear()}});
Object.defineProperty(window,'sessionStorage',{value:window.localStorage});
window.fetch=async()=>{throw Error('MES preview network is disabled');};
window.XMLHttpRequest=class{open(){throw Error('MES preview network is disabled');}} as any;
window.WebSocket=class{constructor(){throw Error('MES preview network is disabled');}} as any;
window.EventSource=class{constructor(){throw Error('MES preview network is disabled');}} as any;
navigator.sendBeacon=()=>false;
window.open=()=>null;
const NativeDate=Date;class FixedDate extends NativeDate{constructor(...args:any[]){super(...(args.length?args:['2026-12-06T09:00:00+09:00']) as [any]);}static now(){return new NativeDate('2026-12-06T09:00:00+09:00').valueOf();}}
window.Date=FixedDate as DateConstructor;
(window as any).__studioLabel=(id:string,original:string)=>((window as any).__studioChanges||[]).find((c:any)=>c.element_id===id&&c.operation==='label')?.label??original;

(window as any).__studioState=(file:string,key:string,original:any)=>{
 const consumed: Set<string>=(window as any).__studioConsumed??=((new Set()));
 const identity=file+':'+key;if(consumed.has(identity))return original;
 const states=(window as any).__studioStates;
 if(states?.[file]&&Object.hasOwn(states[file],key)){consumed.add(identity);return states[file][key];}
 const hosts=((window as any).__studioHosts||[]).filter((h:any)=>h.path===file);
 const host=hosts.find((h:any)=>h.state===key)||hosts[0];if(!host)return original;
 if(key===host.state){consumed.add(identity);return host.value;}
 if(original===null&&/Id$/.test(key)){consumed.add(identity);return 1;}
 if((original===null||original===undefined)&&/^(selected|active|editing|target|detail)/i.test(key)&&(stateFixtures as any)[file]?.[key]!=null){consumed.add(identity);return structuredClone((stateFixtures as any)[file][key]);}
 return original;
};

localStorage.setItem("token","synthetic-preview-session");
localStorage.setItem("userInfo",JSON.stringify({staffSq:1,staffNo:"DEMO",staffName:"합성 관리자",userId:"preview",role:"ROLE_ADMIN"}));
localStorage.setItem("permissions","{}");
