"""Compare original research artifacts and all original database rows."""
from pathlib import Path
import hashlib
import json
import sqlite3

root=Path(__file__).resolve().parents[1]
backup=root/'backups/audit_20261101T171539Z'
manifest=json.loads((backup/'manifest.json').read_text())
changed=[]
checked=0
for rel,digest in manifest.items():
    if Path(rel).parts[0] not in ('data','reports') and rel!='ui_preferences.json':continue
    checked+=1
    path=root/rel
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        changed.append(rel)
db=sqlite3.connect((root/'state.db').as_uri()+'?mode=ro',uri=True)
db.execute('ATTACH DATABASE ? AS original',(backup.joinpath('state.db').as_uri()+'?mode=ro',))
missing={}
tables=[r[0] for r in db.execute("SELECT name FROM original.sqlite_master WHERE type='table' AND name!='sqlite_sequence'")]
for table in tables:
    cols=','.join('"'+r[1]+'"' for r in db.execute(f'PRAGMA original.table_info("{table}")'))
    count=db.execute(f'SELECT count(*) FROM (SELECT {cols} FROM original."{table}" EXCEPT SELECT {cols} FROM main."{table}")').fetchone()[0]
    if count:missing[table]=count
result={'original_files_checked':checked,'changed_original_files':changed,
        'original_tables_checked':len(tables),'missing_or_changed_original_rows':missing,
        'sqlite_integrity':db.execute('PRAGMA integrity_check').fetchone()[0]}
db.close()
(root/'audit/preservation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
assert not changed and not missing
