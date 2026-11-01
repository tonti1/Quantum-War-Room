"""Conservative single-market final-period reservations, surviving crashes."""
import json
import time
from core import connect, initialize


def claim(owner, frame, candidates):
    initialize()
    start = frame.index.min().tz_convert('UTC').isoformat()
    end = frame.index.max().tz_convert('UTC').isoformat()
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS holdout_reservations (
            owner TEXT PRIMARY KEY, start_utc TEXT NOT NULL, end_utc TEXT NOT NULL,
            reserved_at REAL NOT NULL, candidates_json TEXT NOT NULL)''')
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM holdout_reservations WHERE start_utc<=? AND end_utc>=?',
                      (end,start)).fetchone():
            return False
        legacy=db.execute('''SELECT 1 FROM job_data_snapshots s JOIN test_executions t
            ON s.job_id=t.job_id WHERE t.test_type LIKE 'HOLDOUT_%'
            AND replace(s.holdout_start_utc,' ','T')<=?
            AND replace(s.holdout_end_utc,' ','T')>=? LIMIT 1''',(end,start)).fetchone()
        if legacy:
            return False
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='campaign_holdout_one_shot'").fetchone():
            old=db.execute('''SELECT 1 FROM campaign_holdout_one_shot h
                JOIN autonomous_campaigns c ON c.id=h.campaign_id
                JOIN job_data_snapshots s ON s.source_path=c.data_path
                WHERE replace(s.holdout_start_utc,' ','T')<=?
                AND replace(s.holdout_end_utc,' ','T')>=? LIMIT 1''',(end,start)).fetchone()
            if old:
                return False
        db.execute('INSERT INTO holdout_reservations VALUES(?,?,?,?,?)',
                   (owner,start,end,time.time(),json.dumps(candidates,sort_keys=True,default=str)))
    return True
