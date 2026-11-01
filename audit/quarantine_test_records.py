"""One-time cleanup of precisely identified audit test artifacts; exports first."""
from pathlib import Path
import sqlite3
import json
import shutil

root = Path(__file__).resolve().parents[1]
jobs = ['f5628362d0c6','b60dfd73e64f','173acbadb075','8d0f7c931e8e',
        '69594942ebee','59c475a3f5f6','62a22a2aac43','63febd4bf06f','f5d0172b782a']
campaigns = ['CAM-3a8acd4bd574','CAM-707a96f315cc','CAM-594378b5d4f4']
dest = root / 'audit' / 'quarantined_test_artifacts'
dest.mkdir(exist_ok=True)
db = sqlite3.connect(root / 'state.db', uri=True)
db.row_factory = sqlite3.Row
db.execute('ATTACH DATABASE ? AS original',
           ((root/'backups/audit_20261101T171539Z/state.db').as_uri()+'?mode=ro',))
export = {}
with db:
    for table, field, ids in [
        ('jobs','id',jobs),('events','job_id',jobs),('trials','job_id',jobs),
        ('stage_history','job_id',jobs),('test_executions','job_id',jobs),
        ('job_data_snapshots','job_id',jobs),('gemini_request_slots','job_id',jobs),
        ('autonomous_campaigns','id',campaigns),('campaign_events','campaign_id',campaigns),
        ('campaign_evidence','campaign_id',campaigns),('campaign_portfolios','campaign_id',campaigns),
        ('campaign_holdout_one_shot','campaign_id',campaigns),
        ('holdout_reservations','owner',['campaign-a','future'])]:
        marks=','.join('?' for _ in ids)
        if table in ('jobs','autonomous_campaigns'):
            assert not db.execute(f'SELECT 1 FROM original.{table} WHERE id IN ({marks})',ids).fetchone()
        rows=[dict(r) for r in db.execute(f'SELECT * FROM {table} WHERE {field} IN ({marks})',ids)]
        export[table]=rows
        db.execute(f'DELETE FROM {table} WHERE {field} IN ({marks})',ids)
    keys=['job:'+j for j in jobs]
    marks=','.join('?' for _ in keys)
    rows=[dict(r) for r in db.execute(f'SELECT * FROM run_counters WHERE key IN ({marks})',keys)]
    export['run_counters']=rows
    db.execute("UPDATE run_counters SET value=value-? WHERE key='backtests_total'",(sum(r['value'] for r in rows),))
    db.execute(f'DELETE FROM run_counters WHERE key IN ({marks})',keys)
    (dest/'database_rows.json').write_text(json.dumps(export,indent=2),encoding='utf-8')
db.close()
for identifier in jobs+campaigns:
    for src in (root/'reports').glob(identifier+'_*'):
        target=dest/src.name
        assert src.resolve().is_relative_to(root) and target.resolve().is_relative_to(root)
        shutil.move(str(src),str(target))
print('Quarantined only identified synthetic audit records and their local report files.')
