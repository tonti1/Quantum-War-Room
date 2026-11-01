"""Immutable experiment records and portable, integrity-checked offline bundles."""
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import time
import numpy as np
import pandas as pd


def clean(value):
    if isinstance(value,dict):return {str(k):clean(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [clean(v) for v in value]
    if isinstance(value,float) and not math.isfinite(value):return None
    return value


def encode(value):
    return json.dumps(clean(value),sort_keys=True,separators=(',',':'),allow_nan=False)


def digest(value):return hashlib.sha256(encode(value).encode()).hexdigest()


def versions():
    root=Path(__file__).resolve().parent
    return {'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,
            'sources':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob('*.py'))}}


def prepare(frame,specs,config,families,job):
    if frame.index.tz is None:raise ValueError('Archive requires timezone-aware data')
    data={'columns':list(frame.columns),'values':frame.to_numpy().tolist(),
          'index_ns':frame.index.as_unit('ns').asi8.tolist()}
    stage=os.environ.get('QWR_BACKTEST_STAGE','Backtest Python')
    request={'schema':1,'job_id':job,'attempt':os.environ.get('QWR_CURRENT_ATTEMPT'),
             'stage':stage,'protected_holdout':'holdout' in stage.lower(),
             'dataset_sha256':digest(data),'code':versions(),'hypotheses':specs,
             'config':config,'families':list(families),'seed':config.get('seed'),
             'window':{'start':frame.index[0].isoformat(),'end':frame.index[-1].isoformat(),'rows':len(frame)}}
    return digest(request),request,data


def lookup(identifier):
    from core import connect
    with connect() as db:
        row=db.execute('SELECT manifest_json,sha256 FROM experiment_manifests WHERE experiment_id=?',(identifier,)).fetchone()
    if not row:return None
    if hashlib.sha256(row[0].encode()).hexdigest()!=row[1]:raise ValueError('Manifest integrity failure')
    return json.loads(row[0])


def commit(identifier,request,data,result):
    from core import connect
    record={**request,'experiment_id':identifier,'created_utc':pd.Timestamp.now(tz='UTC').isoformat(),
            'dataset':data,'result':clean(result),'result_sha256':digest(result)}
    payload=encode(record)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        prior=db.execute('SELECT manifest_json FROM experiment_manifests WHERE experiment_id=?',(identifier,)).fetchone()
        if prior:
            if json.loads(prior[0])['result_sha256']!=record['result_sha256']:
                raise ValueError('Conflicting result for committed experiment')
            return
        db.execute('INSERT INTO experiment_manifests VALUES(?,?,?,?)',
                   (identifier,payload,hashlib.sha256(payload.encode()).hexdigest(),time.time()))
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',
                   (request['job_id'],'backtest:'+identifier,encode({'experiment_id':identifier}),time.time()))
        for counter in ('backtests_total','job:'+request['job_id']):
            db.execute('INSERT INTO counter_ledger VALUES(?,?,?,?)',
                       (identifier+':'+counter,counter,1,time.time()))
            db.execute('INSERT INTO run_counters VALUES(?,1) ON CONFLICT(key) DO UPDATE SET value=value+1',(counter,))


def export_bundle(database,identifier,destination):
    import sqlite3
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as db:
        row=db.execute('SELECT manifest_json,sha256 FROM experiment_manifests WHERE experiment_id=?',(identifier,)).fetchone()
    if not row:raise ValueError('Unknown archived experiment')
    if hashlib.sha256(row[0].encode()).hexdigest()!=row[1]:raise ValueError('Manifest integrity failure')
    record=json.loads(row[0])
    if record['protected_holdout']:raise ValueError('Final holdout export/replay is prohibited')
    target=Path(destination)
    target.mkdir(parents=True,exist_ok=False)
    data=record.pop('dataset')
    (target/'dataset.json').write_text(encode(data),encoding='utf-8')
    (target/'manifest.json').write_text(encode(record),encoding='utf-8')
    (target/'manifest.sha256').write_text(digest(record),encoding='ascii')
    return target/'manifest.json'


def replay(manifest_path,report=None):
    path=Path(manifest_path)
    record=json.loads(path.read_text(encoding='utf-8'))
    if digest(record)!=(path.parent/'manifest.sha256').read_text().strip():raise ValueError('Altered manifest')
    if record['protected_holdout']:raise ValueError('Final holdout replay is prohibited')
    if record['code']!=versions():raise ValueError('Engine or dependency version mismatch')
    data=json.loads((path.parent/'dataset.json').read_text(encoding='utf-8'))
    if digest(data)!=record['dataset_sha256']:raise ValueError('Altered dataset')
    frame=pd.DataFrame(data['values'],columns=data['columns'],index=pd.to_datetime(data['index_ns'],utc=True))
    from engine import _backtest_impl
    # No worker, Gemini, optimizer or holdout selector participates in replay.
    previous=os.environ.pop('QWR_ACTIVE_JOB_ID',None)
    try:actual=_backtest_impl(frame,record['hypotheses'],record['config'],active_families=tuple(record['families']))
    finally:
        if previous is not None:os.environ['QWR_ACTIVE_JOB_ID']=previous
    expected=record['result']
    checks={'operations':digest(actual['trades'])==digest(expected['trades'])}
    for key in ('total_pnl_usd','max_drawdown_pct','profit_factor'):
        checks[key]=actual['summary'][key]==expected['summary'][key]
    checks['entire_result']=digest(actual)==record['result_sha256']
    audit={'experiment_id':record['experiment_id'],'passed':all(checks.values()),'checks':checks}
    if report:
        with Path(report).open('x',encoding='utf-8') as out:
            out.write('# Auditoría de reproducción offline\n\nExperimento: '+record['experiment_id']+'\n\n'+
                      '\n'.join('- '+k+': '+('OK' if v else 'DIFERENTE') for k,v in checks.items())+
                      '\n\nReproducción determinista; no acredita rentabilidad. Sin Gemini ni optimización.\n')
            out.write('\n## Procedencia y configuración\n\n```json\n'+json.dumps({
                k:record[k] for k in ('dataset_sha256','code','hypotheses','config','seed','window','created_utc')
            },ensure_ascii=False,indent=2)+'\n```\n')
    return audit
