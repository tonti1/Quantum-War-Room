"""Durable audit/event-study service using existing SQLite checkpoints and OS locks."""
import hashlib
import json
import time
from pathlib import Path
import pandas as pd
import core
from lab_runtime import exclusive_run
from data_auditor import audit, digest, markdown, VERSION as AUDIT_VERSION
from statistical_validator import contract, study, adjusted_pvalues


def implementation():
    return {name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('data_auditor.py','statistical_validator.py','math_dsl.py','science_service.py')}


def get(scope, key):
    with core.connect() as db:
        row=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,key)).fetchone()
    return json.loads(row[0]) if row else None


def put(scope, key, value, immutable=False):
    data=json.dumps(value,sort_keys=True,allow_nan=False)
    with core.connect() as db:
        if immutable:
            old=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,key)).fetchone()
            if old and old[0]!=data:raise RuntimeError('Scientific checkpoint integrity conflict')
            db.execute('INSERT OR IGNORE INTO durable_checkpoints VALUES(?,?,?,?)',(scope,key,data,time.time()))
        else:
            if scope=='statistical-state' and value.get('status')=='RUNNING' and value.get('progress',0)>10:
                old=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,key)).fetchone()
                if old and json.loads(old[0]).get('status') in ('PAUSED','CANCELLED'):return
            db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?) ON CONFLICT(scope,operation) DO UPDATE SET result_json=excluded.result_json', (scope,key,data,time.time()))
        if scope=='statistical-state':
            event=str(time.time_ns())
            db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',('statistical-events:'+key,event,data,time.time()))


def history(scope):
    with core.connect() as db:
        rows=db.execute('SELECT operation,result_json FROM durable_checkpoints WHERE scope=? ORDER BY created DESC',(scope,)).fetchall()
    return [{'id':r[0],**json.loads(r[1])} for r in rows]


def audit_cached(frame, config=None, requirements=None):
    key=hashlib.sha256(json.dumps([AUDIT_VERSION,digest(frame),config or {},requirements or {}],sort_keys=True).encode()).hexdigest()
    with exclusive_run('data-audit',key):
        saved=get('data-audits',key)
        if saved:
            export('audit-'+key,saved,markdown(saved))
            return saved
        result=audit(frame,config,requirements)
        if result['audit_id']!=key:raise RuntimeError('Audit cache identity mismatch')
        put('data-audits',key,result,True)
        export('audit-'+key,result,markdown(result))
        return result


def export(key, report, readable=None):
    directory=Path(core.DB).parent/'scientific_artifacts';directory.mkdir(exist_ok=True)
    for suffix,content in [('json',json.dumps(report,indent=2,sort_keys=True,allow_nan=False)),('md',readable or '# Statistical Validator\n\n'+report.get('status','')+'\n\n```json\n'+json.dumps({k:v for k,v in report.items() if k!='events'},indent=2,sort_keys=True,allow_nan=False)+'\n```\n')]:
        target=directory/(key+'.'+suffix)
        if target.exists():
            if target.read_text(encoding='utf-8')!=content:raise RuntimeError('Archived report changed')
        else:
            temp=target.with_suffix(target.suffix+'.tmp');temp.write_text(content,encoding='utf-8');temp.replace(target)


def register(frame, raw, audit_config=None):
    spec=contract(raw)
    if digest(frame)!=spec['dataset_sha256']:raise ValueError('Dataset hash mismatch')
    identity={k:v for k,v in spec.items() if k not in ('id','description','rationale')}
    identity.update(audit_configuration=audit_config or {},implementation=implementation())
    key=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    scope='statistical-budget:'+spec['dataset_sha256']
    policy={k:spec[k] for k in ('criteria','horizons','directions','costs','benchmark')}
    with core.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        prior_inputs=db.execute("SELECT result_json FROM durable_checkpoints WHERE scope='statistical-input'").fetchall()
        # Exposure ledger is independent of content hash: relabeling validation
        # prices or changing parameters must not turn them into fresh TRAIN.
        for row in prior_inputs:
            old=json.loads(row[0]);previous=old['spec'];period=old.get('period')
            if len(frame) and spec['scope']=='TRAIN' and previous['scope']=='VALIDATION' and previous['asset']==spec['asset'] and period:
                if frame.index[0]<=pd.Timestamp(period[1]) and frame.index[-1]>=pd.Timestamp(period[0]):
                    raise ValueError('Contaminated: validation exposure overlaps proposed TRAIN')
        if spec['scope']=='VALIDATION':
            frozen=db.execute("SELECT result_json FROM durable_checkpoints WHERE scope='statistical-result' AND operation=?",(spec['frozen_train_experiment'],)).fetchone()
            source=db.execute("SELECT result_json FROM durable_checkpoints WHERE scope='statistical-input' AND operation=?",(spec['frozen_train_experiment'],)).fetchone()
            if not frozen or not source:raise ValueError('Frozen TRAIN result missing')
            frozen=json.loads(frozen[0]);source=json.loads(source[0])
            if frozen['status']!='PROMISING' or source['spec']['scope']!='TRAIN':raise ValueError('TRAIN not eligible for validation')
            immutable=('formula','horizons','directions','costs','criteria','parameters','asset','benchmark')
            if any(spec[k]!=source['spec'][k] for k in immutable):raise ValueError('Frozen hypothesis changed')
            if frame.index[0]<=pd.Timestamp(source['period'][1]):raise ValueError('Validation must follow TRAIN without overlap')
            for row in prior_inputs:
                old=json.loads(row[0])['spec']
                if old.get('frozen_train_experiment')==spec['frozen_train_experiment'] and old['dataset_sha256']!=spec['dataset_sha256']:
                    raise ValueError('Validation already consumed for this frozen hypothesis')
        existing=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',('statistical-input',key)).fetchone()
        if existing:return key
        frozen=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,'policy')).fetchone()
        encoded=json.dumps(policy,sort_keys=True)
        if frozen and frozen[0]!=encoded:raise RuntimeError('Dataset statistical policy already frozen')
        prior=db.execute('SELECT count(*) FROM durable_checkpoints WHERE scope=? AND operation LIKE ?', (scope,'trial:%')).fetchone()[0]
        if prior>=spec['criteria']['planned_hypotheses']:raise ValueError('Preregistered statistical budget exhausted')
        for operation,value in [('policy',encoded),('trial:'+key,json.dumps({'number':prior+1}))]:
            db.execute('INSERT OR IGNORE INTO durable_checkpoints VALUES(?,?,?,?)',(scope,operation,value,time.time()))
        # No pickle/code. JSON retains timezone, order, missing values and schema.
        payload={'spec':spec,'audit_config':audit_config or {},'implementation':implementation(),'frame':frame.to_json(orient='table',date_format='iso',double_precision=15),'hash':digest(frame),
                 'period':[str(frame.index[0]),str(frame.index[-1])] if len(frame) else None}
        # Exact numeric replay is a requirement; archive numeric floats as hex separately.
        payload['numeric']={c:{'dtype':str(frame[c].dtype),'values':[float(x).hex() for x in frame[c]]} for c in frame.select_dtypes(include='number')}
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',('statistical-input',key,json.dumps(payload),time.time()))
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',('statistical-state',key,json.dumps({'status':'QUEUED','progress':0,'created':time.time(),'attempts':0}),time.time()))
    return key


def resume(key, external_stop=lambda:False):
    from io import StringIO
    with exclusive_run('statistical-study',key):
        payload=get('statistical-input',key)
        if not payload:raise ValueError('Unknown study')
        if payload['implementation']!=implementation():raise RuntimeError('Study engine version differs; restore archived code')
        frame=pd.read_json(StringIO(payload['frame']),orient='table')
        for c,record in payload['numeric'].items():frame[c]=pd.Series([float.fromhex(x) for x in record['values']],index=frame.index).astype(record['dtype'])
        if digest(frame)!=payload['hash']:raise RuntimeError('Archived study dataset changed')
        saved=get('statistical-result',key)
        if saved:
            export('study-'+key,saved)
            put('statistical-state',key,{'status':'COMPLETED','progress':100})
            return saved
        state=get('statistical-state',key) or {}
        if state.get('status')=='CANCELLED':return None
        attempts=int(state.get('attempts',0))+1
        failures=int(state.get('failures',0))+int(state.get('status')=='RUNNING')
        if failures>=3:raise RuntimeError('Recovery budget exhausted; intervention required')
        started=time.time()
        state={**state,'status':'RUNNING','progress':10,'attempts':attempts,'failures':failures,'started':started}
        put('statistical-state',key,state)
        def stopped():return external_stop() or (get('statistical-state',key) or {}).get('status') in ('PAUSED','CANCELLED')
        try:
            quality=audit_cached(frame,{'costs':payload['spec']['costs'],**payload['audit_config']})
            if stopped():raise InterruptedError('Paused')
            put('statistical-state',key,{**state,'progress':30})
            if quality['status']=='FAIL':
                result={'status':'INVALID','reasons':['data_audit_failed'],'tests':[],'events':[],'contract':payload['spec']}
            else:result=study(frame,payload['spec'],stopped)
            if stopped():raise InterruptedError('Paused')
            result.update(experiment_id=key,audit_id=quality['audit_id'],started=started,completed=time.time(),scope=payload['spec']['scope'],implementation=payload['implementation'])
            put('statistical-result',key,result,True)
            export('study-'+key,result)
            put('statistical-state',key,{**state,'status':'COMPLETED','progress':100})
            return result
        except InterruptedError:
            if (get('statistical-state',key) or {}).get('status')!='CANCELLED':put('statistical-state',key,{**state,'status':'PAUSED','progress':30})
            return None
        except Exception as exc:
            put('statistical-state',key,{**state,'status':'ERROR','progress':30,'failures':failures+1,'error':type(exc).__name__+': '+str(exc)[:300]})
            raise


def control(key, action):
    if action not in ('PAUSED','CANCELLED','QUEUED'):raise ValueError('Invalid action')
    state=get('statistical-state',key)
    if not state:raise ValueError('Unknown study')
    if state['status']=='COMPLETED':return
    put('statistical-state',key,{**state,'status':action})


def run(frame, spec, audit_config=None, stop=lambda:False):
    key=register(frame,spec,audit_config)
    if stop():control(key,'PAUSED');raise InterruptedError('Campaign paused')
    result=resume(key,stop)
    if result is None:raise InterruptedError('Statistical study paused or cancelled')
    return result


def multiplicity(dataset_hash):
    records=[r for r in history('statistical-result') if r['contract']['dataset_sha256']==dataset_hash]
    tests=[{'experiment_id':r['experiment_id'],'horizon':t['horizon'],'direction':t['direction'],'p':t['p_one_sided']} for r in records for t in r['tests']]
    for t,q in zip(tests,adjusted_pvalues([t['p'] for t in tests])):t['by_q']=q
    return {'method':'BY snapshot; never retroactively promotes sequential experiments','tests':tests,'hypotheses':len(records)}
