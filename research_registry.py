"""Registro persistente de pruebas, linaje del dataset y candidatas cuantitativas.

Todas las fechas de ejecución son UTC. Todos los rangos históricos se guardan
por separado de esas fechas. Los registros nunca implican rentabilidad futura.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json
import os
import time
import uuid


def iso_utc(timestamp=None):
    if timestamp is None:
        timestamp=time.time()
    return datetime.fromtimestamp(float(timestamp),timezone.utc).isoformat(timespec='milliseconds')


def _db():
    from core import connect
    return connect()


_SCHEMA_READY=set()


def init_registry():
    # Un CREATE IF NOT EXISTS por proceso y DB; miles de backtests no repetirán DDL.
    from core import DB
    key=str(DB.resolve())
    if key in _SCHEMA_READY:return
    with _db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS job_data_snapshots (
            job_id TEXT PRIMARY KEY, source_path TEXT NOT NULL, source_name TEXT NOT NULL,
            file_sha256 TEXT NOT NULL, bytes INTEGER NOT NULL,
            analyzed_at_utc TEXT NOT NULL,
            start_utc TEXT, end_utc TEXT, bars INTEGER NOT NULL,
            timeframe_minutes REAL, all_sessions INTEGER, dev_sessions INTEGER,
            holdout_sessions INTEGER, dev_start_utc TEXT, dev_end_utc TEXT,
            holdout_start_utc TEXT, holdout_end_utc TEXT,
            year_sessions_json TEXT NOT NULL, metadata_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS test_executions (
            execution_id TEXT PRIMARY KEY, job_id TEXT NOT NULL,
            attempt INTEGER, test_type TEXT NOT NULL, stage TEXT NOT NULL,
            families_json TEXT NOT NULL, start_utc TEXT NOT NULL,
            end_utc TEXT, duration_seconds REAL, status TEXT NOT NULL,
            historical_start_utc TEXT, historical_end_utc TEXT,
            rows INTEGER, result_json TEXT NOT NULL DEFAULT '{}', error TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS ix_test_executions_job ON test_executions(job_id,start_utc);
        CREATE TABLE IF NOT EXISTS strategy_candidates (
            candidate_id TEXT PRIMARY KEY, identity_sha256 TEXT UNIQUE NOT NULL,
            family TEXT NOT NULL, specs_json TEXT NOT NULL,
            data_sha256 TEXT NOT NULL, data_name TEXT NOT NULL,
            config_json TEXT NOT NULL, initial_job_id TEXT NOT NULL,
            first_seen_utc TEXT NOT NULL, last_seen_utc TEXT NOT NULL,
            status TEXT NOT NULL, training_json TEXT NOT NULL,
            holdout_json TEXT NOT NULL DEFAULT '{}', wfa_json TEXT NOT NULL DEFAULT '{}',
            last_attempt INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_strategy_candidates_data ON strategy_candidates(data_sha256,family,status);
        CREATE TABLE IF NOT EXISTS candidate_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, candidate_id TEXT NOT NULL,
            job_id TEXT NOT NULL, attempt INTEGER NOT NULL,
            assessed_utc TEXT NOT NULL, scope TEXT NOT NULL, passed INTEGER NOT NULL,
            metrics_json TEXT NOT NULL,
            UNIQUE(candidate_id,job_id,attempt,scope)
        );
        CREATE TABLE IF NOT EXISTS portfolio_comparisons (
            comparison_id TEXT PRIMARY KEY, created_utc TEXT NOT NULL,
            finished_utc TEXT NOT NULL, duration_seconds REAL NOT NULL,
            candidate_ids_json TEXT NOT NULL, data_sha256 TEXT NOT NULL,
            start_history_utc TEXT NOT NULL, end_history_utc TEXT NOT NULL,
            metrics_json TEXT NOT NULL, status TEXT NOT NULL,
            error TEXT NOT NULL DEFAULT ''
        );
        ''')
    _SCHEMA_READY.add(key)


def file_sha256(path):
    digest=sha256()
    with open(path,'rb') as fd:
        for chunk in iter(lambda:fd.read(2**20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_data_snapshot(job_id,source_path,frame,pivot,meta,frame_minutes):
    """Se escribe sobre el DATASET REAL usado, después de normalizar/remuestrear."""
    from validation_plan import describe_coverage
    init_registry()
    f=Path(source_path)
    info=describe_coverage(frame)
    stamp=iso_utc()
    values={
        'job_id':job_id,'source_path':str(f.resolve()),'source_name':f.name,
        'file_sha256':file_sha256(f),'bytes':f.stat().st_size,
        'analyzed_at_utc':stamp,'start_utc':str(frame.index.min()),
        'end_utc':str(frame.index.max()),'bars':len(frame),
        'timeframe_minutes':float(frame_minutes),'all_sessions':info['sessions'],
        'dev_sessions':int(meta['dev_sessions']),'holdout_sessions':int(meta['holdout_sessions']),
        'dev_start_utc':str(frame.index[0]),'dev_end_utc':str(frame.index[pivot-1]),
        'holdout_start_utc':str(frame.index[pivot]),'holdout_end_utc':str(frame.index[-1]),
        'year_sessions_json':json.dumps(info['years']),
        'metadata_json':json.dumps(meta),
    }
    with _db() as c:
        cols=list(values)
        c.execute(f'INSERT OR REPLACE INTO job_data_snapshots ({",".join(cols)}) VALUES ({",".join("?" for _ in cols)})',
                  [values[k] for k in cols])
    return values


def get_data_snapshot(job_id):
    init_registry()
    with _db() as c:
        row=c.execute('SELECT * FROM job_data_snapshots WHERE job_id=?',(job_id,)).fetchone()
        return dict(row) if row else None


def _historical_bounds(frame):
    if frame is None or len(frame)==0:
        return None,None,None
    return str(frame.index.min()),str(frame.index.max()),len(frame)


def begin_execution(job_id,test_type,stage,families=(),frame=None,attempt=None):
    init_registry()
    test_id=uuid.uuid4().hex[:20]
    hist_start,hist_end,rows=_historical_bounds(frame)
    if attempt is None:
        raw=os.environ.get('QWR_CURRENT_ATTEMPT','')
        attempt=int(raw) if raw.isdigit() else None
    start=time.time()
    with _db() as c:
        c.execute('''INSERT INTO test_executions
            (execution_id,job_id,attempt,test_type,stage,families_json,start_utc,status,
             historical_start_utc,historical_end_utc,rows,result_json)
             VALUES (?,?,?,?,?,?,?,'EJECUTANDO',?,?,?,'{}')''',
            (test_id,job_id,attempt,str(test_type),str(stage),json.dumps(list(families)),
             iso_utc(start),hist_start,hist_end,rows))
    return test_id,start


def finish_execution(test_id,start,status='OK',result=None,error=''):
    end=time.time()
    with _db() as c:
        c.execute('''UPDATE test_executions SET end_utc=?,duration_seconds=?,status=?,
                     result_json=?,error=? WHERE execution_id=?''',
                  (iso_utc(end),max(0,end-start),str(status),json.dumps(result or {},default=str),
                   str(error)[:1500],test_id))


@contextmanager
def tracked_phase(job_id,test_type,stage,frame=None,families=(),attempt=None):
    """Se registra incluso si la prueba termina con excepción."""
    if not job_id:
        yield None
        return
    ref,start=begin_execution(job_id,test_type,stage,families,frame,attempt)
    try:
        yield ref
    except BaseException as exc:
        finish_execution(ref,start,'ERROR',error=str(exc))
        raise
    else:
        finish_execution(ref,start,'OK')


def get_test_executions(job_id,limit=250):
    init_registry()
    with _db() as c:
        return [dict(x) for x in c.execute(
            'SELECT * FROM test_executions WHERE job_id=? ORDER BY start_utc DESC LIMIT ?',
            (job_id,int(limit)))]


def record_test_backtest(job_id,frame,active_families,started,ended,summary=None,error=None):
    """Función simple para registrar un backtest como unidad de trabajo independiente."""
    if not job_id:return
    init_registry()
    stage=os.environ.get('QWR_BACKTEST_STAGE','Backtest Python')
    raw=os.environ.get('QWR_CURRENT_ATTEMPT','')
    attempt=int(raw) if raw.isdigit() else None
    historical_start,historical_end,rows=_historical_bounds(frame)
    result={k:summary.get(k) for k in ('total_pnl_usd','trades','profit_factor',
                                      'max_drawdown_pct','status') if summary and k in summary}
    status='ERROR' if error else 'OK'
    with _db() as c:
        c.execute('''INSERT INTO test_executions
            (execution_id,job_id,attempt,test_type,stage,families_json,start_utc,end_utc,
            duration_seconds,status,historical_start_utc,historical_end_utc,rows,result_json,error)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(
            uuid.uuid4().hex[:20],job_id,attempt,'BACKTEST',stage,
            json.dumps(list(active_families)),iso_utc(started),iso_utc(ended),
            max(0,ended-started),status,historical_start,historical_end,rows,
            json.dumps(result,default=str),str(error or '')[:1500]))


def _candidate_hash(family,spec,data_sha256,config):
    # La misma señal con otro valor/punto, spread o riesgo NO es la misma versión.
    risk_keys=('initial_balance','funding_profile','daily_loss_pct','max_loss_pct',
               'risk_per_trade_usd','max_open_risk_usd','spread_points','slippage_points',
               'point_value_per_lot','lot_step','max_lots','hold_bars','hold_minutes',
               'data_timeframe_minutes','execution_mode','synthetic_reference',
               'spread_volatility_sensitivity','spread_open_multiplier',
               'commission_roundtrip_usd_per_lot')
    payload=json.dumps({'family':family,'spec':spec,'data_sha256':data_sha256,
                        'execution_config':{k:config.get(k) for k in risk_keys}},
                       sort_keys=True,separators=(',',':'),default=str)
    return sha256(payload.encode('utf8')).hexdigest()


def upsert_candidate(job_id,attempt,family,spec,assessment,config,source_label=''):
    """Registro de desarrollo; nunca promueve un candidato a VALIDADO automáticamente."""
    snap=get_data_snapshot(job_id)
    if not snap:return None
    key=_candidate_hash(family,spec,snap['file_sha256'],config)
    cid='QWR-'+key[:14]
    now=iso_utc()
    eligible=bool(assessment.get('approved_train'))
    status='PROMETEDORA_TRAIN' if eligible else 'RECHAZADA_TRAIN'
    evidence={
        'scope':'TRAIN_PREFILTER_NO_OOS','approved_train':eligible,
        'reasons':assessment.get('reasons',[]),'base':assessment.get('base',{}),
        'stress':assessment.get('stress',{}),'source':source_label,
        'hypothesis':assessment.get('hypothesis',{}),
        'regime_windows':assessment.get('windows',[]),
        'risk_multiplier':assessment.get('risk_multiplier',1.0),
        'risk_candidates':assessment.get('risk_candidates',[]),
        'failure_class':assessment.get('failure_class','NO_CLASIFICADA'),
        'statistical_validation':assessment.get('statistical_validation'),
    }
    # No se reescribe la historia de una estrategia ni se reduce su estado OOS.
    with _db() as c:
        row=c.execute('SELECT candidate_id,status FROM strategy_candidates WHERE identity_sha256=?',(key,)).fetchone()
        if row:
            cid=row['candidate_id']
            new_status=row['status'] if row['status'] in ('OOS_FAVORABLE_NO_CERTIFICADA', 'OOS_RECHAZADA') else status
            c.execute('UPDATE strategy_candidates SET last_seen_utc=?,last_attempt=?,status=?,training_json=? WHERE candidate_id=?',
                      (now,int(attempt),new_status,json.dumps(evidence,default=str),cid))
        else:
            c.execute('''INSERT INTO strategy_candidates
                (candidate_id,identity_sha256,family,specs_json,data_sha256,data_name,config_json,
                 initial_job_id,first_seen_utc,last_seen_utc,status,training_json,last_attempt)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (cid,key,family,json.dumps(spec,default=str),snap['file_sha256'],
                 snap['source_name'],json.dumps(config,default=str),job_id,now,now,status,
                 json.dumps(evidence,default=str),int(attempt)))
        c.execute('''INSERT OR IGNORE INTO candidate_observations
            (candidate_id,job_id,attempt,assessed_utc,scope,passed,metrics_json)
            VALUES(?,?,?,?,?,?,?)''',
            (cid,job_id,int(attempt),now,'TRAIN_PREFILTER',int(eligible),json.dumps(evidence,default=str)))
    return cid


def attach_oos_evidence(job_id,attempt,family,spec,holdout,wfa):
    snap=get_data_snapshot(job_id)
    if not snap:return None
    from core import get_job
    job=get_job(job_id)
    config=json.loads(job['config'])
    cid='QWR-'+_candidate_hash(family,spec,snap['file_sha256'],config)[:14]
    # El holdout debe tener suficiente número de operaciones y superar PF/PnL/estado.
    # Igual si cumple, sigue SIN CERTIFICACIÓN comercial ni reglas de fondeo completas.
    min_trades=int(config.get('min_trades_per_strategy',8))
    target=float(config.get('min_profit_factor',1.20))
    own=holdout or {}
    # Aquí solo se reciben resultados AISLADOS de la familia (nunca by_strategy de cartera).
    qualifies=bool(own and int(own.get('trades',0))>=min_trades and
                   own.get('profit_factor') is not None and
                   float(own['profit_factor'])>=target and
                   float(own.get('total_pnl_usd',0))>0 and
                   not str(own.get('status','')).startswith('BRECHA'))
    verdict='OOS_FAVORABLE_NO_CERTIFICADA' if qualifies else 'OOS_RECHAZADA'
    with _db() as c:
        row=c.execute('SELECT candidate_id FROM strategy_candidates WHERE candidate_id=?',(cid,)).fetchone()
        if not row:return None
        c.execute('UPDATE strategy_candidates SET status=?,holdout_json=?,wfa_json=?,last_seen_utc=? WHERE candidate_id=?',
                  (verdict,json.dumps(own,default=str),json.dumps(wfa or {},default=str),iso_utc(),cid))
        c.execute('''INSERT OR IGNORE INTO candidate_observations
            (candidate_id,job_id,attempt,assessed_utc,scope,passed,metrics_json)
            VALUES(?,?,?,?,?,?,?)''',
                  (cid,job_id,int(attempt),iso_utc(),'HOLDOUT_ISOLATED',int(qualifies),json.dumps(own,default=str)))
    return cid


def record_v4_forward(cid,job_id,attempt,verdict):
    """Separate frozen-forward evidence; never populate final holdout fields."""
    if not cid:raise ValueError('Missing V4 Vault candidate')
    with _db() as db:
        db.execute('BEGIN IMMEDIATE')
        existing=db.execute("SELECT metrics_json FROM candidate_observations WHERE candidate_id=? AND job_id=? AND attempt=? AND scope='V4_FROZEN_FORWARD'",
                            (cid,job_id,int(attempt))).fetchone()
        payload=json.dumps(verdict,sort_keys=True,default=str)
        if existing:
            if existing[0]!=payload:raise ValueError('Conflicting V4 forward evidence')
            return
        db.execute('UPDATE strategy_candidates SET status=?,wfa_json=?,last_seen_utc=? WHERE candidate_id=?',
                   (verdict['state'],payload,iso_utc(),cid))
        db.execute('INSERT INTO candidate_observations (candidate_id,job_id,attempt,assessed_utc,scope,passed,metrics_json) VALUES(?,?,?,?,?,?,?)',
                   (cid,job_id,int(attempt),iso_utc(),'V4_FROZEN_FORWARD',int(verdict['state']=='OOS_FAVORABLE_NO_CERTIFICADA'),payload))


def get_candidates(status=None,limit=300):
    init_registry()
    with _db() as c:
        if status:
            result=c.execute('SELECT * FROM strategy_candidates WHERE status=? ORDER BY last_seen_utc DESC LIMIT ?',
                             (status,int(limit)))
        else:
            result=c.execute('SELECT * FROM strategy_candidates ORDER BY last_seen_utc DESC LIMIT ?',
                             (int(limit),))
        return [dict(x) for x in result]


def get_candidate(cid):
    init_registry()
    with _db() as c:
        row=c.execute('SELECT * FROM strategy_candidates WHERE candidate_id=?',(cid,)).fetchone()
        return dict(row) if row else None


def get_comparisons(limit=60):
    init_registry()
    with _db() as c:
        return [dict(x) for x in c.execute('SELECT * FROM portfolio_comparisons ORDER BY created_utc DESC LIMIT ?',
                                           (int(limit),))]


def check_compatible_candidates(candidates):
    if len(candidates) not in (2,3):raise ValueError('Selecciona 2 o 3 candidatas.')
    if len({x['candidate_id'] for x in candidates})!=len(candidates):
        raise ValueError('No puedes seleccionar la misma candidata dos veces.')
    if len({x['family'] for x in candidates})!=len(candidates):
        raise ValueError('Selecciona familias distintas; el motor admite solo una por familia.')
    if len({x['data_sha256'] for x in candidates})!=1:
        raise ValueError('Las candidatas deben usar EXACTAMENTE el mismo dataset original.')
    relevant=('initial_balance','funding_profile','daily_loss_pct','max_loss_pct',
              'risk_per_trade_usd','max_open_risk_usd','spread_points','slippage_points',
              'point_value_per_lot','lot_step','max_lots','hold_bars','hold_minutes',
              'data_timeframe_minutes','execution_mode','synthetic_reference',
               'spread_volatility_sensitivity','spread_open_multiplier',
               'commission_roundtrip_usd_per_lot')
    parsed=[json.loads(x['config_json']) for x in candidates]
    if any(tuple(cfg.get(k) for k in relevant)!=tuple(parsed[0].get(k) for k in relevant) for cfg in parsed[1:]):
        raise ValueError('Candidatas con diferentes supuestos de riesgo, costos o temporalidad; no se pueden comparar juntas.')
    return parsed[0]


def compare_portfolio(candidate_ids):
    """Backtest en DESARROLLO de 2/3 familias ya guardadas. NO optimiza/OOS."""
    from core import get_job,load_data,resample_ohlc
    from temporal_split import split_by_sessions
    from engine import BASE_SPECS,backtest
    ids=list(dict.fromkeys(candidate_ids))
    candidates=[get_candidate(cid) for cid in ids]
    if any(c is None for c in candidates):raise ValueError('Candidata desconocida.')
    cfg=check_compatible_candidates(candidates)
    first_job=get_job(candidates[0]['initial_job_id'])
    if not first_job:raise ValueError('No se encontró misión original de la candidata.')
    source=Path(first_job['data_path'])
    if not source.is_file() or file_sha256(source)!=candidates[0]['data_sha256']:
        raise ValueError('El dataset original no está disponible o cambió. No se calculará una curva engañosa.')
    started=time.time()
    original=os.environ.pop('QWR_ACTIVE_JOB_ID',None) # no atribuir comparación a misión histórica
    try:
        df=load_data(source)
        minutes=int(cfg.get('data_timeframe_minutes',0))
        if minutes:df=resample_ohlc(df,minutes)
        pivot,_=split_by_sessions(df,.80)
        dev=df.iloc[:pivot]
        generic=all(c['family'].startswith('STR-') for c in candidates)
        if not generic and any(c['family'].startswith('STR-') for c in candidates):
            raise ValueError('Mixed legacy/generic portfolio requires an explicit signal adapter')
        specs={} if generic else {k:dict(v) for k,v in BASE_SPECS.items()}
        for c in candidates:specs[c['family']]=json.loads(c['specs_json'])
        res=backtest(dev,specs,cfg,active_families=tuple(c['family'] for c in candidates))
        summary=res['summary']
        end=time.time()
        result={'comparison_id':uuid.uuid4().hex[:12],'created_utc':iso_utc(started),
                'finished_utc':iso_utc(end),'duration_seconds':end-started,
                'candidate_ids_json':json.dumps(ids),'data_sha256':candidates[0]['data_sha256'],
                'start_history_utc':str(dev.index.min()),'end_history_utc':str(dev.index.max()),
                'metrics_json':json.dumps(summary,default=str),'status':'DIAGNOSTICO_TRAIN',
                'error':''}
        with _db() as con:
            cols=list(result)
            con.execute(f'INSERT INTO portfolio_comparisons({",".join(cols)}) VALUES({",".join("?" for _ in cols)})',
                        [result[k] for k in cols])
        return result
    finally:
        if original is not None:os.environ['QWR_ACTIVE_JOB_ID']=original


def export_test_timeline(job_id,report_dir):
    """Markdown para Obsidian: timestamps reales, ventanas evaluadas y resultados."""
    from datetime import datetime
    records=list(reversed(get_test_executions(job_id,limit=100000)))
    target=Path(report_dir)/f'{job_id}_cronologia_pruebas.md'
    contents=[f'# Cronología de pruebas — {job_id}','',
        '> Fechas de ejecución en UTC. Periodo histórico evaluado es distinto de la fecha de ejecución.',
        '',f'**Total de pruebas registradas:** {len(records)}','',
        '| Tipo / etapa | Familias | Inicio real (UTC) | Fin real (UTC) | Segundos | Histórico inicio | Histórico fin | Estado |',
        '|:--|:--|:--|:--|--:|:--|:--|:--|']
    for r in records:
        families=', '.join(json.loads(r['families_json'])) or 'Todas'
        clean=lambda x:str(x or '—').replace('|','/').replace('\n',' ')
        contents.append('| '+' | '.join([
            clean(r['test_type']+' / '+r['stage']),clean(families),clean(r['start_utc']),
            clean(r['end_utc']),f"{r['duration_seconds']:.3f}" if r['duration_seconds'] is not None else '—',
            clean(r['historical_start_utc']),clean(r['historical_end_utc']),clean(r['status'])])+' |')
    target.write_text('\n'.join(contents)+'\n',encoding='utf8')
    return target
