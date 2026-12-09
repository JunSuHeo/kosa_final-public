"""Repository-neutral native UI onboarding; immutable model/build/review checkpoints."""
import hashlib
import hmac
import json
from pathlib import Path
import time
from typing import Annotated
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from psycopg.types.json import Jsonb
from .auth import current_user
from .accounts import audit, is_administrator
from .config import settings
from .db import connect
from .schema import StrictModel

router=APIRouter()
User=Annotated[str,Depends(current_user)]
ACTIVE=('queued','resolving','analyzing','drafting','building','validating')
PROMPT='ui.adapter.v2'
PROTOCOL='native.source.v1'


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def work_root():
    return Path(settings().ui_adapter_work_dir)


def latest(c,source_id):
    return c.execute('SELECT * FROM studio_ui_setups WHERE source_id=%s ORDER BY created_at DESC,id DESC LIMIT 1',(source_id,)).fetchone()


def enqueue(c,source,*,retry=False,resolve_new=False,feedback=''):
    old=latest(c,source['id'])
    if old and (old['status'] in ACTIVE or (not retry and not resolve_new and old['snapshot_id']==source.get('current_snapshot_id'))):return old
    s=settings()
    return c.execute("INSERT INTO studio_ui_setups(id,source_id,owner_id,snapshot_id,status,provider,model,ai_mode,feedback,prompt_version) VALUES(%s,%s,%s,%s,'queued',%s,%s,%s,%s,%s) RETURNING *",
                     (uuid4(),source['id'],source['owner_id'],None if resolve_new else source.get('current_snapshot_id'),s.llm_provider,s.model,s.ai_mode,feedback,PROMPT)).fetchone()


def summary(c,source,snapshot_id=None):
    row=latest(c,source['id'])
    status=row['status'] if row else 'queued'
    if row and status in ('ready','review','app_selection') and row['snapshot_id']!=source.get('current_snapshot_id'):status='queued'
    report=(row or {}).get('validation') or {}
    error=(row or {}).get('error')
    if row and status in ('building','validating'):
        progress=work_root()/str(row['id'])/'reports/progress.json'
        if progress.is_file():
            try:report=json.loads(progress.read_text())
            except json.JSONDecodeError:pass
        elif row.get('adapter'):report={'total':len(row['adapter']['screens']),'verified':0}
    if row and status=='ready':
        p=c.execute('SELECT id FROM studio_ui_preparations WHERE id=%s',(row['preparation_id'],)).fetchone()
        from .native_ui import artifact_exists
        if not p or not artifact_exists(p):
            status='failed';error='고정된 원본 UI 번들이 없습니다. 볼륨을 복원하거나 준비를 다시 시도해 주세요.'
    return {'id':row['preparation_id'] if row and status=='ready' else row['id'] if row else None,
            'workflow_id':row['id'] if row else None,'status':status,'stage':status,
            'error':error,'retryable':status in ('failed','unsupported','rejected'),
            'total_screens':report.get('total',0),'verified_screens':report.get('verified',0),
            'app_path':row['app_path'] if row else None,'apps':(row or {}).get('apps') or [],
            'requires_review':status=='review','adapter_hash':(row or {}).get('adapter_hash'),
            'validation_hash':(row or {}).get('validation_hash')}


def require_ready(c,source,snapshot_id,publication=None):
    row=latest(c,source['id'])
    if not row or row['status']!='ready' or row['snapshot_id']!=source.get('current_snapshot_id'):
        raise HTTPException(409,'원본 UI 준비와 admin(IT) 검토·승인을 완료한 뒤 업무를 게시해 주세요.')
    if str(row['snapshot_id'])!=str(snapshot_id):raise HTTPException(409,'코드 기준이 변경됐습니다. 업무 연결 설정을 새로고침해 주세요.')
    from .native_ui import artifact_exists
    p=c.execute('SELECT * FROM studio_ui_preparations WHERE id=%s AND source_id=%s AND snapshot_id=%s',
                (row['preparation_id'],source['id'],snapshot_id)).fetchone()
    if not p or not artifact_exists(p):raise HTTPException(409,'고정된 원본 UI 번들이 없습니다. 볼륨 복원 또는 준비 재시도가 필요합니다.')
    if publication and (publication.get('ui_preparation_id')!=p['id'] or publication.get('consent_scope')!='plan+stage_packs+native_ui.v1'):
        raise HTTPException(409,'원본 UI 검토 결과와 추가 UI 전송 범위를 확인하고 업무를 다시 게시해 주세요.')
    return p


def admin_source(c,source_id,owner,lock=False):
    from .source_api import owned_source
    source=owned_source(c,source_id,owner,lock=lock)
    if settings().auth_mode=='supabase' and not is_administrator(c,owner):raise HTTPException(403,'원본 UI 준비·승인은 admin(IT)만 수행할 수 있습니다.')
    return source


def fixed(c,source,setup_id,*,lock=False):
    row=c.execute('SELECT * FROM studio_ui_setups WHERE id=%s AND source_id=%s'+(' FOR UPDATE' if lock else ''),(setup_id,source['id'])).fetchone()
    if not row:raise HTTPException(404,'원본 UI 준비를 찾을 수 없습니다.')
    if row['id']!=latest(c,source['id'])['id'] or row['snapshot_id']!=source.get('current_snapshot_id'):raise HTTPException(409,'코드 또는 준비 기준이 변경됐습니다. 설정을 새로고침해 주세요.')
    return row


class Selection(StrictModel):
    setup_id: UUID
    app_path: str
    provider: str
    model: str
    consent: bool


class Decision(StrictModel):
    setup_id: UUID
    adapter_hash: str
    validation_hash: str
    confirmed_original: bool


class Retry(StrictModel):
    feedback: str = ''


@router.post('/api/sources/{source_id}/ui-activation')
def enroll(source_id:UUID,owner:User):
    with connect() as c:
        source=admin_source(c,source_id,owner,True)
        c.execute('UPDATE studio_sources SET prepare_ui=true WHERE id=%s',(source_id,));source['prepare_ui']=True
        enqueue(c,source)
        return summary(c,source)


@router.get('/api/sources/{source_id}/ui-activation')
def read_activation(source_id:UUID,owner:User):
    with connect() as c:
        source=admin_source(c,source_id,owner)
        row=latest(c,source_id)
        result=summary(c,source)
        if row:
            result.update(adapter=row['adapter'],validation=row['validation'],feedback=row['feedback'],
                          model={'provider':settings().llm_provider,'model':settings().model,'ai_mode':settings().ai_mode},
                          prompt_version=row['prompt_version'],snapshot_id=row['snapshot_id'],
                          files=[item['path'] for item in row['inventory'] or []],reviewed_by=row['reviewed_by'],reviewed_at=row['reviewed_at'])
        return result


@router.post('/api/sources/{source_id}/ui-activation/select-app')
def select_app(source_id:UUID,inp:Selection,owner:User):
    with connect() as c:
        source=admin_source(c,source_id,owner,True);row=fixed(c,source,inp.setup_id,lock=True)
        if row['status']!='app_selection':raise HTTPException(409,'앱 선택 단계가 아닙니다.')
        if not inp.consent or (inp.provider,inp.model)!=(settings().llm_provider,settings().model):raise HTTPException(409,'현재 모델과 원본 코드 전송 범위를 확인해 주세요.')
        if inp.app_path not in {app['path'] for app in row['apps'] or []}:raise HTTPException(422,'발견된 웹 앱을 선택해 주세요.')
        c.execute("UPDATE studio_ui_setups SET app_path=%s,status='drafting',updated_at=now() WHERE id=%s",(inp.app_path,row['id']))
        if settings().auth_mode=='supabase':audit(c,owner,'UI 앱·코드 전송 확인',str(source_id),inp.app_path)
        return summary(c,source)


@router.post('/api/sources/{source_id}/ui-activation/retry')
def retry(source_id:UUID,inp:Retry,owner:User):
    if len(inp.feedback)>3000:raise HTTPException(422,'수정 요청은 3,000자 이내로 입력해 주세요.')
    with connect() as c:
        source=admin_source(c,source_id,owner,True);old=latest(c,source_id)
        if old and old['status'] in ACTIVE:raise HTTPException(409,'원본 UI 준비가 진행 중입니다.')
        if old and old['status']=='ready':
            from .native_ui import artifact_exists
            prep=c.execute('SELECT * FROM studio_ui_preparations WHERE id=%s',(old['preparation_id'],)).fetchone()
            if prep and artifact_exists(prep):raise HTTPException(409,'완료된 원본은 보존합니다. 다른 앱이나 새 코드는 다시 분석해 주세요.')
        if old and old['status']=='review':c.execute("UPDATE studio_ui_setups SET status='rejected',reviewed_by=%s,reviewed_at=now() WHERE id=%s",(owner,old['id']))
        enqueue(c,source,retry=True,feedback=inp.feedback)
        return summary(c,source)


@router.post('/api/sources/{source_id}/ui-activation/approve')
def approve(source_id:UUID,inp:Decision,owner:User):
    with connect() as c:
        source=admin_source(c,source_id,owner,True);row=fixed(c,source,inp.setup_id,lock=True)
        if row['status']=='ready' and row['adapter_hash']==inp.adapter_hash and row['validation_hash']==inp.validation_hash:return summary(c,source)
        if row['status']!='review' or not inp.confirmed_original or (row['adapter_hash'],row['validation_hash'])!=(inp.adapter_hash,inp.validation_hash):raise HTTPException(409,'현재 어댑터 코드와 원본 비교·검증 결과를 확인해 주세요.')
        report=row['validation']
        if not report.get('passed') or not report.get('total') or report['total']!=report['verified']:raise HTTPException(409,'전체 화면 검증을 통과하지 못해 활성화할 수 없습니다.')
        work=work_root()/str(row['id']);completed=json.loads((work/'complete.json').read_text())
        if completed.get('adapter_hash')!=row['adapter_hash'] or completed.get('validation_hash')!=row['validation_hash']:raise HTTPException(409,'고정된 실행 결과가 일치하지 않습니다. 재검증해 주세요.')
        # The coordinator pre-copies a complete immutable candidate bundle before review.
        candidate=Path(settings().native_ui_dir)/str(row['id'])
        if not (candidate/'index.html').is_file():raise HTTPException(409,'검증한 번들을 찾을 수 없습니다.')
        catalog=json.loads((candidate/'catalog.json').read_text())
        prep=c.execute('SELECT * FROM studio_ui_preparations WHERE id=%s',(row['id'],)).fetchone() if row['adapter'].get('kind')=='builtin_mes' else None
        if prep and (prep['status']!='ready' or prep['bundle_hash']!=completed['bundle_hash']):raise HTTPException(409,'내장 어댑터의 고정 결과가 다릅니다.')
        if prep is None:
            prep=c.execute("INSERT INTO studio_ui_preparations(id,source_id,owner_id,snapshot_id,app,adapter_version,validation_version,status,catalog,bundle_hash,total_screens,verified_screens) VALUES(%s,%s,%s,%s,%s,%s,%s,'ready',%s,%s,%s,%s) RETURNING *",
                           (row['id'],source_id,owner,row['snapshot_id'],row['app_path'],'source.adapter.v1+'+row['adapter_hash'],report['validator_version'],Jsonb(catalog),completed['bundle_hash'],report['total'],report['verified'])).fetchone()
        c.execute("UPDATE studio_ui_setups SET status='ready',preparation_id=%s,reviewed_by=%s,reviewed_at=now(),updated_at=now() WHERE id=%s",(prep['id'],owner,row['id']))
        if settings().auth_mode=='supabase':audit(c,owner,'원본 UI 검토 승인',str(source_id),row['adapter_hash'])
        return summary(c,source)


@router.get('/api/sources/{source_id}/ui-activation/{setup_id}/reports/{name}')
def report_image(source_id:UUID,setup_id:UUID,name:str,owner:User):
    with connect() as c:
        source=admin_source(c,source_id,owner)
        row=c.execute('SELECT * FROM studio_ui_setups WHERE id=%s AND source_id=%s',(setup_id,source_id)).fetchone()
        if not row or row['status'] not in ('review','ready','failed'):raise HTTPException(404,'검증 이미지를 찾을 수 없습니다.')
    import re
    if not re.fullmatch(r'(?:original|native)-[0-9]{1,3}\.png',name):raise HTTPException(404,'검증 이미지를 찾을 수 없습니다.')
    path=work_root()/str(setup_id)/'reports'/name
    if not path.is_file() or path.is_symlink():raise HTTPException(404,'검증 이미지를 찾을 수 없습니다.')
    return FileResponse(path,media_type='image/png',headers={'Cache-Control':'private, no-store'})


def runtime_cap(c,preparation_id):
    secret=c.execute('SELECT secret FROM studio_ui_runtime_key WHERE id=true').fetchone()['secret']
    expires=(int(time.time())//3600+2)*3600
    signature=hmac.new(secret.encode(),f'{preparation_id}:{expires}'.encode(),'sha256').hexdigest()
    return f'{expires}.{signature}'


@router.get('/api/ui-runtime/authorize')
def authorize_runtime(preparation_id:UUID,cap:str=''):
    with connect() as c:
        row=c.execute('SELECT p.*,s.prepare_ui FROM studio_ui_preparations p JOIN studio_sources s ON s.id=p.source_id WHERE p.id=%s AND p.status=\'ready\'',(preparation_id,)).fetchone()
        if not row:raise HTTPException(403,'UI access denied')
        if row['adapter_version'].startswith('mes.admin.v1+'):return Response(status_code=204)
        try:
            expires,signature=cap.split('.');expires=int(expires)
            if not (time.time()<expires<=time.time()+7200):raise ValueError()
            secret=c.execute('SELECT secret FROM studio_ui_runtime_key WHERE id=true').fetchone()['secret']
            expected=hmac.new(secret.encode(),f'{preparation_id}:{expires}'.encode(),'sha256').hexdigest()
            if not hmac.compare_digest(signature,expected):raise ValueError()
        except (ValueError,TypeError):raise HTTPException(403,'UI access denied') from None
        if settings().auth_mode=='supabase' and not c.execute("SELECT 1 FROM studio_accounts WHERE id=%s AND active AND provisioning_status='ready'",(row['owner_id'],)).fetchone():raise HTTPException(403,'UI access denied')
        return Response(status_code=204)
