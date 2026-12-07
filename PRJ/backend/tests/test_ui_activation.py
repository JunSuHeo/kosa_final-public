import hashlib
import io
import json
from pathlib import Path
import tarfile
from uuid import uuid4
import pytest
import psycopg
from psycopg.types.json import Jsonb
from app import ui_activation as flow, ui_setup_worker as worker, native_ui
from app.config import settings
from app.db import connect
from app.ui_sources import validate_adapter, discover, prompt_context
from app.ui_adapter_mock import draft


@pytest.fixture
def setup(client,tmp_path,monkeypatch):
    monkeypatch.setattr(settings(),'ui_adapter_work_dir',str(tmp_path/'work'))
    monkeypatch.setattr(settings(),'native_ui_dir',str(tmp_path/'bundles'))
    monkeypatch.setattr(settings(),'native_ui_url','http://localhost:5191')
    result=client.post('/api/sources',json={'name':'선택한 업무','kind':'github','repository':'https://github.com/fixture/native-app','ref':'main','prepare_ui':True})
    assert result.status_code==201,result.text
    source=result.json();snapshot=uuid4()
    with connect() as c:
        c.execute("INSERT INTO studio_code_snapshots(id,source_id,commit_sha,analysis_version,status,analysis) VALUES(%s,%s,%s,'fixture','ready',%s)",(snapshot,source['id'],'a'*40,Jsonb({'manifest':[],'files':{},'excluded':{},'bytes_read':0})))
        c.execute('UPDATE studio_sources SET current_snapshot_id=%s WHERE id=%s',(snapshot,source['id']))
        row=flow.latest(c,source['id']);c.execute('UPDATE studio_ui_setups SET snapshot_id=%s WHERE id=%s',(snapshot,row['id']))
    work=tmp_path/'work'/str(row['id']);work.mkdir(parents=True)
    html=b'<!doctype html><html><head><style>body{font-family:sans-serif}h1{width:400px}</style></head><body><h1>Original work</h1><label>Remark<input value="demo"></label><button>Save</button></body></html>'
    with tarfile.open(work/'source.tar','w') as tree:
        info=tarfile.TarInfo('index.html');info.size=len(html);tree.addfile(info,io.BytesIO(html))
    inventory=[{'path':'index.html','sha256':hashlib.sha256(html).hexdigest(),'size':len(html)}]
    apps=discover(work/'source.tar',inventory)
    with connect() as c:
        c.execute("UPDATE studio_ui_setups SET status='app_selection',apps=%s,inventory=%s WHERE id=%s",(Jsonb(apps),Jsonb(inventory),row['id']))
    return source,str(snapshot),str(row['id']),work


def choose(client,setup):
    source,snapshot,setup_id,work=setup
    result=client.post(f"/api/sources/{source['id']}/ui-activation/select-app",json={'setup_id':setup_id,'app_path':'.','provider':settings().llm_provider,'model':settings().model,'consent':True})
    assert result.status_code==200,result.text
    with connect() as c:return flow.latest(c,source['id'])


def reviewable(setup):
    source,snapshot,setup_id,work=setup
    with connect() as c:row=flow.latest(c,source['id'])
    adapter=draft(prompt_context(work,{**row,'app_path':'.','commit_sha':'a'*40}),work)
    checksum=flow.digest(adapter)
    catalog={'version':'fixture-catalog','app':'.','screens':adapter['screens']}
    bundle=Path(settings().native_ui_dir)/setup_id;bundle.mkdir(parents=True)
    (bundle/'index.html').write_text('<!doctype html>')
    (bundle/'catalog.json').write_text(json.dumps(catalog))
    report={'passed':True,'total':1,'verified':1,'validator_version':'source.catalog.v1+fixture','comparisons':[],'failures':[]}
    complete={'adapter_hash':checksum,'validation_hash':flow.digest(report),'bundle_hash':'b'*64,'success':True,'validation':report}
    (work/'complete.json').write_text(json.dumps(complete))
    with connect() as c:
        c.execute("UPDATE studio_ui_setups SET app_path='.',adapter=%s,adapter_hash=%s,validation=%s,validation_hash=%s,status='review' WHERE id=%s",(Jsonb(adapter),checksum,Jsonb(report),flow.digest(report),setup_id))
    return {'setup_id':setup_id,'adapter_hash':checksum,'validation_hash':flow.digest(report),'confirmed_original':True}


def test_all_repository_connection_queues_and_requires_selection(client,setup):
    source,snapshot,setup_id,_=setup
    listed=client.get('/api/sources').json()[0]
    assert listed['prepare_ui'] is True
    assert listed['ui_preparation']['status']=='app_selection'
    assert listed['ui_preparation']['apps'][0]['path']=='.'
    assert client.post(f"/api/sources/{source['id']}/snapshots/{snapshot}/publication-preview",json={}).status_code==409
    assert client.get(f"/api/sources/{source['id']}/ui-activation",headers={'Authorization':'Bearer local:bob'}).status_code==404
    with connect() as c:
        src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source['id'],)).fetchone()
        assert str(flow.enqueue(c,src)['id'])==setup_id


def test_live_new_connection_cannot_bypass_preparation_or_admin(client,monkeypatch):
    from app.source_api import register_source, SourceInput
    from fastapi import HTTPException
    monkeypatch.setattr(settings(),'ai_mode','live')
    body={'name':'원본 준비 필수','kind':'github','repository':'https://github.com/fixture/mandatory','ref':'main','prepare_ui':False}
    result=client.post('/api/sources',json=body)
    assert result.status_code==201 and result.json()['prepare_ui'] is True
    assert result.json()['ui_preparation']['status']=='queued'
    monkeypatch.setattr(settings(),'auth_mode','supabase')
    monkeypatch.setattr('app.source_api.is_administrator',lambda *a:False)
    with pytest.raises(HTTPException) as error:
        register_source(SourceInput(**{**body,'repository':'https://github.com/fixture/not-admin'}),'alice')
    assert error.value.status_code==403
    with connect() as c:assert c.execute('SELECT count(*) AS n FROM studio_sources').fetchone()['n']==1


def test_model_consent_app_selection_and_single_draft_checkpoint(client,setup):
    source,_,setup_id,_=setup
    bad={'setup_id':setup_id,'app_path':'../outside','provider':settings().llm_provider,'model':settings().model,'consent':True}
    assert client.post(f"/api/sources/{source['id']}/ui-activation/select-app",json=bad).status_code==422
    bad.update(app_path='.',consent=False)
    assert client.post(f"/api/sources/{source['id']}/ui-activation/select-app",json=bad).status_code==409
    row=choose(client,setup);worker.process(row)
    with connect() as c:fixed=flow.latest(c,source['id'])
    assert fixed['status']=='building' and fixed['adapter_hash']
    assert fixed['prompt_version']=='ui.adapter.v2'
    assert client.post(f"/api/sources/{source['id']}/ui-activation/select-app",json={**bad,'consent':True}).status_code==409


@pytest.mark.parametrize('stage',['drafting','building','validating'])
def test_resume_with_missing_source_archive(client,setup,monkeypatch,stage):
    source,_,_,work=setup
    row=choose(client,setup)
    if stage!='drafting':
        worker.process(row)
        with connect() as c:row=flow.latest(c,source['id'])
        if stage=='validating':worker.update(row,stage)
    (work/'complete.json').write_text(json.dumps({'success':False,'reason':'fixture build result'}))

    archive=work/'source.tar'
    original=archive.read_bytes()
    archive.unlink()
    def recollect(src,snapshot,directory):
        assert str(src['id'])==source['id'] and snapshot['id']==row['snapshot_id']
        (directory/'source.tar').write_bytes(original)
        return row['inventory'],row['apps']
    monkeypatch.setattr(worker,'collect',recollect)
    worker.tick()
    with connect() as c:resumed=flow.latest(c,source['id'])
    assert archive.read_bytes()==original
    assert resumed['status']=='failed' and resumed['error']=='fixture build result'
    assert (work/'generic-request.json').is_file()
    if stage=='drafting':
        assert resumed['adapter_hash']
    else:
        assert resumed['adapter_hash']==row['adapter_hash']


def test_missing_archive_with_different_inventory_fails_before_draft(client,setup,monkeypatch):
    _,_,_,work=setup
    row=choose(client,setup)
    (work/'source.tar').unlink()
    def recollect(src,snapshot,directory):
        (directory/'source.tar').write_bytes(b'changed')
        return [{**row['inventory'][0],'sha256':'0'*64}],row['apps']
    monkeypatch.setattr(worker,'collect',recollect)
    worker.tick()
    with connect() as c:failed=flow.latest(c,row['source_id'])
    assert failed['status']=='failed' and '원본 파일 목록' in failed['error']
    assert not (work/'source.tar').exists() and failed['adapter_hash'] is None


def test_legacy_adapter_prompt_stays_pinned_when_new_setups_use_v2(setup):
    source,_,setup_id,work=setup
    legacy=uuid4()
    with connect() as c:
        row=c.execute("INSERT INTO studio_ui_setups(id,source_id,owner_id,snapshot_id,app_path,status,apps,inventory,provider,model,ai_mode,prompt_version) SELECT %s,source_id,owner_id,snapshot_id,'.','drafting',apps,inventory,provider,model,ai_mode,'ui.adapter.v1' FROM studio_ui_setups WHERE id=%s RETURNING *",(legacy,setup_id)).fetchone()
    legacy_work=work.parent/str(legacy);legacy_work.mkdir()
    (legacy_work/'source.tar').write_bytes((work/'source.tar').read_bytes())
    worker.process(row)
    with connect() as c:
        old=c.execute('SELECT * FROM studio_ui_setups WHERE id=%s',(legacy,)).fetchone()
        new=c.execute('SELECT * FROM studio_ui_setups WHERE id=%s',(setup_id,)).fetchone()
    assert old['status']=='building' and old['prompt_version']=='ui.adapter.v1'
    assert new['prompt_version']=='ui.adapter.v2' and new['status']=='app_selection'


def test_review_requires_exact_basis_and_activation_is_immutable(client,setup,monkeypatch):
    source,snapshot,setup_id,_=setup
    decision=reviewable(setup)
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json={**decision,'confirmed_original':False}).status_code==409
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json={**decision,'adapter_hash':'c'*64}).status_code==409
    result=client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision)
    assert result.status_code==200,result.text
    assert result.json()['status']=='ready'
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision).status_code==200
    with connect() as c:
        row=flow.latest(c,source['id']);src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source['id'],)).fetchone()
        p=native_ui.require_ready(c,src,snapshot)
        assert str(p['id'])==setup_id
        assert p['app']=='.'
    with pytest.raises(psycopg.Error),connect() as c:c.execute("UPDATE studio_ui_setups SET adapter_hash=%s WHERE id=%s",('d'*64,setup_id))
    assert client.post(f"/api/sources/{source['id']}/ui-activation/retry",json={}).status_code==409


def test_incomplete_failed_old_snapshot_never_activate(client,setup):
    source,snapshot,setup_id,_=setup;decision=reviewable(setup)
    with connect() as c:c.execute("UPDATE studio_ui_setups SET status='failed' WHERE id=%s",(setup_id,))
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision).status_code==409
    retried=client.post(f"/api/sources/{source['id']}/ui-activation/retry",json={'feedback':'원본 화면을 다시 연결'})
    assert retried.status_code==200 and retried.json()['workflow_id']!=setup_id
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision).status_code==409


def test_missing_ready_bundle_can_retry_without_changing_approval(client,setup):
    source,_,setup_id,_=setup;decision=reviewable(setup)
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision).status_code==200
    (Path(settings().native_ui_dir)/setup_id/'index.html').unlink()
    state=client.get(f"/api/sources/{source['id']}/ui-activation").json()
    assert state['status']=='failed' and state['retryable'] and '번들' in state['error']
    result=client.post(f"/api/sources/{source['id']}/ui-activation/retry",json={})
    assert result.status_code==200 and result.json()['workflow_id']!=setup_id
    with connect() as c:
        assert c.execute('SELECT status FROM studio_ui_setups WHERE id=%s',(setup_id,)).fetchone()['status']=='ready'


def test_admin_owner_only_and_rls(client,setup,monkeypatch):
    source,_,setup_id,_=setup
    monkeypatch.setattr(settings(),'auth_mode','supabase')
    monkeypatch.setattr(flow,'is_administrator',lambda *a:False)
    with connect() as c:
        with pytest.raises(Exception) as error:flow.admin_source(c,source['id'],'alice')
        assert error.value.status_code==403
        with pytest.raises(Exception) as error:flow.admin_source(c,source['id'],'bob')
        assert error.value.status_code==404
        assert c.execute("SELECT relrowsecurity FROM pg_class WHERE relname='studio_ui_setups'").fetchone()['relrowsecurity']
    monkeypatch.setattr(settings(),'auth_mode','mock')
    with pytest.raises(psycopg.Error),connect() as c:c.execute('UPDATE studio_ui_setups SET owner_id=%s WHERE id=%s',('bob',setup_id))


def test_missing_screen_and_escaping_files_are_rejected(setup):
    source,_,_,work=setup
    with connect() as c:row=flow.latest(c,source['id'])
    adapter=draft(prompt_context(work,{**row,'app_path':'.','commit_sha':'a'*40}),work)
    row['app_path']='.';row['inventory']+=[{'path':'src/NewPage.tsx','sha256':'c'*64,'size':10}]
    with pytest.raises(ValueError,match='누락'):validate_adapter(adapter,row)
    row['inventory']=row['inventory'][:1]
    adapter['files'][0]['path']='../escape.mjs'
    with pytest.raises(ValueError,match='경로'):validate_adapter(adapter,row)


def test_control_binding_requires_selection_options(setup):
    source,_,_,work=setup
    with connect() as c:row=flow.latest(c,source['id'])
    row['app_path']='.'
    adapter=draft(prompt_context(work,{**row,'commit_sha':'a'*40}),work)
    adapter['screens'][0]['elements'].append({'id':'remark','label':'Remark','selector':'input','operations':['control']})
    with pytest.raises(ValueError,match='options'):validate_adapter(adapter,row)


def test_build_command_cannot_reference_missing_adapter_file(setup):
    source,_,_,work=setup
    with connect() as c:row=flow.latest(c,source['id'])
    row['app_path']='.'
    adapter=draft(prompt_context(work,{**row,'commit_sha':'a'*40}),work)
    adapter['build_commands']=[['node','{adapter}/missing.mjs']]
    with pytest.raises(ValueError,match='파일 누락'):validate_adapter(adapter,row)


def test_runtime_capability_is_scoped_and_no_user_jwt(client,setup):
    source,_,setup_id,_=setup;decision=reviewable(setup)
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision).status_code==200
    with connect() as c:cap=flow.runtime_cap(c,setup_id)
    assert client.get('/api/ui-runtime/authorize',params={'preparation_id':setup_id}).status_code==403
    assert client.get('/api/ui-runtime/authorize',params={'preparation_id':setup_id,'cap':cap}).status_code==204
    assert client.get('/api/ui-runtime/authorize',params={'preparation_id':str(uuid4()),'cap':cap}).status_code==403
    assert client.get('/api/ui-runtime/authorize',params={'preparation_id':setup_id,'cap':'0.'+'a'*64}).status_code==403


def test_historic_non_mes_revision_keeps_its_original_renderer(setup,monkeypatch):
    from app.ui_runtime import project_runtime
    source,snapshot,_,_=setup
    monkeypatch.setattr(settings(),'ui_runtime_url','')
    monkeypatch.setattr(settings(),'ui_runtime_dir','')
    with connect() as c:
        assert project_runtime(c,{'source_id':source['id'],'code_snapshot_id':snapshot},{}) is None


@pytest.mark.parametrize('approved',[True,False])
def test_same_commit_reanalysis_reuses_adapter_without_model(client,setup,monkeypatch,approved):
    source,_,setup_id,work=setup;decision=reviewable(setup)
    if approved:
        assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision).status_code==200
    new_snapshot=uuid4()
    with connect() as c:
        c.execute("INSERT INTO studio_code_snapshots(id,source_id,commit_sha,analysis_version,status,analysis) VALUES(%s,%s,%s,'fixture-reanalysis','ready',%s)",(new_snapshot,source['id'],'a'*40,Jsonb({'manifest':[],'files':{},'excluded':{},'bytes_read':0})))
        c.execute('UPDATE studio_sources SET current_snapshot_id=%s WHERE id=%s',(new_snapshot,source['id']))
        src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source['id'],)).fetchone()
        queued=flow.enqueue(c,src)
    worker.process(queued)
    with connect() as c:row=flow.latest(c,source['id'])
    current=(source,str(new_snapshot),str(row['id']),flow.work_root()/str(row['id']))
    row=choose(client,current)
    monkeypatch.setattr(worker,'validator_version',lambda:'source.catalog.v1+fixture')
    monkeypatch.setattr('app.ui_adapter_mock.draft',lambda *a:pytest.fail('verified same-code adapter must be reused'))
    if not approved:
        for changes in ({'feedback':'새 초안'}, {'inventory':[]}, {'apps':[]}, {'model':'different-model'}):
            assert not worker.reuse_adapter({**row,**changes},{'commit_sha':'a'*40},current[3])
    worker.process(row)
    with connect() as c:cached=flow.latest(c,source['id'])
    assert cached['adapter_hash']==decision['adapter_hash']
    assert cached['usage']['source_setup_id']==setup_id
    if approved:
        assert cached['status']=='review' and cached['usage']['mode']=='cache'
        assert client.get('/api/sources').json()[0]['ui_preparation']['status']=='review'
    else:
        assert cached['status']=='building' and cached['usage']['mode']=='revalidate'
        assert cached['validation'] is None and cached['preparation_id'] is None
        assert not (current[3]/'complete.json').exists()
        assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json={**decision,'setup_id':str(row['id'])}).status_code==409


@pytest.mark.parametrize('sha,new_setup',[('a'*40,False),('c'*40,True)])
def test_refresh_restarts_setup_only_for_changed_commit(client,setup,monkeypatch,sha,new_setup):
    source,_,setup_id,_=setup
    monkeypatch.setattr('app.source_api.resolve',lambda src:(sha,False))
    monkeypatch.setattr('app.source_api.analysis_version',lambda src:'fixture')
    assert client.post(f"/api/sources/{source['id']}/analyze",json={}).status_code==200
    with connect() as c:
        rows=c.execute('SELECT * FROM studio_ui_setups WHERE source_id=%s',(source['id'],)).fetchall()
        latest=flow.latest(c,source['id'])
    assert len(rows)==(2 if new_setup else 1)
    assert (str(latest['id'])!=setup_id)==new_setup
    assert client.get('/api/sources').json()[0]['ui_preparation']['status']==('queued' if new_setup else 'app_selection')


def test_generic_source_conversation_pins_generic_prompt_and_native_basis(client,setup,monkeypatch):
    from test_business_planning import publish
    from test_source_planning import source_body
    from test_studio import bundle
    from app import worker as planning_worker
    source,snapshot,setup_id,_=setup;decision=reviewable(setup)
    assert client.post(f"/api/sources/{source['id']}/ui-activation/approve",json=decision).status_code==200
    context={'source_id':source['id'],'snapshot_id':snapshot,'name':'선택한 업무','repository':source['repository'],'ref':'main','commit_sha':'a'*40,'analysis_version':'fixture','analysis_paths':[],'files_analyzed':0,'excluded':{},'evidence':[]}
    monkeypatch.setattr('app.source_api.planning_context',lambda *a,**k:context)
    monkeypatch.setattr('app.main.planning_vector',lambda *a:None)
    publication,_=publish(client,source['id'],snapshot)
    created=client.post('/api/projects',json=source_body(source['id'],{'id':snapshot},start_mode='conversation',source_publication_id=publication['id'],idea='원본 화면의 제목을 바꾸고 싶습니다.'))
    assert created.status_code==201,created.text
    detail=bundle(client,created.json()['id'])
    assert detail['job']['partial']['native_ui_protocol']=='native.source.v1'
    assert detail['revision']['snapshot']['native_ui']['app']=='.'
    planning_worker.process(detail['job']['id'])
    detail=bundle(client,created.json()['id'])
    assert detail['job']['status']=='completed'
    assert detail['ui_runtime']['required'] and detail['ui_runtime']['protocol']==2
    assert setup_id in detail['ui_runtime']['url']
