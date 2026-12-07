"""Offline per-job UID execution. No DB, model keys, GitHub credentials or network."""
from html.parser import HTMLParser
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import time
from common import jobs,write,chown_tree,run,safe,bundle_digest,version

HERE=Path(__file__).parent


def export_source(work,request):
    source=work/'project';source.mkdir(exist_ok=True)
    with tarfile.open(work/'source.tar') as tree:
        total=0
        for member in tree:
            if not member.isfile() or not safe(member.name):raise ValueError('Invalid source archive entry')
            total+=member.size
            if total>250*1024*1024:raise ValueError('Source archive is too large')
            destination=source/member.name;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(tree.extractfile(member).read())
    return source


class Scripts(HTMLParser):
    def __init__(self,dist):
        super().__init__(convert_charrefs=False);self.parts=[];self.inline=None;self.attrs='';self.dist=dist;self.counter=0
    def handle_starttag(self,tag,attrs):
        data=dict(attrs)
        if tag=='script' and not data.get('src') and data.get('type','') not in ('application/json','application/ld+json','importmap'):
            self.inline=[];self.attrs=self.get_starttag_text();return
        self.parts.append(self.get_starttag_text())
    def handle_endtag(self,tag):
        if tag=='script' and self.inline is not None:
            filename='studio-inline-'+str(self.counter)+'.js';self.counter+=1
            while (self.dist/filename).exists():filename='studio-inline-'+str(self.counter)+'.js';self.counter+=1
            (self.dist/filename).write_text(''.join(self.inline));self.parts.append(self.attrs[:-1]+' src="./'+filename+'"></script>');self.inline=None
        else:self.parts.append('</'+tag+'>')
    def handle_data(self,data):(self.inline if self.inline is not None else self.parts).append(data)
    def handle_entityref(self,name):self.parts.append('&'+name+';')
    def handle_charref(self,name):self.parts.append('&#'+name+';')
    def handle_decl(self,data):self.parts.append('<!'+data+'>')
    def handle_comment(self,data):self.parts.append('<!--'+data+'-->')
    def handle_startendtag(self,tag,attrs):self.parts.append(self.get_starttag_text())


def prepare_output(dist,adapter,app):
    if not (dist/'index.html').is_file() or not (dist/'baseline.html').is_file():raise ValueError('Native and original baseline entrypoints are required')
    # Never trust a model's catalog or verification script.
    catalog={'app':app,'version':hashlib.sha256(json.dumps(adapter['screens'],sort_keys=True).encode()).hexdigest(),'screens':adapter['screens']}
    (dist/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False))
    (dist/'catalog.js').write_text('export default '+json.dumps(catalog)+';')
    for filename in ('guard.js','browser.js','runtime.js'):shutil.copyfile(HERE/filename,dist/('studio-'+filename))
    for name in ('index.html','baseline.html'):
        target=dist/name;parser=Scripts(dist);parser.feed(target.read_text());text=''.join(parser.parts)
        guard='<script src="./studio-guard.js"></script><script src="./studio-browser.js"></script>'
        text=text.replace('<head>','<head>'+guard,1) if '<head>' in text else guard+text
        if name=='index.html':text=text.replace('</body>','<script type="module" src="./studio-runtime.js"></script></body>')
        target.write_text(text)
    return catalog


def execute(work,request):
    if request['validator_version']!=version():raise ValueError('Fixed validator version is unavailable')
    if request['source_sha256']!=hashlib.sha256((work/'source.tar').read_bytes()).hexdigest():raise ValueError('Source snapshot hash mismatch')
    dependency=json.loads((work/'dependencies.json').read_text())
    if not dependency['success']:return {'success':False,'reason':dependency['reason']}
    uid=request['uid'];adapter=request['adapter']
    for name in ('project','adapter','dist','reports','home'):
        existing=work/name
        if existing.exists():shutil.rmtree(existing)
    source=export_source(work,request)
    app=source/request['app_path']
    if not app.is_dir() or not app.resolve().is_relative_to(source.resolve()):raise ValueError('Invalid selected app')
    directory=work/'adapter';directory.mkdir(exist_ok=True)
    for item in adapter['files']:
        if not safe(item['path']):raise ValueError('Invalid adapter path')
        target=directory/item['path'];target.parent.mkdir(parents=True,exist_ok=True);target.write_text(item['content'])
    dependencies=work/'dependencies/node_modules'
    if dependencies.exists():shutil.copytree(dependencies,app/'node_modules',symlinks=True)
    dist=work/'dist';dist.mkdir(exist_ok=True)
    reports=work/'reports';reports.mkdir(exist_ok=True)
    home=work/'home';home.mkdir(exist_ok=True)
    for path in (source,directory,dist,reports,home):chown_tree(path,uid)
    env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(home),'LANG':'C.UTF-8','PLAYWRIGHT_BROWSERS_PATH':'/opt/ui-browsers',
         'STUDIO_SOURCE_DIR':str(source),'STUDIO_APP_DIR':str(app),'STUDIO_ADAPTER_DIR':str(directory),'STUDIO_OUT_DIR':str(dist)}
    replacements={'{source}':str(source),'{app}':str(app),'{adapter}':str(directory),'{out}':str(dist)}
    for command in adapter['build_commands']:
        if not command or command[0] not in {'node','python','python3','npm'}:raise ValueError('Unsupported build command')
        argv=[]
        for argument in command:
            for key,value in replacements.items():argument=argument.replace(key,value)
            argv.append(argument)
        run(argv,app,uid,env,work/'build.log',request['created_at']+900)
    for item in adapter['files']:
        if (directory/item['path']).read_text()!=item['content']:raise ValueError('Build mutated the reviewed adapter definition')
    bundle_digest(dist)  # Reject links before trusted code reads/writes output files.
    prepare_output(dist,adapter,request['app_path'])
    # Expose only safe files to the validator child; request/source archives remain root-only.
    chown_tree(dist,uid)
    (work/'phase').write_text('validating')
    try:run(['node',str(HERE/'validate.mjs'),str(work)],work,uid,env,work/'validation.log',request['created_at']+900)
    except subprocess.CalledProcessError:
        if not (reports/'validation.json').is_file():raise
    report=json.loads((reports/'validation.json').read_text());report['validator_version']=request['validator_version']
    return {'success':report['passed'],'reason':None if report['passed'] else '원본 전체 화면·비교 검증에 실패했습니다. 실패 화면과 어댑터를 검토해 주세요.',
            'adapter_hash':request['adapter_hash'],'validation_hash':hashlib.sha256(json.dumps(report,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),
            'bundle_hash':bundle_digest(dist),'validation':report}


def failure_reason(work,error):
    reason='격리된 원본 빌드에 실패했습니다. 어댑터·원본 진입점·지원 실행 환경을 확인해 주세요.'
    if isinstance(error,(ValueError,KeyError)):return reason+' '+str(error)[:400]
    import re
    for name in ('validation.log','build.log'):
        path=work/name
        if not path.is_file():continue
        lines=path.read_text(errors='replace')[-12000:].splitlines()
        detail=next((line for line in lines if re.match(r'^(?:Error|TypeError|ReferenceError|SyntaxError|error during build|npm error)',line)),None)
        if detail:return reason+' '+re.sub(r'[\x00-\x1f\x7f]','',detail.replace(str(work),'$WORK'))[:400]
    return reason


def main():
    while True:
        for work in jobs():
            if not (work/'dependencies.json').is_file():continue
            try:
                request=json.loads((work/'generic-request.json').read_text());result=execute(work,request)
            except subprocess.TimeoutExpired:result={'success':False,'reason':'원본 UI 준비가 15분 제한을 초과했습니다.'}
            except (OSError,ValueError,KeyError,subprocess.SubprocessError) as error:result={'success':False,'reason':failure_reason(work,error)}
            write(work/'complete.json',result)
        time.sleep(1)


if __name__=='__main__':main()
