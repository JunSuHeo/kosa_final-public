"""Networked dependency fetcher. It sees only package manifests, never source/adapter data."""
import json
import os
import subprocess
import tarfile
import time
from common import jobs,write,chown_tree,run


def install(work,request):
    if request['adapter']['install']=='none':return
    uid=request['uid'];dependencies=work/'dependencies'
    dependencies.mkdir(exist_ok=True);dependencies.chmod(0o700)
    prefix='' if request['app_path']=='.' else request['app_path']+'/'
    with tarfile.open(work/'source.tar') as tree:
        for name in ('package.json','package-lock.json'):
            try:data=tree.extractfile(prefix+name).read()
            except KeyError:raise ValueError('npm ci requires the selected app package-lock.json')
            (dependencies/name).write_bytes(data)
    home=dependencies/'.home';home.mkdir(exist_ok=True)
    for name in ('user.npmrc','global.npmrc'):(home/name).write_text('')
    chown_tree(dependencies,uid)
    env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(home),'LANG':'C.UTF-8','GIT_TERMINAL_PROMPT':'0'}
    run(['npm','ci','--ignore-scripts','--no-audit','--no-fund','--userconfig='+str(home/'user.npmrc'),'--globalconfig='+str(home/'global.npmrc'),'--cache='+str(home/'cache')],dependencies,uid,env,work/'dependencies.log',request['created_at']+900)


def main():
    while True:
        for work in jobs():
            if (work/'dependencies.json').exists():continue
            try:
                request=json.loads((work/'generic-request.json').read_text())
                install(work,request);result={'success':True}
            except (OSError,ValueError,KeyError,subprocess.SubprocessError):result={'success':False,'reason':'원본 잠금 의존성을 안전하게 설치하지 못했습니다. 잠금 파일·워크스페이스·지원 실행 환경을 확인해 주세요.'}
            write(work/'dependencies.json',result)
        time.sleep(1)


if __name__=='__main__':main()
