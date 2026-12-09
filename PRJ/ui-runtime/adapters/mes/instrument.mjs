import ts from 'typescript';
import crypto from 'node:crypto';
const productionPlanEntry = 'app/pages/production/plan/ProductionPlanEntryPage.tsx';

// Keep the column key and its values intact. Only expressions rendering the
// shared column label in these two pages, and the read-only caption, are bound.
export function planRemarkBinding(code,file){
 const prefix='app/pages/production/plan/ProductionPlan';
 const screen=new Map([[prefix+'BoardPage.tsx','board'],[prefix+'EntryPage.tsx','entry'],[prefix+'ViewPage.tsx','view']]).get(file);
 if(!screen)return null;
 const id='production-plan.'+screen+(screen==='view'?'.remark-caption':'.remark-header');
 const tree=ts.createSourceFile(file,code,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX),edits=[];
 function walk(node){
  if(screen==='view'&&ts.isJsxSelfClosingElement(node)&&node.tagName.getText(tree)==='ReadonlyCell'){
   const caption=node.attributes.properties.find(p=>ts.isJsxAttribute(p)&&p.name.getText(tree)==='caption'&&p.initializer&&ts.isStringLiteral(p.initializer)&&p.initializer.text==='비고');
   if(caption)edits.push([caption.initializer.getStart(tree),caption.initializer.end,'{window.__studioLabel('+JSON.stringify(id)+',"비고")}']);
  }
  if(screen!=='view'&&ts.isPropertyAccessExpression(node)&&node.getText(tree)==='col.label'){
   let call=node.parent;
   while(call&&!ts.isCallExpression(call))call=call.parent;
   if(call?.expression.getText(tree)==='productionPlanColumns.map'){
    edits.push([node.getStart(tree),node.end,'(col.key==="remark"?window.__studioLabel('+JSON.stringify(id)+',col.label):col.label)']);
   }
  }
  ts.forEachChild(node,walk);
 }
 walk(tree);
 return edits.length?{id,label:'비고',operations:['label'],edits}:null;
}

export function labels(code,file){
 const tree=ts.createSourceFile(file,code,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX), result=[];
 function walk(node){
  if(ts.isJsxElement(node)&&node.children.length===1&&ts.isJsxText(node.children[0])){
   const text=node.children[0].text.trim();
   if(text&&text.length<160&&/[가-힣]/.test(text)){
    const id='mes-'+crypto.createHash('sha256').update(file+':'+node.pos).digest('hex').slice(0,20);
    result.push({id,label:text,tag:node.openingElement.tagName.getText(tree),start:node.children[0].getStart(tree),end:node.children[0].end,
      attribute:node.openingElement.tagName.end});
   }
  }
  ts.forEachChild(node,walk);
 }
 walk(tree);return result;
}
export function instrument(code,id,root){
 if(!/\.tsx?$/.test(id))return null;
 const file=id.slice(root.length+1), edits=[];
 const binding=planRemarkBinding(code,file);
 if(binding)edits.push(...binding.edits);
 const tree=ts.createSourceFile(file,code,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
 let routing=false;
 function stateWalk(node){
  if(ts.isVariableDeclaration(node)&&ts.isArrayBindingPattern(node.name)&&node.initializer&&ts.isCallExpression(node.initializer)&&node.initializer.expression.getText(tree)==='useState'&&node.initializer.arguments.length===1){
   const arg=node.initializer.arguments[0], key=node.name.elements[0].getText(tree);
   const route=true;
   edits.push([arg.getStart(tree),arg.end,'window.__studioState('+JSON.stringify(file)+','+JSON.stringify(key)+','+arg.getText(tree)+')'+(route?','+JSON.stringify(file)+','+JSON.stringify(key):'')]);
   if(route){edits.push([node.initializer.expression.getStart(tree),node.initializer.expression.end,'useStudioState']);routing=true;}
  }
  ts.forEachChild(node,stateWalk);
 }
 stateWalk(tree);
 if(routing)edits.push([0,0,'import {useStudioState} from "studio-native-control";\n']);
 // Native browser dialogs cannot run in the opaque iframe. Use MES's own
 // asynchronous confirmation component for its literal confirmation prompts.
 let confirmations=false;const asyncHandlers=new Set();
 function dialogs(node){
  if(file.startsWith('app/pages/')&&ts.isCallExpression(node)&&node.expression.getText(tree)==='confirm'&&node.arguments.length===1&&ts.isStringLiteral(node.arguments[0])){
   let handler=node.parent;while(handler&&!ts.isArrowFunction(handler)&&!ts.isFunctionExpression(handler)&&!ts.isFunctionDeclaration(handler))handler=handler.parent;
   if(!handler)throw Error('Unsupported native confirmation: '+file);
   if(!handler.modifiers?.some(m=>m.kind===ts.SyntaxKind.AsyncKeyword)&&!asyncHandlers.has(handler)){
    edits.push([handler.getStart(tree),handler.getStart(tree),'async ']);asyncHandlers.add(handler);
   }
   edits.push([node.getStart(tree),node.end,'(await studioConfirm('+node.arguments[0].getText(tree)+'))']);confirmations=true;
  }
  ts.forEachChild(node,dialogs);
 }
 dialogs(tree);
 if(confirmations)edits.push([0,0,'import {showConfirm as studioConfirm} from "@/app/utils/confirm";\n']);
 for(const item of labels(code,file)){
  edits.push([item.start,item.end,'{window.__studioLabel('+JSON.stringify(item.id)+','+JSON.stringify(item.label)+')}']);
  // Native HTML tags can carry a binding marker; custom components may not forward it.
 }
 if(file===productionPlanEntry){
  const rows=[];
  function findPlanDate(node){
   if(ts.isJsxSelfClosingElement(node)&&node.tagName.getText(tree)==='input'&&
      node.attributes.properties.some(prop=>ts.isJsxAttribute(prop)&&prop.name.getText(tree)==='value'&&
       prop.initializer?.getText(tree)==='{form.planDate}')){
    const cell=node.parent;
    const row=cell.parent;
    if(ts.isJsxElement(cell)&&cell.openingElement.tagName.getText(tree)==='td'&&
       ts.isJsxElement(row)&&row.openingElement.tagName.getText(tree)==='tr')rows.push({row,cell,input:node});
   }
   ts.forEachChild(node,findPlanDate);
  }
  findPlanDate(tree);
  if(rows.length!==1)throw Error('Expected one production plan date anchor');
  const {row,cell,input}=rows[0];
  const label=row.children.filter(ts.isJsxElement)[0];
  const classes=node=>node.attributes.properties.find(prop=>ts.isJsxAttribute(prop)&&
    prop.name.getText(tree)==='className'&&prop.initializer&&ts.isStringLiteral(prop.initializer))?.initializer.text;
  const values=[row.openingElement,label.openingElement,cell.openingElement,input].map(classes);
  if(values.some(value=>value===undefined))throw Error('Expected production plan date styles');
  const [rowClass,labelClass,cellClass,inputClass]=values.map(value=>JSON.stringify(value));
  edits.push([row.end,row.end,`<StudioCompletionDateRow rowClass={${rowClass}} labelClass={${labelClass}} cellClass={${cellClass}} inputClass={${inputClass}} />`]);
  edits.push([0,0,'import { StudioCompletionDateRow } from "studio-native-control";\n']);
 }
 // Explicit developer binding, retaining the source's controlled value/onChange and UI components.
 if(/production\/plan\/ProductionPlan(?:Entry|Update)Page.tsx$/.test(file)){
  let bound=false;
  function bindInput(node){
   if(ts.isJsxSelfClosingElement(node)&&node.tagName.getText(tree)==='Input'){
    const value=node.attributes.properties.find(p=>ts.isJsxAttribute(p)&&p.name.getText(tree)==='value');
    if(value?.initializer&&ts.isJsxExpression(value.initializer)&&value.initializer.expression?.getText(tree)==='form.remark'){
     edits.push([node.tagName.getStart(tree),node.tagName.end,'StudioRemarkInput studioFile='+JSON.stringify(file)]);bound=true;
    }
   }
   ts.forEachChild(node,bindInput);
  }
  bindInput(tree);
  if(bound)edits.push([0,0,'import { StudioRemarkInput } from "studio-native-control";\n']);
 }
 // Public assets remain on the bundle origin, never at the host's origin root.
 for(const match of code.matchAll(/(["'])\/(logo\.svg)\1/g))edits.push([match.index,match.index+match[0].length,JSON.stringify('./'+match[2])]);
 edits.sort((a,b)=>b[0]-a[0]);for(const [start,end,value]of edits)code=code.slice(0,start)+value+code.slice(end);
 return {code,map:null};
}
