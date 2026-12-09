import copy
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb

from app import native_ui, ui_build_worker
from app.config import settings
from app.db import connect
from test_business_planning import publish
from test_source_planning import source_body
from app.schema import empty_snapshot


@pytest.fixture
def mes(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), 'native_ui_dir', str(tmp_path))
    monkeypatch.setattr(settings(), 'native_ui_url', 'http://localhost:5191')
    response = client.post('/api/sources', json={'name':'MES', 'kind':'github', 'repository':native_ui.MES_REPOSITORY, 'ref':'main'})
    assert response.status_code == 201, response.text
    source = response.json()
    snapshot = uuid4()
    with connect() as c:
        c.execute("INSERT INTO studio_code_snapshots(id,source_id,commit_sha,analysis_version,status,analysis) VALUES (%s,%s,%s,'fixture','ready',%s)",
                  (snapshot, source['id'], 'a'*40, Jsonb({'manifest':[], 'files':{}, 'excluded':{}, 'bytes_read':0})))
        c.execute('UPDATE studio_sources SET current_snapshot_id=%s WHERE id=%s', (snapshot,source['id']))
        c.execute('UPDATE studio_ui_preparations SET snapshot_id=%s WHERE source_id=%s', (snapshot, source['id']))
    return source['id'], str(snapshot), tmp_path


def ready(mes, *, catalog=None, bundle_hash=None):
    source, snapshot, root = mes
    catalog=catalog or {'version':'catalog-test','app':'mes_fe','screens':[{'id':'mes-plan','path':'mes_fe/src/app/pages/production/plan/ProductionPlanEntryPage.tsx','title':'생산계획 등록','kind':'page',
        'elements':[{'id':'remark-label','label':'비고','operations':['label']},{'id':'production-plan.remark','label':'비고','operations':['control','options','required']}]}]}
    with connect() as c:
        row=native_ui.latest(c,source)
        c.execute("UPDATE studio_ui_preparations SET status='ready',catalog=%s,bundle_hash=%s,total_screens=%s,verified_screens=%s WHERE id=%s",(Jsonb(catalog),bundle_hash or 'b'*64,len(catalog['screens']),len(catalog['screens']),row['id']))
        row=native_ui.latest(c,source)
    path=root/str(row['id']);path.mkdir();(path/'index.html').write_text('<!doctype html>')
    return row


def test_connect_queue_gate_retry_ownership(client,mes):
    source,snapshot,_=mes
    assert client.get('/api/sources').json()[0]['ui_preparation']['status']=='queued'
    assert client.post(f'/api/sources/{source}/snapshots/{snapshot}/publication-preview',json={}).status_code==409
    assert client.post('/api/projects',json=source_body(source,{'id':snapshot})).status_code==409
    assert client.post(f'/api/sources/{source}/ui-preparation/retry',json={}).status_code==409
    assert client.post(f'/api/sources/{source}/ui-preparation/retry',json={},headers={'Authorization':'Bearer local:bob'}).status_code==404
    with connect() as c:
        src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source,)).fetchone()
        first=native_ui.latest(c,source)
        assert native_ui.enqueue(c,src)['id']==first['id']
        c.execute("UPDATE studio_ui_preparations SET status='failed',error='fixture failure' WHERE id=%s",(first['id'],))
    result=client.post(f'/api/sources/{source}/ui-preparation/retry',json={})
    assert result.status_code==200
    assert result.json()['id']!=str(first['id'])


def test_publication_fixes_bundle_and_old_publication_needs_republish(client,mes,monkeypatch):
    source,snapshot,root=mes
    row=ready(mes)
    monkeypatch.setattr('app.source_api.planning_context',lambda *a,**kw: {'snapshot_id':snapshot})
    publication,body=publish(client,source,snapshot)
    assert body['consent_scope']==native_ui.CONSENT_SCOPE
    with connect() as c:
        pub=c.execute('SELECT * FROM studio_source_publications WHERE id=%s',(publication['id'],)).fetchone()
        assert pub['ui_preparation_id']==row['id']
        src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source,)).fetchone()
        assert native_ui.require_ready(c,src,snapshot,pub)['id']==row['id']
        with pytest.raises(Exception) as error:
            native_ui.require_ready(c,src,snapshot,{**pub,'ui_preparation_id':None})
        assert error.value.status_code==409
    (root/str(row['id'])/'index.html').unlink()
    assert client.post(f'/api/sources/{source}/snapshots/{snapshot}/publication-preview',json={}).status_code==409


def test_ready_immutable_and_rls(client,mes):
    row=ready(mes)
    with pytest.raises(psycopg.Error),connect() as c:
        c.execute("UPDATE studio_ui_preparations SET catalog='{}' WHERE id=%s",(row['id'],))
    with pytest.raises(psycopg.Error),connect() as c:
        c.execute('DELETE FROM studio_ui_preparations WHERE id=%s',(row['id'],))
    with connect() as c:
        assert c.execute("SELECT relrowsecurity FROM pg_class WHERE relname='studio_ui_preparations'").fetchone()['relrowsecurity']


def test_new_analysis_does_not_report_old_ui_as_active(client,mes,monkeypatch):
    source,_,_=mes
    fixed=ready(mes)
    snapshot=uuid4()
    with connect() as c:
        c.execute("INSERT INTO studio_code_snapshots(id,source_id,commit_sha,analysis_version,status,analysis) VALUES (%s,%s,%s,'new-fixture','ready',%s)",
                  (snapshot,source,'a'*40,Jsonb({'manifest':[], 'files':{}, 'excluded':{}, 'bytes_read':0})))
        c.execute('UPDATE studio_sources SET current_snapshot_id=%s WHERE id=%s',(snapshot,source))
    listed=client.get('/api/sources').json()[0]
    assert listed['current_snapshot_id']==str(snapshot)
    assert listed['ui_preparation']['status']=='queued'
    assert listed['ui_preparation']['verified_screens']==0
    assert client.post(f'/api/sources/{source}/snapshots/{snapshot}/publication-preview',json={}).status_code==409
    with connect() as c:
        current=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source,)).fetchone()
        queued=native_ui.enqueue(c,current)
    monkeypatch.setattr(ui_build_worker,'build',lambda *a:pytest.fail('same commit must reuse verified bundle'))
    ui_build_worker.process(queued)
    assert client.get('/api/sources').json()[0]['ui_preparation']['status']=='ready'
    monkeypatch.setattr('app.source_api.planning_context',lambda *a,**kw:{'snapshot_id':str(snapshot)})
    preview=client.post(f'/api/sources/{source}/snapshots/{snapshot}/publication-preview',json={})
    assert preview.status_code==200,preview.text
    assert preview.json()['ui_basis']['snapshot_id']==str(snapshot)
    assert preview.json()['ui_basis']['bundle_hash']==fixed['bundle_hash']


def test_validate_declared_changes_and_preserve_basis(client,mes):
    row=ready(mes)
    before=empty_snapshot('MES');before['native_ui']=native_ui.basis(row)
    candidate=copy.deepcopy(before)
    candidate['screens']=[{'id':'screen','node_id':'node','title':'생산계획 등록','device':'desktop','blocks':[],
       'source_screen_id':'mes-plan','native_changes':[{'element_id':'remark-label','operation':'label','label':'특이사항'}]}]
    assert native_ui.issues(before,candidate)==[]
    damaged=copy.deepcopy(candidate);damaged['native_ui']=None
    assert native_ui.issues(before,damaged)
    damaged=copy.deepcopy(candidate);damaged['screens'][0]['native_changes'][0]['element_id']='invented'
    assert native_ui.issues(before,damaged)
    damaged=copy.deepcopy(candidate);damaged['screens'][0]['native_changes'][0]['operation']='remove'
    assert native_ui.issues(before,damaged)
    damaged=copy.deepcopy(candidate);damaged['screens'][0]['source_screen_id']='invented'
    assert native_ui.issues(before,damaged)


def test_reuses_success_without_build(client,mes,monkeypatch):
    row=ready(mes)
    with connect() as c:
        src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(mes[0],)).fetchone()
        queued=native_ui.enqueue(c,src,retry=True)
    monkeypatch.setattr(ui_build_worker,'build',lambda *a: pytest.fail('must reuse successful bundle'))
    ui_build_worker.process(queued)
    with connect() as c:
        cached=native_ui.latest(c,mes[0])
        assert cached['status']=='ready' and cached['bundle_hash']==row['bundle_hash']
    assert (mes[2]/str(cached['id'])/'index.html').is_file()


def test_new_conversation_pins_native_basis_and_uses_single_revision(client,mes,monkeypatch):
    from app import worker
    from test_studio import bundle
    source,snapshot,_=mes
    fixed=ready(mes)
    context={'source_id':source,'snapshot_id':snapshot,'name':'MES','repository':native_ui.MES_REPOSITORY,'ref':'main',
       'commit_sha':'a'*40,'analysis_version':'fixture','analysis_paths':[],'files_analyzed':0,'excluded':{},'evidence':[]}
    monkeypatch.setattr('app.source_api.planning_context',lambda *a,**kw:context)
    monkeypatch.setattr('app.main.planning_vector',lambda *a:None)
    publication,_=publish(client,source,snapshot)
    body=source_body(source,{'id':snapshot},start_mode='conversation',source_publication_id=publication['id'],idea='생산계획 등록의 비고 라벨을 특이사항으로 바꾸고 싶어요.')
    created=client.post('/api/projects',json=body)
    assert created.status_code==201,created.text
    pid=created.json()['id']
    detail=bundle(client,pid)
    assert detail['revision']['snapshot']['native_ui']==native_ui.basis(fixed)
    assert detail['job']['partial']['native_ui_protocol']=='native.source.v2'
    with connect() as c:
        stored = c.execute('SELECT status FROM studio_jobs WHERE id=%s', (detail['job']['id'],)).fetchone()
        assert stored['status'] == 'queued_v3'
        old_worker = c.execute("SELECT id FROM studio_jobs WHERE id=%s AND status IN ('queued','running','queued_v2','running_v2')", (detail['job']['id'],)).fetchone()
        assert old_worker is None
    assert detail['job']['status'] == 'queued'
    calls=[]
    original=worker.generate
    def generate(stage,ctx,job):
        calls.append((stage,ctx.get('native_ui')))
        return original(stage,ctx,job)
    monkeypatch.setattr(worker,'generate',generate)
    worker.process(detail['job']['id'])
    detail=bundle(client,pid)
    assert detail['job']['status']=='completed',detail['job']
    assert [stage for stage,_ in calls]==['discuss']
    assert calls[0][1]['basis']==native_ui.basis(fixed)
    assert detail['ui_runtime']['required'] is True

    calls.clear()
    generated=client.post(f'/api/projects/{pid}/jobs',json={'id':str(uuid4()),'base_version':0,'kind':'generate','request':'상세 기획을 작성해 주세요.'})
    assert generated.status_code==201,generated.text
    worker.process(generated.json()['id'])
    detail=bundle(client,pid)
    assert detail['proposal'],detail['job']
    assert detail['proposal']['candidate']['native_ui']==native_ui.basis(fixed)
    original_changes = [copy.deepcopy(screen['native_changes']) for screen in detail['proposal']['candidate']['screens']]
    calls.clear()
    revised=client.post(f'/api/projects/{pid}/jobs',json={'id':str(uuid4()),'base_version':0,'kind':'revise','request':'기존 화면 변경을 유지하고 본문 설명만 보완해 주세요.', 'base_proposal_id':detail['proposal']['id']})
    assert revised.status_code==201,revised.text
    worker.process(revised.json()['id'])
    detail=bundle(client,pid)
    assert detail['job']['status']=='waiting_review',detail['job']
    assert [screen['native_changes'] for screen in detail['proposal']['candidate']['screens']] == original_changes
    assert [stage for stage,_ in calls]==['revise']
    assert calls[0][1]['basis']==native_ui.basis(fixed)
    assert detail['proposal']['candidate']['native_ui']==native_ui.basis(fixed)
    again=client.post(f'/api/projects/{pid}/jobs',json={'id':str(uuid4()),'base_version':0,'kind':'revise','request':'한 번 더 수정', 'base_proposal_id':detail['proposal']['id']})
    assert again.status_code==409


def test_incomplete_coverage_and_cross_owner_rows_rejected(client,mes):
    with connect() as c:
        row=native_ui.latest(c,mes[0])
    with pytest.raises(psycopg.Error),connect() as c:
        c.execute("UPDATE studio_ui_preparations SET status='ready',catalog=%s,bundle_hash=%s,total_screens=2,verified_screens=1 WHERE id=%s",
                  (Jsonb({'version':'test','screens':[]}), 'b'*64,row['id']))
    with pytest.raises(psycopg.Error),connect() as c:
        c.execute("INSERT INTO studio_ui_preparations(id,source_id,owner_id,adapter_version,validation_version,status) VALUES (%s,%s,'bob','mes.admin.v1','mes.catalog.v1','failed')",(uuid4(),mes[0]))


def test_new_check_keeps_completed_bundle_but_blocks_until_republished(client,mes,monkeypatch):
    source,snapshot,root=mes
    fixed=ready(mes)
    monkeypatch.setattr('app.source_api.planning_context',lambda *a,**kw:{'snapshot_id':snapshot})
    publication,_=publish(client,source,snapshot)
    monkeypatch.setattr('app.source_api.resolve',lambda src:('c'*40,False))
    result=client.post(f'/api/sources/{source}/analyze',json={})
    assert result.status_code==200
    assert result.json()['ui_preparation']['status']=='queued'
    with connect() as c:
        latest=native_ui.latest(c,source)
        assert latest['snapshot_id'] is None
        old=c.execute('SELECT * FROM studio_ui_preparations WHERE id=%s',(fixed['id'],)).fetchone()
        assert old['status']=='ready' and native_ui.artifact_exists(old)
        pub=c.execute('SELECT * FROM studio_source_publications WHERE id=%s',(publication['id'],)).fetchone()
        src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source,)).fetchone()
        with pytest.raises(Exception) as error:native_ui.require_ready(c,src,snapshot,pub)
        assert error.value.status_code==409
    assert (root/str(fixed['id'])/'index.html').is_file()


def test_check_with_unchanged_commit_keeps_published_preparation(client,mes,monkeypatch):
    source,snapshot,_=mes
    fixed=ready(mes)
    monkeypatch.setattr('app.source_api.planning_context',lambda *a,**kw:{'snapshot_id':snapshot})
    publication,_=publish(client,source,snapshot)
    monkeypatch.setattr('app.source_api.resolve',lambda src:('a'*40,False))
    monkeypatch.setattr('app.source_api.analysis_version',lambda src:'fixture')
    with connect() as c:
        c.execute("UPDATE studio_sources SET last_error='저장소에 접근할 수 없습니다.',working_tree_dirty=true WHERE id=%s",(source,))
    assert client.post(f'/api/sources/{source}/check',json={}).json()=={'scheduled':True}
    with connect() as c:
        assert c.execute('SELECT count(*) AS n FROM studio_ui_preparations WHERE source_id=%s',(source,)).fetchone()['n']==1
        src=c.execute('SELECT * FROM studio_sources WHERE id=%s',(source,)).fetchone()
        assert src['last_error'] is None and src['working_tree_dirty'] is False
        pub=c.execute('SELECT * FROM studio_source_publications WHERE id=%s',(publication['id'],)).fetchone()
        assert native_ui.require_ready(c,src,snapshot,pub)['id']==fixed['id']
    assert client.get('/api/sources').json()[0]['ui_preparation']['status']=='ready'


def test_check_with_new_analysis_version_starts_new_preparation(client,mes,monkeypatch):
    source,snapshot,_=mes
    fixed=ready(mes)
    monkeypatch.setattr('app.source_api.resolve',lambda src:('a'*40,False))
    monkeypatch.setattr('app.source_api.analysis_version',lambda src:'fixture-next')
    assert client.post(f'/api/sources/{source}/analyze',json={}).status_code==200
    with connect() as c:
        latest=native_ui.latest(c,source)
    assert latest['id']!=fixed['id'] and latest['snapshot_id'] is None



def test_legacy_nullable_native_fields_do_not_break_single_revision(client):
    from app import worker
    from test_studio import generated,approve,bundle
    pid,detail=generated(client)
    assert approve(client,pid,detail['proposal']).status_code==200
    candidate=copy.deepcopy(detail['proposal']['candidate'])
    candidate['native_ui']=None
    for screen in candidate['screens']:screen['native_changes']=[]
    candidate['prd']['sections'][0]['content']+=' 수동 설명'
    manual=client.post(f'/api/projects/{pid}/proposals',json={'base_version':1,'snapshot':candidate,'summary':'선택적 새 필드를 포함한 기존 기획 편집'})
    assert manual.status_code==201,manual.text
    assert approve(client,pid,manual.json(),1).status_code==200
    revised=client.post(f'/api/projects/{pid}/jobs',json={'id':str(uuid4()),'base_version':2,'kind':'revise','request':'기존 업무 설명을 보완해 주세요.'})
    assert revised.status_code==201,revised.text
    worker.process(revised.json()['id'])
    detail=bundle(client,pid)
    assert detail['job']['status']=='waiting_review',detail['job']



def test_native_export_keeps_fixed_ui_grounds_without_original_files(client,mes):
    row=ready(mes)
    snapshot={'native_ui':native_ui.basis(row),'screens':[{'title':'생산계획 등록','source_screen_id':'mes-plan',
      'native_changes':[{'element_id':'remark-label','operation':'label','label':'특이사항'}]}]}
    (mes[2]/str(row['id'])/'index.html').unlink()
    text='\n'.join(native_ui.export_lines(snapshot))
    assert '비고 → 특이사항' in text
    assert 'ProductionPlanEntryPage.tsx' in text
    assert row['bundle_hash'] in text
    assert '코드 원문 인용과 구분' in text



def test_native_role_review_has_new_prompt_and_fixed_ui_context(client,mes,monkeypatch):
    from app import role_reviews
    row=ready(mes)
    snapshot=empty_snapshot('MES')
    snapshot['native_ui']=native_ui.basis(row)
    snapshot['screens']=[{'id':'screen','node_id':'node','title':'생산계획 등록','device':'desktop','blocks':[],
                         'source_screen_id':'mes-plan','native_changes':[{'element_id':'remark-label','operation':'label','label':'특이사항'}]}]
    assert role_reviews.review_prompt_version(snapshot)=='review.native.v1+roles.v1'
    report={'snapshot':snapshot,'prompt_version':role_reviews.review_prompt_version(snapshot),'provider':settings().llm_provider,
            'model':settings().model,'ai_mode':'live','consent_scope':native_ui.CONSENT_SCOPE}
    monkeypatch.setattr(settings(),'ai_mode','live')
    captured={}
    def completion(stage,ctx,job,system,result_model,version,**kwargs):
        captured.update(ctx=ctx,system=system,version=version)
        return {'summary':'원본 UI 검토','reviewed_checks':['원본','변경','검증'],'findings':[]},{}
    monkeypatch.setattr(role_reviews,'structured_completion',completion)
    role_reviews.run_agent('ux',report)
    assert captured['ctx']['native_ui']['basis']==native_ui.basis(row)
    assert captured['ctx']['native_ui']['screens'][0]['id']=='mes-plan'
    assert 'blocks에 없다는 이유로' in captured['system']
    assert captured['version']=='review.native.v1+roles.v1'


def test_new_screen_cites_catalog_without_replacing_original(mes):
    fixed = native_ui.basis(ready(mes))
    before = {"native_ui": fixed, "screens": []}
    screen = {"id": "dashboard", "title": "신규 대시보드", "blocks": [{"id": "summary"}], "reference_screen_ids": ["mes-plan"]}
    candidate = {**before, "screens": [screen]}
    assert native_ui.issues(before, candidate) == []
    assert any("mes-plan" in line for line in native_ui.export_lines(candidate))
    for invalid in ({"reference_screen_ids": ["unknown"]}, {"source_screen_id": "mes-plan"}, {"blocks": []}):
        assert native_ui.issues(before, {**before, "screens": [{**screen, **invalid}]})
    existing = {**before, "screens": [{"id": "dashboard", "source_screen_id": "mes-plan"}]}
    assert native_ui.issues(existing, candidate)
