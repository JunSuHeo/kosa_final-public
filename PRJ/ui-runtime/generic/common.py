"""Trusted helpers shared by dependency collection and offline build processes."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import signal
import subprocess
import time

ROOT=Path('/var/lib/studio/ui-adapters')


def write(path,value):
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(value));temporary.replace(path)


def jobs():
    if not ROOT.is_dir():return []
    import re
    return [path for path in sorted(ROOT.iterdir()) if path.is_dir() and re.fullmatch(r'[0-9a-f-]{36}',path.name) and (path/'generic-request.json').is_file() and not (path/'complete.json').exists()]


def safe(path):
    p=PurePosixPath(path)
    return bool(path and not p.is_absolute() and '..' not in p.parts and '\\' not in path and '\x00' not in path)


def chown_tree(path,uid):
    for item in [path,*path.rglob('*')]:
        if item.is_symlink():
            # npm package executable links stay inside the private dependency tree.
            if not item.resolve().is_relative_to(path.resolve()):raise ValueError('Escaping dependency link')
            continue
        os.chown(item,uid,uid)
    path.chmod(0o700)


def child(uid):
    def drop():
        import ctypes
        ctypes.CDLL(None).prctl(38,1,0,0,0)  # PR_SET_NO_NEW_PRIVS
        os.setgroups([]);os.setgid(uid);os.setuid(uid)
    return drop


def run(argv,cwd,uid,env,output,deadline):
    remaining=deadline-time.time()
    if remaining<=0:raise subprocess.TimeoutExpired(argv[0],900)
    with output.open('ab') as log:
        process=subprocess.Popen(argv,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,preexec_fn=child(uid),start_new_session=True)
        try:
            code=process.wait(timeout=remaining)
            if code:raise subprocess.CalledProcessError(code,argv[0])
        finally:
            # Also terminate background grandchildren before validation/copying.
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            process.wait()


def bundle_digest(root):
    value=hashlib.sha256()
    for path in sorted(root.rglob('*')):
        if path.is_symlink():raise ValueError('Bundle symlinks are forbidden')
        if path.is_file():
            if path.suffix=='.map':raise ValueError('Source maps are forbidden')
            value.update(path.relative_to(root).as_posix().encode()+b'\0'+path.read_bytes())
    return value.hexdigest()


def version():
    root=Path(__file__).parent;value=hashlib.sha256()
    expected=(root/'toolchain.sha256').read_text().split()[0]
    if hashlib.sha256(Path('/opt/ui-check/package-lock.json').read_bytes()).hexdigest()!=expected:raise ValueError('Validation toolchain lock mismatch')
    for path in sorted(root.glob('*')):
        if path.is_file():value.update(path.name.encode()+b'\0'+path.read_bytes())
    return 'source.catalog.v1+'+value.hexdigest()
