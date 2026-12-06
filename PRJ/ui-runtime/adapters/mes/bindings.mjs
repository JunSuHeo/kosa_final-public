// Developer bindings for dynamic component maps, switch branches and wrapper-only pages.
// These are source state/element references, never model-generated layout or executable instructions.
export function bindDynamicScreens(screens){
 const find=suffix=>{const screen=screens.find(s=>s.path.endsWith(suffix)&&s.kind==='page');if(!screen)throw Error('MES adapter source missing: '+suffix);return screen;};
 const bind=(suffix,rootSuffix,route,states={})=>{
  const screen=find(suffix),root=find(rootSuffix),file=root.path.slice('mes_fe/src/'.length);
  screen.route=route;screen.render_app=true;screen.host={id:root.id,chain:Object.entries(states).map(([state,value])=>({id:root.id,path:file,state,value}))};
  return screen;
 };
 bind('/inventory-adjustment/InventoryAdjustmentListPage.tsx','/inventory-adjustment/InventoryAdjustmentPage.tsx','inventory-adjustment');
 bind('/notice/NoticeListPage.tsx','/notice/NoticePage.tsx','notice');
 bind('/user-authority-info/UserAuthorityInfoRegisterPage.tsx','/user-authority-info/UserAuthorityInfoPage.tsx','user-authority-info');
 const unitRoot='/unit-price-standard/UnitPriceStandardPage.tsx';
 for(const [name,states]of Object.entries({UnitPriceStandardListPage:{pageMode:'standard',viewType:'list'},UnitPriceHistoryPage:{pageMode:'history',viewType:'list'},UnitPriceStandardRegisterPage:{pageMode:'standard',viewType:'register'},UnitPriceStandardDetailPage:{pageMode:'standard',viewType:'detail',selectedId:1}})){
  bind('/unit-price-standard/'+name+'.tsx',unitRoot,'unit-price-standard',states);
 }
 const unit=bind('/unit-price-standard/UnitPriceStandardRegisterPage.tsx',unitRoot,'unit-price-standard',{pageMode:'standard',viewType:'register'});
 screens.push({...unit,id:unit.id+'-edit',title:unit.title+' edit',host:{id:find(unitRoot).id,chain:[{id:find(unitRoot).id,path:find(unitRoot).path.slice('mes_fe/src/'.length),state:'viewType',value:'edit'},{id:find(unitRoot).id,path:find(unitRoot).path.slice('mes_fe/src/'.length),state:'selectedId',value:1}]}});
 const item=bind('/item-info/ItemRegisterPage.tsx','/item-info/ItemInfoPage.tsx','item-info');
 item.host.chain=[{id:item.host.id,path:'app/pages/standard-info/item-info/useItemManagement.ts',state:'pageMode',value:'register'}];
 screens.push({...item,id:item.id+'-edit',title:item.title+' edit',host:{...item.host,chain:[{...item.host.chain[0],value:'edit'}]}});
 for(const [directory,prefix,type]of [['incoming-inspection','Incoming','incoming'],['frequent-inspection','Frequent','frequent'],['shipping-inspection','Shipping','shipping']]){
  for(const [suffix,mode]of [['List','list'],['Register','register'],['Detail','detail']]){
   const screen=bind('/inspection-standard/'+directory+'/'+prefix+'Inspection'+suffix+'Page.tsx','/inspection-standard/InspectionStandardPage.tsx','inspection-standard',{inspectionType:type,viewMode:mode,selectedId:1});
   if(mode==='register')screens.push({...screen,id:screen.id+'-edit',title:screen.title+' edit',host:{...screen.host,chain:screen.host.chain.map(state=>state.state==='viewMode'?{...state,value:'edit'}:state)}});
  }
 }
 const auth=screens.find(s=>s.path.endsWith('/LoginPage.tsx'));if(auth)auth.standalone=true;
 const auxiliary=new Set(['mes_fe/src/app/pages/equipment/spare-parts/SparePartsPage.tsx','mes_fe/src/app/pages/standard-info/inspection-standard/InspectionTypeListPage.tsx']);
 for(const screen of screens){if(!screen.render_app&&screen.kind==='page'&&!screen.standalone){
  if(!auxiliary.has(screen.path))throw Error('Developer screen binding required: '+screen.path);
  screen.source_only=true;
 }}
}
