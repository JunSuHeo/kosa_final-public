"""Content versions shared by the DB coordinator and credential-free executor."""
import hashlib
from pathlib import Path


def versions(root: Path):
    def digest(paths):
        value = hashlib.sha256()
        for path in sorted(paths):
            value.update(path.name.encode() + b'\0' + path.read_bytes())
        return value.hexdigest()
    files = [path for path in root.iterdir() if path.is_file() and path.suffix in {'.mjs', '.tsx', '.ts', '.html', '.sh', '.txt', '.sha256'}]
    return ('mes.admin.v1+' + digest(files), 'mes.catalog.v1+' + digest(
        [root / name for name in ('validate.mjs', 'compare.mjs', 'validation-toolchain.sha256')]))
