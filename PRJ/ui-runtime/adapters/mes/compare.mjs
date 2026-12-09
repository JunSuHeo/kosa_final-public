import fs from 'node:fs';import path from 'node:path';
export async function openFrame(page,url){
 await page.goto(url.replace('127.0.0.1','localhost')+'?studio-host=1');
 const element=await page.locator('iframe').elementHandle(),frame=await element.contentFrame();
 try{await frame.waitForSelector('#root',{state:'attached',timeout:10000});}catch(error){throw Error('Frame root unavailable: '+frame.url()+' '+(await frame.locator('body').innerText().catch(()=>'' )).slice(0,200));}return frame;
}
export async function send(page,entry,changes=[],previewInputs=[]){
 await page.evaluate(({entry,changes,previewInputs})=>document.querySelector('iframe').contentWindow.postMessage({type:'studio-screen',version:2,screen:{id:entry.id,source_screen_id:entry.id,native_changes:changes,preview_inputs:previewInputs},screens:[]},'*'),{entry,changes,previewInputs});
}
async function structure(frame,normalize=false){
 return frame.evaluate(normalize=>[...document.querySelectorAll('#root *')].filter(e=>!e.closest('[data-comparison-ignore]')).map(e=>{
  const rect=e.getBoundingClientRect();return {tag:e.tagName,text:[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').replaceAll(normalize?'특이사항':'\u0000','비고'),
   class:typeof e.className==='string'?e.className:e.className?.baseVal,
   box:[rect.x,rect.y,rect.width,rect.height].map(n=>Math.round(n*100)/100),
   type:e.getAttribute('type'),disabled:e.hasAttribute('disabled'),placeholder:e.getAttribute('placeholder'),value:e.value};
 }),normalize);
}
export async function compare(page,url,catalog,work){
 const entry=catalog.screens.find(s=>s.path.endsWith('/ProductionPlanEntryPage.tsx')&&s.kind==='page');
 if(!entry)throw Error('Production plan register is missing');
 const label=entry.elements.find(e=>e.label==='비고'&&e.operations.includes('label'));
 const baseline=await openFrame(page,url+'/baseline.html');
 await baseline.getByRole('button',{name:'생산관리',exact:true}).click();
 await baseline.getByRole('button',{name:'생산계획',exact:true}).click();
 await baseline.getByRole('button',{name:'생산계획 등록',exact:true}).click();
 await baseline.getByRole('heading',{name:'생산계획 등록',exact:true}).waitFor();
 await baseline.evaluate(()=>document.fonts.ready);
 await page.waitForTimeout(300);
 const source=await structure(baseline);
 const original=await page.screenshot({path:path.join(work,'source.png'),animations:'disabled'});
 const sourceMask=await page.screenshot({path:path.join(work,'source-label-masked.png'),mask:[baseline.getByText('비고',{exact:true}).first()],animations:'disabled'});
 const sourceCell=baseline.getByText('비고',{exact:true}).first().locator('xpath=following-sibling::td[1]');
 await sourceCell.evaluate(e=>e.setAttribute('data-comparison-ignore',''));
 const outsideSource=await structure(baseline);
 const native=await openFrame(page,url+'/index.html');
 await native.waitForFunction(()=>window.__studioCatalog,null,{timeout:10000});
 await send(page,entry);await native.getByRole('heading',{name:'생산계획 등록',exact:true}).waitFor();await native.evaluate(()=>document.fonts.ready);await page.waitForTimeout(300);
 if(JSON.stringify(source)!==JSON.stringify(await structure(native)))throw Error('Unmodified native screen differs from original App navigation');
 const unmodified=await page.screenshot({path:path.join(work,'native.png'),animations:'disabled'});
 if(!original.equals(unmodified))throw Error('Unmodified source/native pixels differ');
 await send(page,entry,[],['생산완료예정일']);
 const completionDate=native.getByLabel('생산완료예정일',{exact:true});
 await completionDate.waitFor();
 const dateRow=native.getByRole('row').filter({hasText:'생산계획일'}).first();
 const nextRow=dateRow.locator('xpath=following-sibling::tr[1]');
 if(await nextRow.getByLabel('생산완료예정일',{exact:true}).count()!==1||await completionDate.getAttribute('type')!=='date')
  throw Error('Completion date must be a date input directly after the original plan date row');
 await completionDate.fill('2026-12-20');
 if(await completionDate.inputValue()!=='2026-12-20')throw Error('Completion date input is not usable');
 await completionDate.blur();
 await page.screenshot({path:path.join(work,'completion-date.png'),animations:'disabled'});
 await send(page,entry);
 await completionDate.waitFor({state:'detached'});
 if(JSON.stringify(source)!==JSON.stringify(await structure(native)))throw Error('Original toggle did not restore the source layout');
 await send(page,entry,[{element_id:label.id,operation:'label',label:'특이사항'}]);
 await native.getByText('특이사항',{exact:true}).waitFor();await page.waitForTimeout(100);
 if(JSON.stringify(source)!==JSON.stringify(await structure(native,true)))throw Error('Label change alters other source elements');
 const labelMask=await page.screenshot({path:path.join(work,'label-masked.png'),mask:[native.getByText('특이사항',{exact:true})],animations:'disabled'});
 if(!sourceMask.equals(labelMask))throw Error('Label change alters pixels outside original label cell');
 await send(page,entry,[{element_id:'production-plan.remark',operation:'control',control:'select'},
  {element_id:'production-plan.remark',operation:'options',options:['일반','긴급']},
  {element_id:'production-plan.remark',operation:'required',required:true}]);
 await page.waitForTimeout(200);
 const nativeCell=native.getByText('비고',{exact:true}).first().locator('xpath=following-sibling::td[1]');
 await nativeCell.getByRole('combobox').waitFor();
 await nativeCell.evaluate(e=>e.setAttribute('data-comparison-ignore',''));
 if(JSON.stringify(outsideSource)!==JSON.stringify(await structure(native)))throw Error('Select change alters other source fields/layout');
 await nativeCell.getByRole('combobox').click();await native.getByRole('option',{name:'긴급',exact:true}).click();
 if(!await nativeCell.getByRole('combobox').textContent().then(t=>t.includes('긴급')))throw Error('Native select does not keep controlled form state');
 await page.screenshot({path:path.join(work,'select.png'),animations:'disabled'});
 // Exercise the real source handlers, including Studio's navigation round trip.
 await page.evaluate(({catalog,entry})=>{
  const screens=catalog.screens.filter(s=>!s.source_only).map(s=>({id:s.id,source_screen_id:s.id,native_changes:s.id===entry.id?[
   {element_id:'production-plan.remark',operation:'control',control:'select'},
   {element_id:'production-plan.remark',operation:'options',options:['일반','긴급']}]:[]}));
  const frame=document.querySelector('iframe');
  window.addEventListener('message',event=>{if(event.source!==frame.contentWindow||event.data?.type!=='studio-navigate')return;
   const screen=screens.find(s=>s.id===event.data.screenId);if(screen)frame.contentWindow.postMessage({type:'studio-screen',version:2,screen,screens},'*');});
  frame.contentWindow.postMessage({type:'studio-screen',version:2,screen:screens.find(s=>s.id===entry.id),screens},'*');
 },{catalog,entry});
 await native.getByPlaceholder('검색 버튼을 클릭하세요').click();
 const dialog=native.getByRole('dialog');await dialog.getByText('합성 품목',{exact:true}).click();
 await dialog.getByRole('button',{name:'선택',exact:true}).click();
 await native.getByRole('button',{name:'추가',exact:true}).click();
 await native.getByRole('button',{name:'저장',exact:true}).click();
 await native.getByRole('heading',{name:'생산계획',exact:true}).waitFor();
 await native.getByRole('row').filter({hasText:'긴급'}).click();
 await native.getByRole('heading',{name:'생산계획 상세',exact:true}).waitFor();
 const detailRemark=native.getByText('비고',{exact:true}).first().locator('xpath=following-sibling::td[1]');
 if(!await detailRemark.innerText().then(text=>text.includes('긴급'))&&!await detailRemark.locator('input').inputValue().then(value=>value==='긴급'))throw Error('Saved synthetic row selection was reset by source navigation');
 await native.getByRole('button',{name:'삭제',exact:true}).click();
 await native.getByRole('dialog').getByRole('button',{name:'확인',exact:true}).click();
 await native.getByRole('heading',{name:'생산계획',exact:true}).waitFor();
 if(await native.getByRole('row').filter({hasText:'긴급'}).count())throw Error('Synthetic delete did not remove saved row');
 for(const [suffix,count] of [['Board',1],['Entry',2],['View',1],['Update',1]]){
  const target=catalog.screens.find(s=>s.kind==='page'&&s.path.endsWith('/ProductionPlan'+suffix+'Page.tsx'));
  const changes=target.elements.filter(e=>e.label==='비고'&&e.operations.includes('label')).map(e=>({element_id:e.id,operation:'label',label:'생산특이사항'}));
  if(changes.length!==count)throw Error('Missing production plan remark binding: '+suffix);
  await send(page,target,changes);
  await native.waitForFunction(count=>[...document.querySelectorAll('th,td')].filter(c=>c.textContent.trim()==='생산특이사항').length===count,count);
  await send(page,target);
  await native.waitForFunction(count=>[...document.querySelectorAll('th,td')].filter(c=>c.textContent.trim()==='비고').length===count,count);
 }
 return {production_remark_labels:true,original_pixels:true,inline_completion_date:true,label_only_pixels:true,other_fields_preserved:true,controlled_select:true,source_save_detail_delete:true,opaque_origin:true};
}
