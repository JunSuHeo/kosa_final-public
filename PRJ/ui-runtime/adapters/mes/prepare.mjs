import ts from 'typescript';
import fs from 'node:fs';import path from 'node:path';import crypto from 'node:crypto';
import {labels,planRemarkBinding}from './instrument.mjs';
import {apiFixtures}from './fixture-schema.mjs';
import {bindDynamicScreens}from './bindings.mjs';
const [app,work]=process.argv.slice(2),here=path.join(app,'.studio-native'),src=path.join(app,'src');
function files(dir){return fs.readdirSync(dir,{withFileTypes:true}).flatMap(e=>e.isDirectory()?files(path.join(dir,e.name)):[path.join(dir,e.name)]);}
const fixtures=apiFixtures(src);
fs.writeFileSync(path.join(here,'api-fixtures.json'),JSON.stringify(fixtures.endpoints));
fs.writeFileSync(path.join(here,'state-fixtures.json'),JSON.stringify(fixtures.states));
const pages=files(path.join(src,'app')).filter(f=>/Page\.tsx$|(?:Dialog|Modal|Popup)[^/]*\.tsx$/.test(f));
const screens=[];let registry='';
for(const [i,file]of pages.entries()){
 const code=fs.readFileSync(file,'utf8'),relative=path.relative(src,file).replaceAll('\\','/');
 const named=[...code.matchAll(/export\s+(?:default\s+)?function\s+(\w+)/g)].map(m=>m[1]);
 const basename=path.basename(file,'.tsx'),name=named.find(n=>n===basename)||named.find(n=>/Page|Dialog/.test(n));
 const defaultExport=/export\s+default\s/.test(code);
 if(!name&&!defaultExport)throw Error('No page export: '+relative);
 const id='mes-screen-'+crypto.createHash('sha256').update(relative).digest('hex').slice(0,20);
 const elements=labels(code,relative).map(({id,label})=>({id,label,operations:['label']}));
 if(/production\/plan\/ProductionPlan(?:Entry|Update)Page.tsx$/.test(relative))elements.push({id:'production-plan.remark',label:'비고',operations:['control','options','required']});
 const binding=planRemarkBinding(code,relative);
 if(binding)elements.push({id:binding.id,label:binding.label,operations:binding.operations});
 screens.push({id,path:'mes_fe/src/'+relative,title:elements.find(e=>/등록|현황|관리|계획|조회/.test(e.label))?.label||basename,
  kind:/Dialog|Modal|Popup/.test(basename)?'dialog':'page',expected_headings:labels(code,relative).filter(e=>e.tag==='h1').map(e=>e.label),elements});
 registry+=`${JSON.stringify(id)}:lazy(()=>import(${JSON.stringify('../src/'+relative)}).then(m=>({default:m[${JSON.stringify(defaultExport?'default':name)}]}))),\n`;
}
// Resolve JSX ancestors, so a comparison in a callback cannot select the next screen by mistake.
for(const host of [...screens]){
 const file=path.join(app,host.path.slice('mes_fe/'.length)),code=fs.readFileSync(file,'utf8');
 const tree=ts.createSourceFile(file,code,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
 const imports=[...code.matchAll(/import\s+(?:\{\s*)?(\w+)(?:\s*\})?\s*from\s*["']([^"']+)["']/g)];
 function walk(node){
  if(ts.isIfStatement(node)){
   const tests=[...node.expression.getText(tree).matchAll(/(\w+) === ["'](register|create|detail|edit)["']/g)];
   const children=[];function childWalk(child){if(ts.isJsxSelfClosingElement(child)||ts.isJsxOpeningElement(child))children.push(child.tagName.getText(tree));ts.forEachChild(child,childWalk);}childWalk(node.thenStatement);
   for(const name of children){
    const imp=imports.find(i=>i[1]===name);if(!imp)continue;
    const target=path.resolve(path.dirname(file),imp[2])+'.tsx',entry=screens.find(s=>path.resolve(app,s.path.slice('mes_fe/'.length))===target);if(!entry)continue;
    for(const [index,test]of tests.entries()){
     const stateFile=files(path.dirname(file)).filter(f=>/\.tsx?$/.test(f)).find(f=>new RegExp('\\[\\s*'+test[1]+'\\s*,').test(fs.readFileSync(f,'utf8')))||file;
     const binding={id:host.id,path:path.relative(src,stateFile),state:test[1],value:test[2]};
     if(index===0&&!entry.host)entry.host=binding;
     else if(!screens.some(s=>s.path===entry.path&&s.host?.state===binding.state&&s.host?.value===binding.value))screens.push({...entry,id:entry.id+'-'+test[2],title:entry.title+' '+test[2],host:binding});
    }
   }
  }
  ts.forEachChild(node,walk);
 }walk(tree);
}
const appCode=fs.readFileSync(path.join(src,'app/App.tsx'),'utf8');
const rootImports=[...appCode.matchAll(/const (\w+)[^\n]*import\("([^" ]+)"\)/g)];
const appTree=ts.createSourceFile('App.tsx',appCode,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX),routes=[];
function appWalk(node){
 if(ts.isJsxSelfClosingElement(node)||ts.isJsxOpeningElement(node)){
  const imp=rootImports.find(i=>i[1]===node.tagName.getText(appTree));
  if(imp){
   for(let parent=node.parent;parent;parent=parent.parent){
    if(ts.isIfStatement(parent)){for(const test of parent.expression.getText(appTree).matchAll(/currentPage === ["']([^"']+)["']/g))routes.push({route:test[1],path:'mes_fe/src/app/'+imp[2].replace(/^.\//,'')+'.tsx'});break;}
    if(ts.isBinaryExpression(parent)&&parent.operatorToken.kind===ts.SyntaxKind.AmpersandAmpersandToken){
     const tests=[...parent.left.getText(appTree).matchAll(/currentPage === "([^"]+)"/g)];
     for(const test of tests)routes.push({route:test[1],path:'mes_fe/src/app/'+imp[2].replace(/^.\//,'')+'.tsx'});
     if(tests.length)break;
    }
   }
  }
 }
 ts.forEachChild(node,appWalk);
}appWalk(appTree);
for(const screen of [...screens]){
 const exact=routes.filter(r=>r.path===screen.path);
 const route=exact[0]||routes.find(r=>path.dirname(r.path)===path.dirname(screen.path));
 if(route)screen.route=route.route;
 screen.render_app=!!(screen.host||exact.length);
 for(const alternative of exact.slice(1))screens.push({...screen,id:screen.id+'-'+alternative.route,title:screen.title+' '+alternative.route,route:alternative.route});
}
// Preserve tab containers above nested boards (for example shipping plan -> shipping order).
const parents=[];
for(const parent of screens.filter(s=>s.kind==='page')){
 const file=path.join(app,parent.path.slice('mes_fe/'.length)),code=fs.readFileSync(file,'utf8');
 const imports=[...code.matchAll(/import\s+(?:\{\s*)?(\w+)(?:\s*\})?\s*from\s*["']([^"']+)["']/g)];
 for(const match of code.matchAll(/(\w+) === ["']([^"']+)["']\s*&&\s*<([A-Z]\w+)/g)){
  const imp=imports.find(i=>i[1]===match[3]);if(!imp||!new RegExp('\\[\\s*'+match[1]+'\\s*,').test(code))continue;
  const childPath=path.resolve(path.dirname(file),imp[2])+'.tsx';
  const child=screens.find(s=>path.resolve(app,s.path.slice('mes_fe/'.length))===childPath);
  if(child)parents.push({child:child.id,parent:parent.id,path:parent.path.slice('mes_fe/src/'.length),state:match[1],value:match[2]});
 }
}
for(const screen of screens){
 let outer=screen.host?.id||screen.id;const chain=screen.host?[screen.host]:[],seen=new Set();
 while(!seen.has(outer)){
  seen.add(outer);const edge=parents.find(p=>p.child===outer);if(!edge)break;
  chain.push({id:edge.parent,path:edge.path,state:edge.state,value:edge.value});outer=edge.parent;
 }
 if(chain.length){screen.host={...chain[0],id:outer,chain};const root=screens.find(s=>s.id===outer);if(root?.route){screen.route=root.route;screen.render_app=true;}}
}
bindDynamicScreens(screens);
// Inline popups are distinct supported states, not just files with Dialog in their name.
for(const screen of [...screens]){
 if(screen.kind!=='page')continue;
 const code=fs.readFileSync(path.join(app,screen.path.slice('mes_fe/'.length)),'utf8');
 const tree=ts.createSourceFile(screen.path,code,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX),states=new Set();
 function walk(node){
  if((ts.isJsxOpeningElement(node)||ts.isJsxSelfClosingElement(node))&&/Dialog|Modal|Popup/.test(node.tagName.getText(tree))){
   const open=node.attributes.properties.find(p=>ts.isJsxAttribute(p)&&['open','isOpen'].includes(p.name.getText(tree)));
   if(open?.initializer&&ts.isJsxExpression(open.initializer)&&open.initializer.expression&&(ts.isIdentifier(open.initializer.expression)||ts.isPropertyAccessExpression(open.initializer.expression))){
    const expression=open.initializer.expression;
    const state=ts.isPropertyAccessExpression(expression)?expression.name.text:expression.text;
    const ownFile=path.join(app,screen.path.slice('mes_fe/'.length));
    const candidates=[ownFile,...files(path.dirname(ownFile)).filter(file=>/\.tsx?$/.test(file)&&file!==ownFile)];
    const stateFile=candidates.find(file=>new RegExp('\\[\\s*'+state+'[,\\s]').test(fs.readFileSync(file,'utf8')));
    if(stateFile)states.add(JSON.stringify({state,path:path.relative(src,stateFile),component:node.tagName.getText(tree)}));
   }
  }
  ts.forEachChild(node,walk);
 }
 walk(tree);
 for(const serialized of states){
  const {state,path:statePath,component}=JSON.parse(serialized);
  const popup=pages.find(file=>path.basename(file,'.tsx')===component);
  const popupElements=popup?labels(fs.readFileSync(popup,'utf8'),path.relative(src,popup)).map(({id,label})=>({id,label,operations:['label']})):[];
  screens.push({...screen,id:screen.id+'-'+crypto.createHash('sha256').update(state).digest('hex').slice(0,8),kind:'inline_dialog',
   title:screen.title+' 팝업 '+state,owner_screen_id:screen.id,elements:[...screen.elements,...popupElements],popup_component:component,host:{...(screen.host||{id:screen.id}),chain:[...(screen.host?.chain||(screen.host?[screen.host]:[])),{id:screen.id,path:statePath,state,value:true}]}});
 }
}
for(const screen of screens)if(screen.kind==='dialog')screen.source_only=true;
const version=crypto.createHash('sha256').update(JSON.stringify(screens)).digest('hex');
const catalog={version,app:'mes_fe',screens,external_apps:[{route:'decision-dashboard',reason:'관리자 웹 밖의 대시보드 앱'}]};
fs.writeFileSync(path.join(here,'catalog.json'),JSON.stringify(catalog));
fs.writeFileSync(path.join(here,'registry.ts'),`import {lazy} from 'react';export const registry={${registry}};`);
fs.writeFileSync(path.join(work,'catalog.json'),JSON.stringify(catalog));
// Keep original font family/style, remove the remote CSS import forbidden by the runtime CSP.
const fonts=path.join(src,'styles/fonts.css');fs.writeFileSync(fonts,fs.readFileSync(fonts,'utf8').replace(/@import\s+url\([^;]+;/g,'@font-face { font-family: "Noto Sans KR"; src: url("../../.studio-native/NotoSansKR.ttf") format("truetype"); font-weight: 100 900; font-style: normal; font-display: swap; }'));
if(fs.existsSync(path.join(app,'public/logo.svg')))fs.copyFileSync(path.join(app,'public/logo.svg'),path.join(here,'logo.svg'));
