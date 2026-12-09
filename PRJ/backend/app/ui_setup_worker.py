"""Trusted source/model coordinator; repository/adapter code only runs in an offline executor."""
import json
import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from psycopg.types.json import Jsonb
from .config import settings
from .db import connect
from . import ui_activation as flow
from .generation import structured_completion, ModelError, use_current_model
from .repositories import resolve, schedule, RepositoryError
from .ui_adapter_schema import UiAdapter
from .ui_sources import collect, prompt_context, validate_adapter


def update(row,status,**values):
    assignments=['status=%s','updated_at=now()'];args=[status]
    for key,value in values.items():
        if key not in {'error','apps','inventory','adapter','adapter_hash','validation','validation_hash','usage','snapshot_id'}:raise ValueError('Unknown UI checkpoint')
        assignments.append(key+'=%s');args.append(Jsonb(value) if key in {'apps','inventory','adapter','validation','usage'} and value is not None else value)
    with connect() as c:c.execute('UPDATE studio_ui_setups SET '+','.join(assignments)+' WHERE id=%s',(*args,row['id']))


def validator_version():
    import hashlib
    root=Path('/opt/studio-adapters/generic')
    if not root.is_dir():root=Path(__file__).resolve().parents[2]/'ui-runtime/generic'
    value=hashlib.sha256()
    for path in sorted(root.glob('*')):
        if path.is_file():value.update(path.name.encode()+b'\0'+path.read_bytes())
    return 'source.catalog.v1+'+value.hexdigest()


def reuse_source(source,snapshot,work):
    with connect() as c:
        rows=c.execute("SELECT u.* FROM studio_ui_setups u JOIN studio_code_snapshots s ON s.id=u.snapshot_id WHERE u.source_id=%s AND s.commit_sha=%s AND u.inventory IS NOT NULL ORDER BY u.created_at DESC",(source['id'],snapshot['commit_sha'])).fetchall()
    for old in rows:
        archive=flow.work_root()/str(old['id'])/'source.tar'
        if archive.is_file():
            shutil.copyfile(archive,work/'source.tar');(work/'source.tar').chmod(0o600)
            return old['inventory'],old['apps']
    return collect(source,snapshot,work)


def ensure_source_archive(row,source,snapshot,work):
    archive=work/'source.tar'
    if archive.is_file():return
    # The DB checkpoint can survive loss of the coordinator's work volume.
    try:
        with tempfile.TemporaryDirectory(dir=work) as directory:
            staging=Path(directory)
            inventory,apps=collect(source,snapshot,staging)
            if inventory!=row['inventory'] or apps!=row['apps']:
                raise ValueError('복구한 원본 파일 목록 또는 앱 목록이 준비 당시와 다릅니다. 원본 준비를 다시 시도해 주세요.')
            (staging/'source.tar').replace(archive)
    except (OSError,subprocess.SubprocessError) as error:
        raise RepositoryError('고정 커밋의 원본 파일을 복구하지 못했습니다. 저장소 접근 권한과 작업 볼륨을 확인하고 재시도해 주세요.') from error


def reuse_adapter(row,snapshot,work):
    if row['feedback']:return False
    with connect() as c:
        old=c.execute("""SELECT u.* FROM studio_ui_setups u JOIN studio_code_snapshots s ON s.id=u.snapshot_id
                         WHERE u.source_id=%s AND s.commit_sha=%s AND u.app_path=%s AND u.prompt_version=%s
                           AND (u.status='ready' OR (u.status IN ('review','rejected') AND u.provider=%s AND u.model=%s AND u.ai_mode=%s))
                         ORDER BY (u.status='ready') DESC,u.created_at DESC,u.id DESC LIMIT 1""",
                      (row['source_id'],snapshot['commit_sha'],row['app_path'],row['prompt_version'],row['provider'],row['model'],row['ai_mode'])).fetchone()
    if not old or old['status']=='rejected':return False
    report=old['validation']
    if report.get('validator_version')!=validator_version():return False
    if old['status']=='review':
        # Only carry forward the draft. A new setup must build and verify its own bundle.
        adapter=old['adapter']
        if (adapter.get('kind')=='builtin_mes' or old['inventory']!=row['inventory'] or old['apps']!=row['apps']
                or not report.get('passed') or not report.get('total') or report['total']!=report.get('verified')
                or flow.digest(adapter)!=old['adapter_hash'] or flow.digest(report)!=old['validation_hash']):
            return False
        validate_adapter(adapter,row)
        update(row,'building',adapter=adapter,adapter_hash=old['adapter_hash'],
               usage={'mode':'revalidate','source_setup_id':str(old['id'])},error=None)
        return True
    bundle=Path(settings().native_ui_dir)/str(old['preparation_id'])
    prior=flow.work_root()/str(old['id'])
    if not (bundle/'index.html').is_file() or not (prior/'complete.json').is_file():return False
    target=Path(settings().native_ui_dir)/str(row['id'])
    if target.exists():shutil.rmtree(target)
    shutil.copytree(bundle,target)
    if (prior/'reports').is_dir():shutil.copytree(prior/'reports',work/'reports',dirs_exist_ok=True)
    shutil.copyfile(prior/'complete.json',work/'complete.json')
    update(row,'review',adapter=old['adapter'],adapter_hash=old['adapter_hash'],validation=old['validation'],validation_hash=old['validation_hash'],usage={'mode':'cache','source_setup_id':str(old['id'])},error=None)
    return True


def builtin_mes(row, source, work):
    from . import native_ui
    from .ui_build_worker import process as prepare_builtin
    with connect() as c:
        prepared=c.execute('SELECT * FROM studio_ui_preparations WHERE id=%s',(row['id'],)).fetchone()
        if not prepared:
            prepared=c.execute("INSERT INTO studio_ui_preparations(id,source_id,owner_id,snapshot_id,app,adapter_version,validation_version,status) VALUES(%s,%s,%s,%s,'mes_fe',%s,%s,'queued') RETURNING *",
                               (row['id'],source['id'],source['owner_id'],row['snapshot_id'],native_ui.ADAPTER_VERSION,native_ui.VALIDATION_VERSION)).fetchone()
    prepare_builtin(prepared)
    with connect() as c:prepared=c.execute('SELECT * FROM studio_ui_preparations WHERE id=%s',(row['id'],)).fetchone()
    if prepared['status']!='ready':
        update(row,'failed',error=prepared['error'] or 'MES 원본 어댑터 준비를 완료하지 못했습니다.')
        return
    root=Path('/app/ui-runtime/adapters/mes')
    if not root.is_dir():root=Path(__file__).resolve().parents[2]/'ui-runtime/adapters/mes'
    files=[{'path':p.name,'content':p.read_text()} for p in sorted(root.iterdir()) if p.suffix in {'.mjs','.ts','.tsx','.sh'}]
    adapter={'kind':'builtin_mes','summary':'검증된 MES 관리자 웹 전용 어댑터를 그대로 재사용합니다.','supported':True,
             'files':files,'original_entrypoints':['mes_fe/src/app/App.tsx'],'fixture_summary':'기존 MES 합성 인증·권한·API·메모리 저장을 유지합니다.','limitations':[],
             'screens':prepared['catalog']['screens'],'builtin_version':native_ui.ADAPTER_VERSION}
    checksum=flow.digest(adapter)
    report={'passed':True,'total':prepared['total_screens'],'verified':prepared['verified_screens'],
            'validator_version':prepared['validation_version'],'comparisons':[],'failures':[],'reused_builtin':True}
    comparisons=Path(settings().native_ui_work_dir)/str(row['id'])
    if not (comparisons/'source.png').is_file():
        with connect() as c:
            candidates=c.execute("SELECT id FROM studio_ui_preparations WHERE source_id=%s AND status='ready' AND bundle_hash=%s ORDER BY created_at DESC",(source['id'],prepared['bundle_hash'])).fetchall()
        comparisons=next((Path(settings().native_ui_work_dir)/str(p['id']) for p in candidates if (Path(settings().native_ui_work_dir)/str(p['id'])/'source.png').is_file()),comparisons)
    if (comparisons/'source.png').is_file() and (comparisons/'native.png').is_file():
        images=work/'reports';images.mkdir(exist_ok=True)
        shutil.copyfile(comparisons/'source.png',images/'original-0.png');shutil.copyfile(comparisons/'native.png',images/'native-0.png')
        report['comparisons']=[{'id':'mes-production','source_path':'mes_fe/src/app/pages/production/plan/ProductionPlanEntryPage.tsx','original_image':'original-0.png','native_image':'native-0.png'}]
    completed={'success':True,'adapter_hash':checksum,'validation_hash':flow.digest(report),'validation':report,'bundle_hash':prepared['bundle_hash']}
    (work/'complete.json').write_text(json.dumps(completed))
    update(row,'review',adapter=adapter,adapter_hash=checksum,validation=report,validation_hash=flow.digest(report),usage={'mode':'builtin'},error=None)


def process(row):
    use_current_model(row)
    with connect() as c:source=c.execute('SELECT * FROM studio_sources WHERE id=%s',(row['source_id'],)).fetchone()
    work=flow.work_root()/str(row['id']);work.mkdir(parents=True,exist_ok=True,mode=0o700)
    if not row['snapshot_id']:
        update(row,'resolving');sha,dirty=resolve(source)
        with connect() as c:
            c.execute('SELECT id FROM studio_sources WHERE id=%s FOR UPDATE',(source['id'],))
            snapshot=schedule(c,source,sha,dirty)
            c.execute('UPDATE studio_sources SET current_snapshot_id=%s,last_error=NULL,working_tree_dirty=%s WHERE id=%s',(snapshot['id'],dirty,source['id']))
        row['snapshot_id']=snapshot['id'];update(row,'analyzing',snapshot_id=snapshot['id'])
    with connect() as c:snapshot=c.execute('SELECT * FROM studio_code_snapshots WHERE id=%s',(row['snapshot_id'],)).fetchone()
    if snapshot['status']=='failed':raise ValueError('고정 커밋의 코드 분석에 실패했습니다. 코드 분석 재시도 후 원본 UI를 준비해 주세요.')
    if snapshot['status']!='ready':update(row,'analyzing');return False
    if not row['inventory']:
        inventory,apps=reuse_source(source,snapshot,work)
        if not apps:update(row,'unsupported',inventory=inventory,apps=[],error='원본 트리에서 실행할 웹 앱을 찾지 못했습니다. 웹 앱 진입점·실행 환경을 개발자가 확인해 주세요.');return False
        update(row,'app_selection',inventory=inventory,apps=apps,error=None)
        return False
    if row['status']=='drafting' and row['adapter_hash'] is None:
        if reuse_adapter(row,snapshot,work):return False
        from .native_ui import is_mes
        if is_mes(source) and row['app_path']=='mes_fe':
            builtin_mes(row,source,work)
            return False
        ensure_source_archive(row,source,snapshot,work)
        context=prompt_context(work,{**row,'commit_sha':snapshot['commit_sha']})
        if row['ai_mode']=='mock':
            from .ui_adapter_mock import draft
            result=draft(context,work);usage={'mode':'mock','stage':'ui_adapter'}
        else:
            prompt=Path(__file__).resolve().parents[2]/'prompts'/f"{row['prompt_version']}.md"
            if not prompt.exists():prompt=Path('/prompts')/f"{row['prompt_version']}.md"
            result,usage=structured_completion('ui_adapter',context,row,prompt.read_text(),UiAdapter,row['prompt_version'],max_tokens=32768)
        adapter=UiAdapter.model_validate(result).model_dump()
        checksum=flow.digest(adapter)
        update(row,'building' if adapter['supported'] else 'unsupported',adapter=adapter,adapter_hash=checksum,usage=usage,
               error=None if adapter['supported'] else adapter['unsupported_reason'])
        validate_adapter(adapter,row)
        return False
    if row['status'] in ('building','validating'):
        validate_adapter(row['adapter'],row)
        ensure_source_archive(row,source,snapshot,work)
        request={'kind':'generic','uid':row['executor_uid'],'adapter':row['adapter'],'adapter_hash':row['adapter_hash'],
                 'validator_version':validator_version(),'app_path':row['app_path'],'source_sha256':__import__('hashlib').sha256((work/'source.tar').read_bytes()).hexdigest(),
                 'created_at':int(time.time()),'commit':snapshot['commit_sha']}
        destination=work/'generic-request.json'
        if not destination.exists():
            temporary=work/'request.tmp';temporary.write_text(json.dumps(request,ensure_ascii=False));temporary.replace(destination)
            destination.chmod(0o600)
            work.chmod(0o711)
        request=json.loads(destination.read_text())
        # Persisted deadline is not reset when the coordinator restarts.
        while not (work/'complete.json').is_file():
            if time.time()>request['created_at']+915:raise ValueError('원본 UI 준비가 15분 제한을 초과했습니다. 실행 환경을 확인하고 재시도해 주세요.')
            phase=work/'phase'
            if phase.is_file() and phase.read_text().strip()=='validating' and row['status']!='validating':
                update(row,'validating');row['status']='validating'
            time.sleep(1)
        completed=json.loads((work/'complete.json').read_text())
        report=completed.get('validation') or {'passed':False,'total':len(row['adapter']['screens']),'verified':0,'failures':[]}
        if not completed.get('success'):
            update(row,'failed',validation=report,validation_hash=flow.digest(report),error=completed.get('reason') or '원본 빌드 또는 전체 화면 검증에 실패했습니다.')
            return False
        if completed.get('adapter_hash')!=row['adapter_hash'] or report.get('validator_version')!=request['validator_version'] or not report.get('passed') or report['verified']!=report['total'] or not report['total']:raise ValueError('불완전하거나 다른 버전의 검증 결과입니다.')
        output=work/'dist';target=Path(settings().native_ui_dir)/str(row['id'])
        from .ui_build_worker import bundle_digest
        checksum=bundle_digest(output)
        if checksum!=completed['bundle_hash']:raise ValueError('원본 UI 번들 해시가 다릅니다.')
        if target.exists():shutil.rmtree(target)
        shutil.copytree(output,target)
        for path in target.rglob('*'):path.chmod(0o755 if path.is_dir() else 0o644)
        target.chmod(0o755)
        update(row,'review',validation=report,validation_hash=flow.digest(report),error=None)
    return False


def tick():
    with connect() as c:
        sources=c.execute('SELECT * FROM studio_sources WHERE prepare_ui ORDER BY id FOR UPDATE').fetchall()
        for source in sources:flow.enqueue(c,source)
        row=c.execute('SELECT * FROM studio_ui_setups WHERE status=ANY(%s) ORDER BY created_at,id LIMIT 1',(list(flow.ACTIVE),)).fetchone()
    if not row:return
    try:
        process(row)
        if row['status']=='drafting':
            # Keep the coordinator lane and its work volume through the build handoff.
            with connect() as c:
                building=c.execute("SELECT * FROM studio_ui_setups WHERE id=%s AND status='building'",(row['id'],)).fetchone()
            if building:
                row=building
                process(row)
    except (RepositoryError,ModelError,OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
        logging.getLogger(__name__).warning('ui_setup_failed setup=%s stage=%s type=%s errno=%s',
                                            row['id'],row['status'],type(error).__name__,getattr(error,'errno',None))
        message=str(error) if isinstance(error,(RepositoryError,ModelError,ValueError)) else '원본 수집·어댑터 생성·격리 실행에 실패했습니다. 연결과 실행 환경을 확인해 주세요.'
        update(row,'failed',error=message[:2000])
