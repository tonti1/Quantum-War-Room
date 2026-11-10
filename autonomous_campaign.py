"""V3.4: supervisor de investigación persistente (sin trading real).

- Una campaña puede lanzar misiones en serie y reanudarse tras cerrar la terminal.
- Los resultados OOS se registran como evidencia PRELIMINAR, no 'rentable'.
- El holdout final de cada misión permanece sellado mientras continúa la búsqueda.
- Al reunir tres familias diferentes con evidencia preliminar, evalúa la cartera
  bajo el simulador de fondeo APROXIMADO y continúa investigando.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

from core import BASE, REPORTS, connect, DEFAULTS, new_job, get_job, get_trials, get_preferences, update_job, load_data, resample_ohlc
from engine import FAMILIES, BASE_SPECS, backtest, monte_carlo
from research_registry import get_data_snapshot, file_sha256
from temporal_split import split_by_sessions, futures_session_dates

ACTIVE=('EN_COLA','INVESTIGANDO','EVALUANDO_CARTERA','ESPERANDO_CUOTA','PAUSANDO')


def init():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS autonomous_campaigns (
            id TEXT PRIMARY KEY, created REAL NOT NULL, updated REAL NOT NULL,
            status TEXT NOT NULL, data_path TEXT NOT NULL, model TEXT NOT NULL,
            base_config TEXT NOT NULL, settings_json TEXT NOT NULL,
            current_job_id TEXT NOT NULL DEFAULT '', cycles INTEGER NOT NULL DEFAULT 0,
            api_requests INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
            stop_requested INTEGER NOT NULL DEFAULT 0, pid INTEGER,
            portfolio_runs INTEGER NOT NULL DEFAULT 0,
            started_at REAL, finished_at REAL, heartbeat_at REAL,
            phase TEXT NOT NULL DEFAULT 'Pendiente'
        );
        CREATE TABLE IF NOT EXISTS campaign_evidence (
            campaign_id TEXT NOT NULL, candidate_key TEXT NOT NULL,
            family TEXT NOT NULL, job_id TEXT NOT NULL, attempt INTEGER NOT NULL,
            tested_utc TEXT NOT NULL, specs_json TEXT NOT NULL, training_json TEXT NOT NULL,
            wfa_json TEXT NOT NULL, score REAL NOT NULL, status TEXT NOT NULL,
            PRIMARY KEY(campaign_id,candidate_key)
        );
        CREATE TABLE IF NOT EXISTS campaign_portfolios (
            id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL,
            candidate_ids_json TEXT NOT NULL, evaluated_at REAL NOT NULL,
            metrics_json TEXT NOT NULL, outcome TEXT NOT NULL,
            UNIQUE(campaign_id,candidate_ids_json)
        );
        CREATE TABLE IF NOT EXISTS campaign_holdout_one_shot (
            campaign_id TEXT PRIMARY KEY, evaluated_at REAL NOT NULL,
            candidate_ids_json TEXT NOT NULL, results_json TEXT NOT NULL,
            verdict TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS campaign_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, campaign_id TEXT NOT NULL,
            at REAL NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL
        );
        ''')
        existing={r[1] for r in db.execute('PRAGMA table_info(autonomous_campaigns)')}
        for name,kind in [('started_at','REAL'),('finished_at','REAL'),('heartbeat_at','REAL'),('phase',"TEXT NOT NULL DEFAULT 'Pendiente'")]:
            if name not in existing:
                try:db.execute(f'ALTER TABLE autonomous_campaigns ADD COLUMN {name} {kind}')
                except sqlite3.OperationalError as exc:
                    if 'duplicate column name' not in str(exc).lower():raise
                    refreshed={r[1] for r in db.execute('PRAGMA table_info(autonomous_campaigns)')}
                    if name not in refreshed:raise


def tell(cid,kind,detail):
    with connect() as db:
        db.execute('INSERT INTO campaign_events(campaign_id,at,kind,detail) VALUES(?,?,?,?)',
                   (cid,time.time(),str(kind),str(detail)[:2000]))


def get(cid):
    init()
    with connect() as db:
        row=db.execute('SELECT * FROM autonomous_campaigns WHERE id=?',(cid,)).fetchone()
        return dict(row) if row else None


def all_campaigns(limit=30):
    init()
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT * FROM autonomous_campaigns ORDER BY created DESC LIMIT ?',(limit,))]


def evidence(cid, status=None):
    with connect() as db:
        if status:
            rows=db.execute('SELECT * FROM campaign_evidence WHERE campaign_id=? AND status=? ORDER BY score DESC',
                            (cid,status))
        else:
            rows=db.execute('SELECT * FROM campaign_evidence WHERE campaign_id=? ORDER BY tested_utc DESC',(cid,))
        return [dict(r) for r in rows]


def portfolios(cid):
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT * FROM campaign_portfolios WHERE campaign_id=? ORDER BY evaluated_at DESC',(cid,))]


def holdout_result(cid):
    with connect() as db:
        row=db.execute('SELECT * FROM campaign_holdout_one_shot WHERE campaign_id=?',(cid,)).fetchone()
    return dict(row) if row else None


def events(cid,limit=100):
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT * FROM campaign_events WHERE campaign_id=? ORDER BY id DESC LIMIT ?',(cid,limit))]


def change(cid,**kw):
    kw['updated']=time.time()
    keys=list(kw)
    with connect() as db:
        db.execute('UPDATE autonomous_campaigns SET '+','.join(k+'=?' for k in keys)+' WHERE id=?',
                   [kw[k] for k in keys]+[cid])


def request_stop(cid,cancel=False):
    state=get(cid)
    if not state:return
    change(cid,stop_requested=2 if cancel else 1,status='PAUSANDO')
    if state['current_job_id']:
        job=get_job(state['current_job_id'])
        if job and job['status'] in ('EN_COLA','EJECUTANDO','PAUSADO'):
            update_job(job['id'],stop_requested=2 if cancel else 1)


def new_campaign(data_path,base_cfg,model, *, max_cycles=500,max_requests=450,
                 batch_attempts=4, runtime_minutes=240,seed=42,gemini_per_cycle=None,python_variants_per_idea=None):
    init()
    if not Path(data_path).is_file():raise FileNotFoundError(data_path)
    if not (1<=int(max_cycles)<=50000):raise ValueError('Límite de ciclos inválido')
    if not (1<=int(max_requests)<=450):raise ValueError('Límite diario local inválido')
    if not (1<=int(batch_attempts)<=12):raise ValueError('Tamaño de lote inválido')
    if not 1<=int(gemini_per_cycle if gemini_per_cycle is not None else base_cfg.get('max_requests',1))<=100:
        raise ValueError('Límite de Gemini por ciclo inválido')
    if not 1<=int(python_variants_per_idea if python_variants_per_idea is not None else base_cfg.get('python_candidates_per_idea',2))<=12:
        raise ValueError('Variantes Python por hipótesis inválidas')
    cid='CAM-'+uuid.uuid4().hex[:12];now=time.time()
    setup={'max_cycles':int(max_cycles),'max_requests_daily':int(max_requests),
           'batch_attempts':int(batch_attempts),'runtime_minutes':int(runtime_minutes),
           'seed':int(seed),'experimental_only':True,
           'gemini_per_cycle':int(gemini_per_cycle if gemini_per_cycle is not None else min(batch_attempts,base_cfg.get('max_requests',1))),
           'python_variants_per_idea':int(python_variants_per_idea if python_variants_per_idea is not None else min(batch_attempts,base_cfg.get('python_candidates_per_idea',2))),
           'source_sha256':file_sha256(data_path)}
    with connect() as db:
        db.execute('''INSERT INTO autonomous_campaigns
        (id,created,updated,status,data_path,model,base_config,settings_json)
        VALUES(?,?,?,?,?,?,?,?)''',(cid,now,now,'EN_COLA',str(Path(data_path).resolve()),model,
                                  json.dumps(base_cfg),json.dumps(setup)))
    tell(cid,'CREADA','Campaña persistente. Se investigarán candidatas y se conservará el holdout sellado.')
    return cid


def preselected_candidates(cid):
    """Development replay only; legacy WFA labels are not independent OOS."""
    by_family={}
    rows = [r for r in evidence(cid) if r['status'] in ('REPLAY_TRAIN_FAVORABLE', 'WFA_PRELIMINAR_FAVORABLE')]
    for row in sorted(rows, key=lambda r: r['score'], reverse=True):
        family=row['family']
        if family not in by_family:by_family[family]=row
    return by_family


def oos_windows(dev,folds=3,train_sessions=180,test_sessions=45):
    """Cortes de calendario PREDETERMINADOS; no buscan periodos rentables."""
    import numpy as np
    dates=futures_session_dates(dev.index)
    uniq=np.unique(dates)
    if len(uniq)<int(train_sessions)+2*int(test_sessions):return []
    # Expanding past: 180 -> 225 -> 270, ventanas contiguas sin fuga.
    total=(len(uniq)-train_sessions)//test_sessions
    count=min(folds,total)
    offsets=list(range(total-count,total))
    windows=[]
    for offset in offsets:
        left=train_sessions+offset*test_sessions
        right=min(len(uniq),left+test_sessions)
        start=int(np.searchsorted(dates,uniq[left]))
        end=int(np.searchsorted(dates,uniq[right])) if right<len(uniq) else len(dev)
        if start>200 and end-start>200:
            windows.append((start,end))
    return windows


def qualifies(summary,cfg):
    pf=summary.get('profit_factor')
    return bool(pf is not None and float(pf)>=float(cfg.get('min_profit_factor',1.2))
                and float(summary.get('total_pnl_usd',0))>0
                and int(summary.get('trades',0))>=int(cfg.get('min_trades_per_strategy',8))
                and abs(float(summary.get('max_drawdown_pct',0)))<=float(cfg.get('max_drawdown_strategy_pct',4.0))
                and not str(summary.get('status','')).startswith('BRECHA'))


def frozen_wfa(dev,specs,family,cfg,*,windows=None,runner=backtest):
    """Replay temporal de una candidata seleccionada en desarrollo; NO es OOS."""
    windows=windows if windows is not None else oos_windows(dev)
    if len(windows)<2:return {'status':'MUESTRA_INSUFICIENTE','folds':[],'passed':False}
    adverse={**cfg,'spread_points':float(cfg['spread_points'])*2,
             'slippage_points':float(cfg['slippage_points'])*2}
    folds=[]
    for start,end in windows:
        frame=dev.iloc[start:end]
        base=runner(frame,specs,cfg,active_families=(family,))['summary']
        stressed=runner(frame,specs,adverse,active_families=(family,))['summary']
        ok=qualifies(base,cfg) and qualifies(stressed,cfg)
        folds.append({'start_utc':str(frame.index[0]),'end_utc':str(frame.index[-1]),
                      'normal':base,'stress_x2':stressed,'passed':ok})
    # Dos o tres periodos OOS: todos deben pasar para etiqueta favorable conservadora.
    passed=all(row['passed'] for row in folds)
    return {'status':'REPLAY_TRAIN_FAVORABLE' if passed else 'REPLAY_TRAIN_NO_CONFIRMADA',
            'independent_oos':False,
            'folds':folds,'passed':passed,
            'note':'La candidata fue seleccionada sobre TODO desarrollo, incluidas estas ventanas. Es replay TRAIN, no OOS ni walk-forward independiente.'}


def save_candidate(cid,job_id,attempt,family,specs,train,wfa):
    key=hashlib.sha256(json.dumps({'family':family,'spec':specs[family],
                                  'dataset_sha256':(get_data_snapshot(job_id) or {}).get('file_sha256'),
                                  'execution':json.loads(get(cid)['base_config'])},
                                sort_keys=True,default=str).encode()).hexdigest()[:20]
    # No sobreescribir una evidencia fuerte con una peor de un intento posterior.
    status=wfa['status']
    score=sum(float(f['normal'].get('total_pnl_usd',0)) for f in wfa.get('folds',[]))
    with connect() as db:
        db.execute('''INSERT INTO campaign_evidence
         (campaign_id,candidate_key,family,job_id,attempt,tested_utc,specs_json,training_json,wfa_json,score,status)
         VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(campaign_id,candidate_key)
         DO UPDATE SET tested_utc=excluded.tested_utc,
                       wfa_json=excluded.wfa_json,score=excluded.score,status=excluded.status''',
         (cid,key,family,job_id,int(attempt),time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
          json.dumps(specs),json.dumps(train),json.dumps(wfa),score,status))
    return key


def portfolio_assessment(cid,dev,candidates,cfg,*,runner=backtest):
    """Cartera 3 estrategias, mismo capital + motor de riesgo CFD proxy, sin holdout."""
    ids=[candidates[f]['candidate_key'] for f in FAMILIES]
    key=json.dumps(ids)
    with connect() as db:
        already=db.execute('SELECT 1 FROM campaign_portfolios WHERE campaign_id=? AND candidate_ids_json=?',
                           (cid,key)).fetchone()
    if already:return None
    combined={family:json.loads(candidates[family]['specs_json'])[family] for family in FAMILIES}
    # El motor requiere todas las especificaciones; ya están presentes.
    result=runner(dev,combined,cfg)['summary']
    adverse={**cfg,'spread_points':float(cfg['spread_points'])*2,
             'slippage_points':float(cfg['slippage_points'])*2}
    stress=runner(dev,combined,adverse)['summary']
    passed=qualifies(result,cfg) and qualifies(stress,cfg)
    # No 'aprobar fondeo': simulador de Zero incompleto, y prueba reutiliza desarrollo.
    status='CARTERA_EXPLORATORIA_COMPATIBLE' if passed else 'CARTERA_RECHAZADA_EN_DESARROLLO'
    payload={'normal':result,'stress_x2':stress,'passed':passed,
             'funding_profile':cfg.get('funding_profile'),
             'limitations':['El motor OHLC no reproduce ticks ni todas las reglas de FundingPips Zero.',
                            'La cartera se ajusta a partir de candidatas seleccionadas; requiere validación verdaderamente independiente.',
                            'El holdout final NO se abrió.']}
    with connect() as db:
        db.execute('INSERT INTO campaign_portfolios VALUES(?,?,?,?,?,?)',
                   (uuid.uuid4().hex[:16],cid,key,time.time(),json.dumps(payload),status))
    change(cid,portfolio_runs=get(cid)['portfolio_runs']+1)
    tell(cid,'CARTERA',f'{status} · PF {result.get("profit_factor")} · continúa la búsqueda de alternativas.')
    return payload


def inspect_completed(cid,job_id,dev,cfg):
    """Todas las variantes: solo aprobadas en TRAIN completo entran a WFA."""
    registered=0
    trials=get_trials(job_id)
    for item in trials:
        metrics=json.loads(item['metrics'])
        if metrics.get('stage_gate')!='CANDIDATO_SOLO_TRAIN' or not metrics.get('passes_screen'):
            continue
        specs=json.loads(item['specs'])
        # No usar un simple prefiltro aprobado como evidencia de TRAIN completo.
        for family in metrics.get('independent_screen',{}).get('approved',[]):
            # La estrategia individual DEBE superar TRAIN completo antes de WFA.
            base=backtest(dev,specs,cfg,active_families=(family,))['summary']
            stress_cfg={**cfg,'spread_points':float(cfg['spread_points'])*2,
                        'slippage_points':float(cfg['slippage_points'])*2}
            stress=backtest(dev,specs,stress_cfg,active_families=(family,))['summary']
            if not qualifies(base,cfg) or not qualifies(stress,cfg):continue
            wfa=frozen_wfa(dev,specs,family,cfg)
            key=save_candidate(cid,job_id,item['attempt'],family,specs,
                               {'normal':base,'stress_x2':stress},wfa)
            registered+=1
            tell(cid,'WFA',f'{family} {key}: {wfa["status"]}; reglas congeladas; holdout intacto.')
    return registered


def final_holdout_once(cid,holdout,candidates,cfg,*,runner=backtest):
    """ÚNICA apertura del bloque final, solo para la primera terna ya admisible.

    Los resultados NO vuelven al prompt de Gemini ni sirven para modificar la
    misma terna. Si falla, se requiere un nuevo periodo futuro para otro final.
    """
    previous=holdout_result(cid)
    if previous:return None
    if len(holdout)<200:return None
    ids=[candidates[f]['candidate_key'] for f in FAMILIES]
    from holdout_guard import claim
    if not claim(cid, holdout, ids):
        tell(cid,'HOLDOUT_BLOQUEADO','Periodo final ya reservado/evaluado. Se requieren datos futuros independientes.')
        return None
    # Sellar ANTES de abrir el holdout; un corte de energía no debe reabrirlo.
    with connect() as db:
        db.execute('INSERT INTO campaign_holdout_one_shot VALUES(?,?,?,?,?)',
                   (cid,time.time(),json.dumps(ids),'{}','INICIADO_NO_REUTILIZAR'))
    combo={family:json.loads(candidates[family]['specs_json'])[family] for family in FAMILIES}
    adverse={**cfg,'spread_points':float(cfg['spread_points'])*2,
             'slippage_points':float(cfg['slippage_points'])*2}
    individual={}
    for family in FAMILIES:
        b=runner(holdout,combo,cfg,active_families=(family,))['summary']
        x2=runner(holdout,combo,adverse,active_families=(family,))['summary']
        individual[family]={'normal':b,'stress_x2':x2,
                            'passed':qualifies(b,cfg) and qualifies(x2,cfg)}
    all_pass=all(x['passed'] for x in individual.values())
    # Condición solicitada: el combinado final solo se evalúa si las TRES
    # versiones congeladas pasan primero su evaluación final individual.
    portfolio=None
    if all_pass:
        b=runner(holdout,combo,cfg)['summary']
        x2=runner(holdout,combo,adverse)['summary']
        portfolio={'normal':b,'stress_x2':x2,
                   'passed':qualifies(b,cfg) and qualifies(x2,cfg)}
    verdict=('CARTERA_FINAL_PROXY_FAVORABLE_NO_CERTIFICADA' if portfolio and portfolio['passed']
             else 'HOLDOUT_FINAL_NO_SUPERADO')
    payload={'individual':individual,'portfolio':portfolio,'holdout_used_once':True,
             'warning':'Resultados cerrados. No alimentar al generador de nuevas hipótesis ni reutilizar este holdout.',
             'rules':'FundingPips Zero es SOLO proxy de barras OHLC; falta implementación completa de reglas/ticks.'}
    with connect() as db:
        db.execute('UPDATE campaign_holdout_one_shot SET results_json=?,verdict=? WHERE campaign_id=?',
                   (json.dumps(payload),verdict,cid))
    tell(cid,'HOLDOUT_FINAL',f'{verdict}. No se abrirá otra vez. Continúa la investigación sobre datos de desarrollo.')
    return payload


def save_campaign_report(cid):
    """Bitácora permanente de campaña; no revela claves ni simula conversaciones Gemini."""
    from research_reports import export_obsidian
    state=get(cid)
    selected=preselected_candidates(cid)
    all_rows=evidence(cid)
    rows=['# Investigación autónoma — '+cid,'',
          '> Replay sobre datos ya utilizados para seleccionar parámetros. NO es WFA independiente ni evidencia OOS.','',
          f"- Estado: **{state['status']}**",
          f"- Ciclos guardados: **{state['cycles']}**",
          f"- Candidatas preliminares, máximo una por familia: **{len(selected)}/3**",
          f"- Comparaciones de cartera: **{state['portfolio_runs']}**",'',
          '## Candidatas de desarrollo','',
          '| Familia | Identificador | PnL replay TRAIN |','|---|---|---:|']
    for family,row in selected.items():
        rows.append(f"| {family} | {row['candidate_key']} | {row['score']:.2f} |")
    rows.extend(['','## Registro de hipótesis y descartes','',
                 '| Familia | Versión | Estado |','|---|---|---|'])
    for item in all_rows[:100]:
        rows.append(f"| {item['family']} | {item['candidate_key']} | {item['status']} |")
    final=holdout_result(cid)
    rows.extend(['','## Holdout de una sola apertura','',
                 'No ejecutado' if final is None else final['verdict']])
    rows.extend(['','## Cartera (proxy parcial de fondeo)','',
                 'Los resultados de cartera NO incorporan todos los requisitos FundingPips, ticks Bid/Ask ni payouts.'])
    for item in portfolios(cid)[:20]:
        rows.append(f"- {item['outcome']} — {item['candidate_ids_json']}")
    REPORTS.mkdir(parents=True,exist_ok=True)
    path=REPORTS/f'{cid}_resumen.md'
    path.write_text('\n'.join(rows)+'\n',encoding='utf-8')
    try:export_obsidian([path],cid)
    except OSError:pass
    return path


def run(cid):
    from lab_runtime import exclusive_run
    from threading import Event, Thread
    with exclusive_run('campaign', cid):
        done = Event()
        previous = os.environ.get('QWR_GEMINI_DAILY_LIMIT')
        previous_deadline = os.environ.get('QWR_CAMPAIGN_DEADLINE')
        def heartbeat():
            while not done.wait(5):
                try:
                    change(cid, heartbeat_at=time.time())
                except sqlite3.Error:
                    # A busy DB must not kill the research process; next tick retries.
                    continue
        ticker = Thread(target=heartbeat, daemon=True)
        ticker.start()
        try:
            return _run(cid)
        finally:
            done.set()
            ticker.join(timeout=35)
            if previous_deadline is None:
                os.environ.pop('QWR_CAMPAIGN_DEADLINE', None)
            else:
                os.environ['QWR_CAMPAIGN_DEADLINE'] = previous_deadline
            if previous is None:
                os.environ.pop('QWR_GEMINI_DAILY_LIMIT', None)
            else:
                os.environ['QWR_GEMINI_DAILY_LIMIT'] = previous


def _run(cid):
    """Worker secuencial con checkpoint por ciclo. Se puede reanudar desde interfaz."""
    from worker import run as run_job
    state=get(cid)
    if not state:raise ValueError('Campaña inexistente')
    cfg=json.loads(state['base_config']);settings=json.loads(state['settings_json'])
    if cfg.get('v4_pipeline'):
        from discovery_v4 import run as run_job
    os.environ['QWR_GEMINI_DAILY_LIMIT']=str(settings['max_requests_daily'])
    deadline=time.monotonic()+int(settings['runtime_minutes'])*60
    os.environ['QWR_CAMPAIGN_DEADLINE']=str(deadline)
    # Never allow a second supervisor for the same active campaign.
    if state['status']=='CANCELADA' or int(state['stop_requested']) == 2:
        change(cid,status='CANCELADA',finished_at=time.time(),phase='Cancelada')
        return
    started=state.get('started_at') or time.time()
    change(cid,status='INVESTIGANDO',pid=os.getpid(),stop_requested=0,error='',
           started_at=started,finished_at=None,heartbeat_at=time.time(),phase='Preparando ciclo')
    tell(cid,'REANUDADA','Supervisor activo. La búsqueda no termina al encontrar tres candidatas.')
    try:
        while True:
            change(cid,heartbeat_at=time.time())
            state=get(cid)
            if int(state['stop_requested']):
                status='CANCELADA' if int(state['stop_requested'])==2 else 'PAUSADA'
                change(cid,status=status,finished_at=time.time(),phase='Detenida')
                tell(cid,status,'Checkpoint conservado y trabajador detenido.')
                return
            if int(state['cycles'])>=int(settings['max_cycles']):
                change(cid,status='PAUSADA',finished_at=time.time(),phase='Presupuesto de ciclos agotado',error='Límite de ciclos alcanzado. Se puede ampliar al crear otra campaña.')
                tell(cid,'LIMITE','Investigación acotada: límite configurado alcanzado.')
                return
            if cfg.get('scientific_v41') and int(state['cycles'])*int(settings['batch_attempts'])>=int(cfg.get('scientific_max_hypotheses',20)):
                change(cid,status='PAUSADA',phase='Presupuesto científico agotado',finished_at=time.time())
                tell(cid,'LIMITE','Se agotó el número prerregistrado de hipótesis; no ampliar tras observar OOS.')
                return
            if time.monotonic()>=deadline:
                change(cid,status='PAUSADA',finished_at=time.time(),phase='Límite de duración',error='Límite temporal alcanzado; reanuda para seguir buscando.')
                tell(cid,'LIMITE','Pausa por duración máxima; progreso guardado.')
                return
            if file_sha256(state['data_path'])!=settings['source_sha256']:
                change(cid,status='PAUSADA',finished_at=time.time(),phase='Dataset alterado',error='El archivo histórico cambió desde que se creó la campaña. Reimporta y crea una campaña nueva.')
                tell(cid,'DATASET','Cambio SHA256 detectado: detenido para evitar mezclar experimentos.')
                return
            # Reanudar MISIÓN parcial si ya existía y no terminó.
            job_id=state['current_job_id']
            j=get_job(job_id) if job_id else None
            if j and j['status'] in ('CANCELADO',):
                change(cid,status='CANCELADA');return
            if not j:
                batch_cfg={**cfg,'max_attempts':int(settings['batch_attempts']),
                           'python_candidates_per_idea':int(settings.get('python_variants_per_idea',
                                                            cfg.get('python_candidates_per_idea',2))),
                           # Requests include bounded retryable provider rejections;
                           # a one-hypothesis batch may need more than one send.
                           'max_requests':int(settings.get('gemini_per_cycle',cfg.get('max_requests',1))),
                           'research_mode':'fixed',
                           'campaign_defer_wfa':True,'campaign_formula_explore':True,
                           'campaign_iteration':int(state['cycles']),
                           'seed':int(settings['seed'])+int(state['cycles'])*993}
                job_id=new_job(state['data_path'],batch_cfg,state['model'],campaign_id=cid)
                change(cid,current_job_id=job_id,phase='Hipótesis y backtests',heartbeat_at=time.time())
                j=get_job(job_id)
                tell(cid,'CICLO',f'Ciclo {int(state["cycles"])+1}, misión {job_id}.')
            if j['status']!='COMPLETADO':
                try:
                    run_job(job_id)
                except Exception as exc:
                    # Only a known local lock failure is automatically recoverable.
                    # Unknown network outcomes and integrity errors remain fail-closed.
                    if isinstance(exc,sqlite3.OperationalError) and any(
                            text in str(exc).lower() for text in ('database is locked','database is busy')):
                        from campaign_checkpoints import claim_recovery
                        if claim_recovery(cid,job_id,limit=2):
                            tell(cid,'RECUPERACION','Bloqueo SQLite: checkpoint conservado; reintento acotado de la misma misión.')
                            time.sleep(1)
                            continue
                    change(cid,status='PAUSADA',error=f'Misión {job_id}: {exc}'[:1000])
                    tell(cid,'ERROR',f'Misión {job_id}: {exc}')
                    return
            j=get_job(job_id)
            if j['status'] in ('PAUSADO','CANCELADO','ERROR'):
                # No pasar a otra misión ni reiniciar cuota silenciosamente.
                change(cid,status='CANCELADA' if j['status']=='CANCELADO' else 'PAUSADA',
                       finished_at=time.time(),phase='Pausada por misión',error=j.get('error','')[:1000])
                tell(cid,'PAUSA','El trabajador requiere intervención o reanudación (cuota/error/cancelación).')
                return
            if j['status']!='COMPLETADO':
                change(cid,status='PAUSADA',error='La misión no terminó correctamente.')
                return
            current= get(cid)
            change(cid,phase='Inspeccionando resultados',heartbeat_at=time.time())
            # Para minimizar RAM: la fuente se carga solo después de finalizar cada lote.
            frame=load_data(current['data_path'])
            tf=int(cfg.get('data_timeframe_minutes',0))
            if tf:frame=resample_ohlc(frame,tf)
            pivot,_=split_by_sessions(frame,.80)
            dev=frame.iloc[:pivot]
            from lab_runtime import job_context
            with job_context(job_id):
                # V4 persists its own frozen-forward lifecycle and Vault evidence.
                # The legacy replay inspector would reuse selection data as WFA.
                registered=0 if cfg.get('v4_pipeline') else inspect_completed(cid,job_id,dev,cfg)
            tell(cid,'CHECKPOINT',f'Ciclo {int(current["cycles"])+1} guardado; candidatas evaluadas {registered}.')
            selected=preselected_candidates(cid)
            if all(f in selected for f in FAMILIES):
                # These are TRAIN replays, not three independent OOS approvals.
                # Discovery must not consume the final holdout or select a portfolio.
                tell(cid,'VALIDACION_PENDIENTE',
                     'Tres candidatas TRAIN: falta evidencia independiente. No se combina cartera ni se abre holdout durante descubrimiento.')
            # Commit only AFTER all scientific outputs have been persisted.
            # A crash before this transaction resumes the same completed mission.
            from campaign_checkpoints import finish_cycle
            finish_cycle(cid,job_id)
            if cfg.get('scientific_v42'):
                from strategy_independence import record_campaign_report
                diversity=record_campaign_report(cid)
                tell(cid,'DIVERSIDAD',f"Terna exploratoria admisible: {diversity['eligible']}. No se abre holdout ni se ejecuta cartera.")
            save_campaign_report(cid)
            # El supervisor NO termina tras 3 estrategias, aunque la cartera pase proxy.
    except Exception as exc:
        change(cid,status='PAUSADA',finished_at=time.time(),phase='ERROR',error=str(exc)[:1000])
        tell(cid,'ERROR',str(exc))
        raise


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('campaign_id')
    args=ap.parse_args()
    run(args.campaign_id)
