"""Build executor: no DB/model/GitHub credentials, no API/bundle/attachment mounts."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time
from ui_version import versions

ROOT = Path('/var/lib/studio/ui-work')
ADAPTER = Path('/opt/studio-adapters/adapters/mes/build.sh')


def execute(work):
    adapter_version, validation_version = versions(ADAPTER.parent)
    request = json.loads((work / 'request.json').read_text())
    if (request.get('repository') != 'https://github.com/uzini-1412/standard-single-process-mes'
            or not re.fullmatch(r'[0-9a-f]{40}', request.get('commit', ''))
            or request.get('adapter_version') != adapter_version or request.get('validation_version') != validation_version):
        raise ValueError('Unsupported fixed build request')
    for name in ('repo', 'dist'):
        if (work / name).exists():
            shutil.rmtree(work / name)
    env = {'PATH': os.environ['PATH'], 'HOME':str(work / 'home'), 'LANG':'C.UTF-8',
           'PLAYWRIGHT_BROWSERS_PATH':'/opt/ui-browsers','GIT_TERMINAL_PROMPT':'0'}
    Path(env['HOME']).mkdir(exist_ok=True)
    with (work / 'build.log').open('w') as output:
        child = subprocess.Popen(['sh',str(ADAPTER),request['repository'],request['commit'],str(work)],
                                 env=env,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            code = child.wait(timeout=900)
        except BaseException:
            os.killpg(child.pid,signal.SIGKILL)
            child.wait()
            raise
    return {'success':code==0,'reason':None if code==0 else 'adapter_unsupported' if code==42 else 'build_or_validation_failed'}


def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    with (ROOT / '.executor.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        while True:
            for work in sorted(ROOT.iterdir(),key=lambda path:path.name):
                if (not work.is_dir() or not re.fullmatch(r'[0-9a-f-]{36}',work.name)
                        or not (work/'request.json').is_file() or (work/'complete.json').exists()):
                    continue
                try:
                    result=execute(work)
                except subprocess.TimeoutExpired:
                    result={'success':False,'reason':'timeout'}
                except (OSError,ValueError,KeyError):
                    result={'success':False,'reason':'executor_failed'}
                temporary=work/'complete.tmp'
                temporary.write_text(json.dumps(result))
                temporary.replace(work/'complete.json')
            time.sleep(1)


if __name__=='__main__':
    main()
