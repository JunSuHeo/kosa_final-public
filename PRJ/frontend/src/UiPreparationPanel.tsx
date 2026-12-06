import { useEffect, useState } from "react";
import { api, apiBlob, ApiError } from "./api";
import type { Source, UiActivation } from "./types";

function EvidenceImage({path,alt}:{path:string;alt:string}) {
  const [url,setUrl]=useState("");const [failure,setFailure]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();let local="";
    setUrl("");setFailure(false);
    void apiBlob(path,controller.signal).then(blob=>{if(controller.signal.aborted)return;local=URL.createObjectURL(blob);setUrl(local);}).catch(error=>{if(error.name!=="AbortError")setFailure(true);});
    return ()=>{controller.abort();if(local)URL.revokeObjectURL(local);};
  },[path]);
  return failure?<p role="alert">검증 이미지를 읽지 못했습니다. 준비 기록과 볼륨을 확인해 주세요.</p>:url?<img src={url} alt={alt}/>:<p>검증 이미지 불러오는 중</p>;
}

const steps=["저장소·앱 분석","어댑터 준비","격리 검증","IT 검토·활성화"];
const stageName:Record<string,string>={queued:"준비 예약",resolving:"고정 커밋 확인",analyzing:"코드 분석",app_selection:"웹 앱 선택 필요",drafting:"AI 어댑터 초안 작성",building:"격리 빌드",validating:"전체 화면 검증",review:"admin(IT) 검토 필요",ready:"활성화 완료",failed:"준비 실패",unsupported:"실행 환경·어댑터 보완 필요",rejected:"수정 요청"};
const stageStep=(stage:string)=>["queued","resolving","analyzing","app_selection"].includes(stage)?0:stage==="drafting"?1:["building","validating"].includes(stage)?2:3;

export default function UiPreparationPanel({source,refresh,onError}:{source:Source;refresh:()=>Promise<void>;onError:(e:unknown)=>void}) {
  const [detail,setDetail]=useState<UiActivation|null>(null);
  const [app,setApp]=useState("");const [consent,setConsent]=useState(false);const [checked,setChecked]=useState(false);
  const [feedback,setFeedback]=useState("");const [working,setWorking]=useState(false);const [comparison,setComparison]=useState("");
  const state=source.ui_preparation;
  useEffect(()=>{
    let active=true;setDetail(null);setChecked(false);setConsent(false);
    void api<UiActivation>(`/api/sources/${source.id}/ui-activation`).then(value=>{if(active){setDetail(value);setApp(value.app_path||value.apps?.[0]?.path||"");setComparison(value.validation?.comparisons?.[0]?.id||"");}}).catch(onError);
    return ()=>{active=false;};
  },[source.id,state?.workflow_id,state?.status,state?.adapter_hash,state?.validation_hash,onError]);
  async function run(action:()=>Promise<unknown>) {setWorking(true);try{await action();await refresh();}catch(error){onError(error);if(error instanceof ApiError&&error.status===409)await refresh();}finally{setWorking(false);}}
  const stage=state?.status||"queued";
  const match=detail?.validation?.comparisons?.find(item=>item.id===comparison);
  return <section className="settings-section native-preparation" aria-label="원본 UI 준비">
    <h2>프로젝트 원본 UI 준비</h2>
    <ol className="preparation-steps">{steps.map((text,index)=><li key={text} aria-current={stageStep(stage)===index?"step":undefined}>{index+1}. {text}</li>)}</ol>
    <p role="status">{stageName[stage]||stage} · 화면 검증 {state?.verified_screens||0}/{state?.total_screens||0}</p>
    <p>선택한 앱의 원본 메뉴·헤더·스타일·업무 화면을 사용합니다. 인증과 데이터는 합성 자료이며 저장·삭제는 모의 상태에서만 실행합니다.</p>
    {state?.error&&<p role="alert">{state.error}</p>}
    {stage==="app_selection"&&detail&&<form onSubmit={event=>{event.preventDefault();void run(()=>api(`/api/sources/${source.id}/ui-activation/select-app`,{setup_id:detail.workflow_id,app_path:app,provider:detail.model?.provider,model:detail.model?.model,consent}));}}>
      <label>준비할 웹 앱<select value={app} onChange={event=>{setApp(event.target.value);setConsent(false);}}>{detail.apps?.map(item=><option key={item.path} value={item.path}>{item.name} · {item.path} · {item.framework}</option>)}</select></label>
      <p>{detail.model?.ai_mode==="live"?`${detail.model.provider} / ${detail.model.model}에 선택한 앱의 파일 목록과 관련 원본 코드를 전송해 어댑터 초안을 작성합니다.`:"로컬 AI 모의 어댑터를 사용하며 외부 모델로 원본 코드를 전송하지 않습니다."}</p>
      <details><summary>고정 원본 파일 목록</summary><ul className="scope-files">{detail.files?.filter(path=>app==="."||path.startsWith(app+"/")).map(path=><li key={path}><code>{path}</code></li>)}</ul></details>
      <label className="native-confirm"><input type="checkbox" checked={consent} onChange={event=>setConsent(event.target.checked)}/>선택한 앱과 원본 코드 전송 범위를 확인했습니다.</label>
      <button disabled={working||!consent||!app}>이 앱으로 어댑터 준비</button>
    </form>}
    {detail?.adapter&&<>
      <h3>어댑터 초안</h3><p>{detail.adapter.summary}</p>
      <p>{detail.adapter.fixture_summary}</p>
      <p>선택한 앱: {state?.app_path||"미선택"} · 고정 커밋: <code>{source.commit_sha?.slice(0,12)||"확인 중"}</code></p>
      {detail.adapter.build_commands&&<details><summary>격리 빌드 명령 · 설치 {detail.adapter.install}</summary><pre>{JSON.stringify(detail.adapter.build_commands,null,2)}</pre></details>}
      <details><summary>원본 진입점</summary><ul>{detail.adapter.original_entrypoints.map(path=><li key={path}><code>{path}</code></li>)}</ul></details>
      <details><summary>어댑터 코드 {detail.adapter.files.length}개 파일</summary>{detail.adapter.files.map(file=><details key={file.path}><summary>{file.path}</summary><pre><code>{file.content}</code></pre></details>)}</details>
      {!!detail.adapter.limitations.length&&<ul>{detail.adapter.limitations.map((text,index)=><li key={index}>{text}</li>)}</ul>}
    </>}
    {detail?.validation&&<>
      <h3>고정된 검증 결과</h3><p>{detail.validation.passed?"전체 검증 통과":"검증 실패"} · {detail.validation.verified}/{detail.validation.total}</p>
      {!!detail.validation.failures.length&&<ul>{detail.validation.failures.map((item,index)=><li key={index}>{item.path||item.id}: {item.errors.join(" · ")}</li>)}</ul>}
      {!!detail.validation.comparisons.length&&<>
        <label>비교할 원본 화면<select value={comparison} onChange={event=>setComparison(event.target.value)}>{detail.validation.comparisons.map(item=><option key={item.id} value={item.id}>{item.source_path}</option>)}</select></label>
        {match&&<div className="native-comparison"><figure><figcaption>고정 커밋 원본</figcaption><EvidenceImage path={`/api/sources/${source.id}/ui-activation/${detail.workflow_id}/reports/${match.original_image}`} alt="고정 커밋의 원본 화면"/></figure><figure><figcaption>변경 없는 원본 시안</figcaption><EvidenceImage path={`/api/sources/${source.id}/ui-activation/${detail.workflow_id}/reports/${match.native_image}`} alt="원본과 비교한 시안"/></figure></div>}
      </>}
    </>}
    {stage==="review"&&detail&&<div className="native-review">
      <label className="native-confirm"><input type="checkbox" checked={checked} onChange={event=>setChecked(event.target.checked)}/>원본 화면·어댑터 코드·합성 데이터·전체 검증 결과를 admin(IT)으로 검토했습니다.</label>
      <button disabled={working||!checked||!detail.validation?.passed} onClick={()=>void run(()=>api(`/api/sources/${source.id}/ui-activation/approve`,{setup_id:detail.workflow_id,adapter_hash:detail.adapter_hash,validation_hash:detail.validation_hash,confirmed_original:checked}))}>검토 승인하고 원본 UI 활성화</button>
    </div>}
    {(state?.retryable||stage==="review")&&<form onSubmit={event=>{event.preventDefault();void run(()=>api(`/api/sources/${source.id}/ui-activation/retry`,{feedback}));}}>
      <label>어댑터 수정 요청<textarea maxLength={3000} value={feedback} onChange={event=>setFeedback(event.target.value)}/></label>
      <button className="secondary" disabled={working}>{stage==="review"?"수정 요청하고 다시 준비":"원본 준비 재시도"}</button>
    </form>}
    {stage==="ready"&&<p>원본 UI가 활성화됐습니다. 아래에서 원본 미리보기와 추가 UI 근거 전송 범위를 확인하고 업무를 게시해 주세요.</p>}
    <p>기준은 연결된 고정 커밋입니다. 운영 버전과 다를 수 있으며, 미지원 화면이나 실행 환경은 준비 완료로 처리하지 않습니다.</p>
  </section>;
}
