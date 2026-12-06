// Read TypeScript declarations, without loading target modules or its tsconfig/plugins.
import ts from 'typescript';import path from 'node:path';import fs from 'node:fs';
export function apiFixtures(src){
 const directory=path.join(src,'app/api');const files=fs.readdirSync(directory).filter(f=>f.endsWith('.ts')).map(f=>path.join(directory,f));
 function sourceFiles(dir){return fs.readdirSync(dir,{withFileTypes:true}).flatMap(entry=>entry.isDirectory()?sourceFiles(path.join(dir,entry.name)):/\.tsx?$/.test(entry.name)?[path.join(dir,entry.name)]:[]);}
 const program=ts.createProgram(sourceFiles(src),{target:ts.ScriptTarget.ESNext,module:ts.ModuleKind.ESNext,moduleResolution:ts.ModuleResolutionKind.Bundler,skipLibCheck:true,allowSyntheticDefaultImports:true,baseUrl:src,paths:{'@/*':['*']}});
 const checker=program.getTypeChecker(),endpoints={};
 function sample(type,key='',depth=0,seen=new Set()){
  if(depth>5||seen.has(type))return null;
  if(type.isUnion()){const useful=type.types.filter(t=>!(t.flags&(ts.TypeFlags.Null|ts.TypeFlags.Undefined)));return sample(useful[0],key,depth,new Set(seen));}
  if(type.isStringLiteral())return type.value;
  if(type.flags&ts.TypeFlags.NumberLike)return /totalPages|totalElements|size/.test(key)?1:1;
  if(type.flags&ts.TypeFlags.BooleanLike)return true;
  if(type.flags&ts.TypeFlags.StringLike){
   if(/imgPaths|imagePath|attachFile|filePath|photo/i.test(key))return '';
   if(/date|regDt|createdAt|updatedAt/i.test(key))return '2026-12-06';
   if(/email/i.test(key))return 'demo@example.invalid';
   if(/status/i.test(key))return 'WAIT';if(/role/i.test(key))return 'ROLE_ADMIN';
   if(/id$|sq$|no$|code/i.test(key))return 'DEMO-001';
   return '합성 '+(key||'값');
  }
  if(checker.isArrayType(type)||checker.isTupleType(type)){const element=checker.getTypeArguments(type)[0];return element?[sample(element,key,depth+1,new Set(seen))]:[];}
  seen.add(type);const result={};
  for(const prop of checker.getPropertiesOfType(type)){
   if(prop.flags&ts.SymbolFlags.Method)continue;
   const declaration=prop.valueDeclaration||prop.declarations?.[0];if(!declaration)continue;
   result[prop.name]=sample(checker.getTypeOfSymbolAtLocation(prop,declaration),prop.name,depth+1,new Set(seen));
  }
  return result;
 }
 for(const file of files){const tree=program.getSourceFile(file);const constants={};
  function scan(node){
   if(ts.isVariableDeclaration(node)&&ts.isIdentifier(node.name)&&node.initializer&&ts.isStringLiteral(node.initializer))constants[node.name.text]=node.initializer.text;
   ts.forEachChild(node,scan);
  }scan(tree);
  function walk(node){
   if(ts.isCallExpression(node)&&node.typeArguments?.length&&/^(?:post|get|put|delete)Json$/.test(node.expression.getText(tree))){
    const arg=node.arguments[0];let url;
    if(arg&&ts.isStringLiteral(arg))url=arg.text;
    else if(arg&&ts.isTemplateExpression(arg)&&arg.templateSpans.length===1&&ts.isIdentifier(arg.templateSpans[0].expression)){
     const base=constants[arg.templateSpans[0].expression.text];if(base)url=arg.head.text+base+arg.templateSpans[0].literal.text;
    }
    if(url&&!/\/(save|delete|update|register|create)/.test(url))endpoints[url]=sample(checker.getTypeFromTypeNode(node.typeArguments[0]));
   }
   ts.forEachChild(node,walk);
  }walk(tree);
 }
 const states={};
 for(const tree of program.getSourceFiles().filter(file=>file.fileName.startsWith(src+'/'))){
  function walk(node){
   if(ts.isVariableDeclaration(node)&&ts.isArrayBindingPattern(node.name)&&node.initializer&&ts.isCallExpression(node.initializer)&&node.initializer.expression.getText(tree)==='useState'&&node.initializer.typeArguments?.length){
    const argument=node.initializer.arguments[0];
    if(argument&&(argument.kind===ts.SyntaxKind.NullKeyword||argument.getText(tree)==='undefined')){
     const file=path.relative(src,tree.fileName),key=node.name.elements[0].getText(tree);
     (states[file]??={})[key]=sample(checker.getTypeFromTypeNode(node.initializer.typeArguments[0]),key);
    }
   }
   ts.forEachChild(node,walk);
  }walk(tree);
 }
 return {endpoints,states};
}
