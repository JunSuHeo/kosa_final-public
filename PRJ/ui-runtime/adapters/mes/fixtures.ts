import typedFixtures from './api-fixtures.json';
// Synthetic fixtures only; mutations stay in this iframe's memory.
let plans=[{planSq:1,itemSq:1,itemCode:'DEMO-001',itemName:'합성 품목',lineName:'1라인',planDate:'2026-12-06',planQty:100,productionSpeed:10,estimatedTime:10,remark:'합성 비고'}];
export const writes:any[]=[];
function payload(url:string,body:any){
 if(/\/system\/config/.test(url))return {'bom.mode':'ASSEMBLY','module.equipment':'Y','module.instrument':'Y','module.erp':'SELF'};
 if(/\/user\/detail/.test(url))return {staffSq:1,staffName:'합성 관리자',userId:'preview',role:'ROLE_ADMIN'};
 if(url==='/item/list'||url==='/item/detail'){
  const sample=(typedFixtures as any)['/item/list']?.[0]||{};
  const items=['제품','원자재','부자재'].map((accountType,index)=>({...sample,itemSq:index+1,itemCode:'DEMO-00'+(index+1),itemName:index?'합성 '+accountType:'합성 품목',accountType,productionSpeed:10,specs:[]}));
  return url.endsWith('/detail')?items.find(item=>item.itemSq===Number(body?.itemSq))||items[0]:items;
 }
 if(/\/production\/plan\/list/.test(url))return structuredClone(plans);
 if(url==='/production/plan/save'){
  writes.push({url,body});
  for(const row of Array.isArray(body)?body:[body]){
   const id=row.planSq??Math.max(0,...plans.map(plan=>plan.planSq))+1;
   const index=plans.findIndex(plan=>plan.planSq===id);
   const value={...plans[0],...row,planSq:id,itemName:row.itemName||'합성 품목'};
   if(index>=0)plans[index]=value;else plans.push(value);
  }
  return null;
 }
 if(url==='/production/plan/delete'){writes.push({url,body});plans=plans.filter(plan=>!(body.planIds||[]).includes(plan.planSq));return null;}
 if(/\/(save|delete|update|register|create|logout|login|upload|remove)(\/|$)/.test(url)){writes.push({url,body});return null;}
 if(/common-info\/list/.test(url))return [{detailSq:1,itemName:'라인구분',contentValues:['1라인','2라인'],valueList:[{valueSq:1,valueContent:'1라인'},{valueSq:2,valueContent:'2라인'}]}];
 if(/common-info\/detail/.test(url))return {detailSq:1,itemName:'라인구분',contentValues:['1라인','2라인'],valueList:[{valueSq:1,valueContent:'1라인'},{valueSq:2,valueContent:'2라인'}]};
 if(/\/activity-log\/list$|\/list-paged$|\/(page|search-page)$/.test(url))return {content:[],page:0,size:20,totalElements:0,totalPages:0};
 if(Object.hasOwn(typedFixtures,url))return structuredClone((typedFixtures as any)[url]);
 throw Error("합성 API fixture가 없습니다: "+url);
}
const send=async(url:string,body?:any)=>({data:{data:payload(url,body)},status:200,headers:{},config:{}});
const client={post:send,get:send,put:send,delete:send,patch:send,interceptors:{request:{use:()=>{}},response:{use:()=>{}}},defaults:{headers:{common:{}}}};
export default client;
