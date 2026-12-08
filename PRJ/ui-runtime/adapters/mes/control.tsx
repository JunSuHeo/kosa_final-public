import {useState,useCallback,useId} from 'react';
import {Input} from '../src/app/components/ui/input';
import {Select,SelectContent,SelectItem,SelectTrigger,SelectValue} from '../src/app/components/ui/select';

export function StudioCompletionDateRow({rowClass,labelClass,cellClass,inputClass}: {
 rowClass:string; labelClass:string; cellClass:string; inputClass:string;
}){
 const id=useId();
 if(!(window as any).__studioCompletionDate)return null;
 return <tr className={rowClass}>
  <td className={labelClass}><label htmlFor={id} style={{font:'inherit'}}>생산완료예정일</label></td>
  <td className={cellClass}><input id={id} name="preview-completion-date" type="date" className={inputClass}/></td>
  <td colSpan={2}/>
 </tr>;
}
export function StudioRemarkInput({studioFile,...props}:any){
 const changes=studioFile===(window as any).__studioPlannedPath?((window as any).__studioChanges||[]):[];
 const change=(op:string)=>changes.find((c:any)=>c.element_id==='production-plan.remark'&&c.operation===op);
 const required=change('required')?.required??props.required;
 if(change('control')?.control==='select'){
  const options=change('options')?.options||[];
  return <Select value={props.value||undefined} onValueChange={value=>props.onChange?.({target:{value}})} required={required}>
   <SelectTrigger className={props.className}><SelectValue placeholder="선택"/></SelectTrigger>
   <SelectContent>{options.map((value:string)=><SelectItem key={value} value={value}>{value}</SelectItem>)}</SelectContent>
  </Select>;
 }
 return <Input {...props} required={required}/>;
}

export function useStudioState<T>(initial:T|(()=>T),file:string,key:string){
 const [value,setValue]=useState(initial);
 const update=useCallback((next:T|((value:T)=>T))=>{
  setValue(next);
  if(typeof next==='string'||typeof next==='boolean')(window as any).__studioNavigateState?.(file,key,next);
 },[file,key]);
 ((window as any).__studioSetters??={})[file+":"+key]=update;
 return [value,update] as const;
}
