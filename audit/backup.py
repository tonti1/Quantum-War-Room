"""Snapshot sources and research artifacts; never copy credentials."""
from pathlib import Path
import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timezone

root = Path(__file__).resolve().parents[1]
dest = root / 'backups' / datetime.now(timezone.utc).strftime('audit_%Y%m%dT%H%M%SZ')
dest.mkdir(parents=True)
files = [p for p in root.iterdir() if p.is_file() and p.suffix != '.db' and p.name != '.env']
for folder in ('data', 'reports', 'logs', 'tests'):
    files.extend(p for p in (root / folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
manifest = {}
for src in files:
    rel = src.relative_to(root)
    target = dest / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != hashlib.sha256(src.read_bytes()).hexdigest():
        raise RuntimeError(f'Source changed during backup: {rel}')
    manifest[str(rel)] = digest
with sqlite3.connect((root / 'state.db').as_uri() + '?mode=ro', uri=True) as src:
    with sqlite3.connect(dest / 'state.db') as target:
        src.backup(target)
        assert target.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
manifest['state.db'] = hashlib.sha256((dest / 'state.db').read_bytes()).hexdigest()
(dest / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
print(json.dumps({'backup': str(dest), 'files': len(manifest), 'sqlite_integrity': 'ok'}))
