"""Read a full fixed tree without executing repository code or forwarding credentials."""
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import tempfile
import time
from .repositories import github_repository, local_gitdir, local_path, git_entries, git, RepositoryError, SECRET

MAX_ARCHIVE = 250 * 1024 * 1024
MAX_FILES = 15000
SENSITIVE = re.compile(r'(^|[._-])(env|secrets?|credentials?|passwords?|private|dump|database)([._-]|$)', re.I)
KEY = re.compile(rb'-----BEGIN .{0,30}PRIVATE KEY-----|\b(?:sk-proj-|sk-or-v1-|ghp_|github_pat_)[A-Za-z0-9_-]{20,}')


def safe_path(value):
    path = PurePosixPath(value)
    return bool(value and not path.is_absolute() and '..' not in path.parts and '\\' not in value
                and not any(ord(c)<32 for c in value) and len(value)<350)


def permitted(path):
    parts = PurePosixPath(path).parts
    return safe_path(path) and not any(p in {'.git','node_modules','.venv','venv','secrets','credentials','.ssh','.aws','uploads','dumps'} for p in parts) and not SENSITIVE.search(parts[-1]) and not parts[-1].endswith(('.pem','.key','.p12','.pfx','.dump','.sql.gz')) and parts[-1] not in {'.npmrc','.yarnrc','.yarnrc.yml','.pnp.cjs','.pnp.loader.mjs'}


@contextmanager
def fixed_repository(source, commit):
    if source['kind']=='local':
        path=local_path(source['repository']);local_gitdir(path,time.monotonic()+30)
        yield path
        return
    with tempfile.TemporaryDirectory(prefix='studio-ui-source-') as directory:
        path=Path(directory)
        # The trusted collector alone can access the owner's GitHub connection.
        with github_repository(source,'commits/'+commit) as (client,_):
            header=client.headers.get('Authorization')
        env={'PATH':'/usr/local/bin:/usr/bin:/bin','GIT_TERMINAL_PROMPT':'0','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null'}
        if header:
            env.update(GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='http.extraHeader',GIT_CONFIG_VALUE_0='Authorization: '+header)
        subprocess.run(['git','init','-q',str(path)],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        subprocess.run(['git','-C',str(path),'-c','credential.helper=','fetch','--depth=1','--no-tags',source['repository'],commit],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90)
        yield path


def collect(source, snapshot, work):
    archive=work/'source.tar'
    inventory=[];size=0
    with fixed_repository(source,snapshot['commit_sha']) as repo:
        deadline=time.monotonic()+180
        entries=list(git_entries(repo,snapshot['commit_sha'],deadline))
        if len(entries)>MAX_FILES: raise RepositoryError('원본 파일 수가 준비 상한 15,000개를 초과했습니다.')
        with tarfile.open(archive.with_suffix('.tmp'),'w') as target:
            for path,mode,oid,length in entries:
                if mode not in {'100644','100755'} or not permitted(path):continue
                if length>20*1024*1024:raise RepositoryError('원본 단일 파일이 준비 상한 20MB를 초과했습니다.')
                size+=length
                if size>MAX_ARCHIVE:raise RepositoryError('원본 트리가 준비 상한 250MB를 초과했습니다.')
                data=git(['cat-file','blob',oid],directory=repo,deadline=deadline,limit=20*1024*1024+1)
                if KEY.search(data):raise RepositoryError("원본 파일에 비밀값 형식이 있어 준비를 중단했습니다. 저장소에서 제거한 뒤 다시 시도해 주세요.")
                item=tarfile.TarInfo(path);item.size=len(data);item.mode=0o644
                target.addfile(item,io.BytesIO(data))
                inventory.append({'path':path,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    archive.with_suffix('.tmp').replace(archive)
    archive.chmod(0o600)
    apps=discover(archive,inventory)
    return inventory,apps


def discover(archive, inventory):
    paths={row['path'] for row in inventory};apps=[]
    with tarfile.open(archive) as tree:
        for path in sorted(paths):
            if not path.endswith('package.json'):continue
            parent=str(PurePosixPath(path).parent)
            if any(p in {'vendor','dist','build','.next','coverage','test','tests','examples'} for p in PurePosixPath(parent).parts):continue
            try:data=json.load(tree.extractfile(path))
            except (ValueError,TypeError):continue
            dependencies={**data.get('dependencies',{}),**data.get('devDependencies',{})}
            if 'react-native' in dependencies and not ({'react-dom','react-native-web'} & set(dependencies)):continue
            framework=next((name for name in ('next','nuxt','@angular/core','@sveltejs/kit','svelte','vue','react','vite') if name in dependencies),None)
            if not framework:continue
            apps.append({'path':parent,'name':str(data.get('name') or parent),'framework':framework,
                         'files':sum(p.startswith(parent+'/') if parent!='.' else True for p in paths),
                         'lockfile':next((name for name in ('package-lock.json','pnpm-lock.yaml','yarn.lock') if (parent+'/' if parent!='.' else '')+name in paths),None)})
        if not apps:
            for path in sorted(paths):
                if PurePosixPath(path).name=='index.html' and not any(p in {'dist','build','vendor','test','tests'} for p in PurePosixPath(path).parts):
                    parent=str(PurePosixPath(path).parent)
                    apps.append({'path':parent,'name':parent if parent!='.' else '웹 앱','framework':'html','files':sum(p.startswith(parent+'/') if parent!='.' else True for p in paths),'lockfile':None})
    return apps


def prompt_context(work, row):
    app=row['app_path'];prefix='' if app=='.' else app+'/'
    inventory=[item for item in row['inventory'] if item['path'].startswith(prefix)]
    code=[item for item in inventory if PurePosixPath(item['path']).suffix in {'.js','.jsx','.ts','.tsx','.vue','.svelte','.html','.css','.json'} and item['size']<100000 and 'lock' not in item['path']]
    def score(item):
        path=item['path'].lower()
        return sum(word in path for word in ('main.','app.','index.','router','routes','layout','provider','context','api','auth','store','package.json'))
    selected=[];budget=160000
    with tarfile.open(work/'source.tar') as tree:
        for item in sorted(code,key=score,reverse=True):
            data=tree.extractfile(item['path']).read().decode('utf-8',errors='replace')
            if SECRET.search(data):continue
            if len(data.encode())>budget:continue
            selected.append({**item,'content':data});budget-=len(data.encode())
    return {'app_path':app,'apps':row['apps'],'inventory':inventory,'source_files':selected,
            'feedback':row['feedback'],'commit_sha':row['commit_sha']}


def validate_adapter(adapter, row):
    paths={item['path'] for item in row['inventory']};app=row['app_path']
    def inside(path):return path in paths and (app=='.' or path.startswith(app+'/'))
    if not adapter['supported']:return
    if len({screen['id'] for screen in adapter['screens']})!=len(adapter['screens']):raise ValueError('화면 ID가 중복됩니다.')
    if any(not inside(path) for path in adapter['original_entrypoints']):raise ValueError('원본 진입점이 고정 앱에 없습니다.')
    if any(not inside(screen['path']) for screen in adapter['screens']):raise ValueError('화면의 원본 파일이 고정 앱에 없습니다.')
    # Every discovered business page/dialog must have an explicit screen/state.
    expected={path for path in paths if (app=='.' or path.startswith(app+'/')) and re.search(r'(?:Page|View|Dialog|Modal|Popup)\.(?:tsx?|jsx?|vue|svelte)$|/(?:pages|views)/.+\.(?:tsx|jsx|vue|svelte|html)$|/page\.(?:tsx|jsx)$',path) and not any(p in {'test','tests','__tests__'} for p in PurePosixPath(path).parts)}
    covered={screen['path'] for screen in adapter['screens']}
    if expected-covered:raise ValueError('원본 화면 연결 누락: '+', '.join(sorted(expected-covered)[:4]))
    names=[file['path'] for file in adapter['files']]
    if len(set(names))!=len(names) or any(not safe_path(path) or PurePosixPath(path).suffix not in {'.mjs','.js','.ts','.tsx','.jsx','.json','.html','.css'} for path in names):raise ValueError('어댑터 파일 경로가 유효하지 않습니다.')
    if sum(len(file['content'].encode()) for file in adapter['files'])>300000:raise ValueError('어댑터 코드가 300KB를 초과했습니다.')
    for screen in adapter['screens']:
        if len({e['id'] for e in screen['elements']})!=len(screen['elements']):raise ValueError('원본 요소 ID가 중복됩니다.')
        for element in screen['elements']:
            if ('control' in element['operations'])!=('options' in element['operations']):raise ValueError('선택 입력은 control과 options 연결을 함께 선언해야 합니다.')
    for command in adapter['build_commands']:
        if not command or len(command)>30 or command[0] not in {'node','python','python3','npm'} or any(len(arg)>500 or '\x00' in arg for arg in command):raise ValueError('지원하지 않는 격리 빌드 명령입니다.')
        for argument in command:
            if argument.startswith('{adapter}/') and argument[len('{adapter}/'):] not in names:raise ValueError('빌드 명령의 어댑터 파일 누락: '+argument)
