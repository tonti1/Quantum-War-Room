"""Persisted V4 lifecycle and frozen forward validation; no final holdout access."""
import json
import time
import os
import numpy as np
import pandas as pd
import core
from temporal_split import split_by_sessions, futures_session_dates

ALLOWED={None:{'HIPOTESIS'},'HIPOTESIS':{'TRAIN','RECHAZADA_FORMULA'},
         'TRAIN':{'CANDIDATA','RECHAZADA_TRAIN'},'CANDIDATA':{'WALK_FORWARD'},
         'WALK_FORWARD':{'OOS_FAVORABLE_NO_CERTIFICADA','OOS_RECHAZADA','SIN_MUESTRA'},
         'OOS_FAVORABLE_NO_CERTIFICADA':{'VAULT'},'OOS_RECHAZADA':{'VAULT'},
         'SIN_MUESTRA':{'VAULT'},'RECHAZADA_TRAIN':{'VAULT'}}


def transition(job,attempt,state,detail=None):
    scope=f'v4-state:{job}:{attempt}'
    with core.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute('SELECT operation FROM durable_checkpoints WHERE scope=? ORDER BY created,rowid', (scope,)).fetchall()
        states=[r[0] for r in rows]
        if state in states:return
        previous=states[-1] if states else None
        if state not in ALLOWED.get(previous,set()):raise ValueError(f'Invalid V4 transition {previous} -> {state}')
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',
                   (scope,state,json.dumps(detail or {},default=str),time.time()))
    core.update_job(job,stage=f'V4 {attempt}: {state}')


def partition(frame):
    """Dates only, fixed before hypotheses: 80% development, 60% of it TRAIN."""
    end,meta=split_by_sessions(frame)
    dev=frame.iloc[:end]
    boundary,_=split_by_sessions(dev,.60)
    remaining=dev.iloc[boundary:]
    middle,_=split_by_sessions(remaining,.50)
    windows=[]
    for block in (remaining.iloc[:middle],remaining.iloc[middle:]):
        dates=futures_session_dates(block.index)
        # One full session embargo at each evaluation boundary.
        windows.append(block.iloc[np.flatnonzero(dates!=dates[0])])
    return dev.iloc[:boundary].copy(),windows,end,meta


def validate_forward(job,attempt,result,windows,cfg,stop,runner=None):
    from discovery_v4 import gates,memory,remember
    from engine import backtest
    from research_registry import upsert_candidate, record_v4_forward
    runner=runner or backtest
    family=result['family'];scope=f'v4-forward:{job}'
    saved=memory(scope,str(attempt))
    if saved:
        verdict=saved
    else:
        transition(job,attempt,'WALK_FORWARD')
        evidence=[];reasons=[]
        if any(len(w)<200 for w in windows):
            verdict={'state':'SIN_MUESTRA','reasons':['forward_sample_below_200_bars'],'windows':[]}
        elif prior_training_exposure(job,windows[0].index[0]):
            verdict={'state':'SIN_MUESTRA','reasons':['forward_previously_used_for_training'],'windows':[]}
        else:
            for n,window in enumerate(windows):
                for cost in (1,2):
                    if stop():raise InterruptedError('V4 forward paused')
                    os.environ['QWR_BACKTEST_STAGE']=f'V4 frozen forward {n+1} cost {cost}'
                    operation=f'{attempt}:{n}:{cost}'
                    summary=memory(scope,operation)
                    if summary is None:
                        effective={**cfg,**{k:float(cfg.get(k,0))*cost for k in
                            ('spread_points','slippage_points','commission_roundtrip_usd_per_lot')}}
                        if cfg.get('scientific_v41'):effective['scientific_contract']=result['scientific_contract']
                        evaluated=runner(window,result['specs'],effective,active_families=(family,))
                        summary=evaluated['summary']
                        if cfg.get('scientific_v41'):
                            summary={**summary,'_session_pnl':[d['pnl'] for d in evaluated.get('daily',[])]}
                            if cfg.get('scientific_v42'):summary['_session_days']=[str(d['day']) for d in evaluated.get('daily',[])]
                            if cfg.get('nested_walkforward'):
                                from math_dsl import signal
                                values=signal(window,result['specs'][family]['formula'])
                                summary['_signals']={str(t):int(v) for t,v in zip(window.index,values)}
                                summary['_operations']=[[t['entry_time'],t['exit_time'],t['direction']] for t in evaluated['trades']]
                        from experiment_archive import clean
                        summary=clean(summary)
                        remember(scope,operation,summary)
                    evidence.append({'start':str(window.index[0]),'end':str(window.index[-1]),'cost':cost,'summary':summary})
                    reasons.extend(gates(summary,cfg))
                    if cfg.get('scientific_v41'):
                        from scientific_research import uncertainty
                        contract=result['scientific_contract']
                        inference=uncertainty(summary.get('_session_pnl',[]),contract['criteria'],contract['seed'])
                        evidence[-1]['uncertainty']=inference
                        if not inference['passed']:reasons.append(inference.get('reason','uncertainty_or_multiplicity_not_passed'))
            verdict={'state':'OOS_RECHAZADA' if reasons else 'OOS_FAVORABLE_NO_CERTIFICADA',
                     'reasons':sorted(set(reasons)),'windows':evidence,
                     'scope':'FROZEN_FORWARD_EXPLORATORY_NOT_FINAL_HOLDOUT'}
            if cfg.get('proposal_contract_version')==5:
                from paper_assessment import overlap
                source_ids=result.get('hypothesis',{}).get('sources',[])
                verdict['paper_period_overlap']={s:overlap(s,str(windows[0].index[0].date()),str(windows[-1].index[-1].date())) for s in source_ids}
                if source_ids and result.get('scientific_contract',{}).get('criteria',{}).get('paper_period_independence_required'):
                    # Favorable metrics on a paper's own/unknown development
                    # period cannot count as independent external evidence.
                    uncertain=any(v['period_overlap'] is not False for v in verdict['paper_period_overlap'].values())
                    if uncertain and verdict['state']=='OOS_FAVORABLE_NO_CERTIFICADA':
                        verdict['state']='OOS_RECHAZADA'
                        verdict['reasons'].append('paper_period_overlap_or_unknown')
        remember(scope,str(attempt),verdict)
    transition(job,attempt,verdict['state'],verdict)
    cid=upsert_candidate(job,attempt,family,result['specs'][family],result,cfg,'V4 TRAIN frozen before forward')
    record_v4_forward(cid,job,attempt,verdict)
    transition(job,attempt,'VAULT',{'candidate_id':cid,'verdict':verdict['state']})
    return verdict


def prior_training_exposure(job,forward_start):
    """Do not relabel a legacy development interval as new OOS evidence."""
    with core.connect() as db:
        rows=db.execute('''SELECT metadata_json,dev_end_utc FROM job_data_snapshots
            WHERE job_id!=? AND file_sha256=(SELECT file_sha256 FROM job_data_snapshots WHERE job_id=?)''',
            (job,job)).fetchall()
    for row in rows:
        meta=json.loads(row['metadata_json'])
        last=meta.get('v4_train_end',row['dev_end_utc'])
        if pd.Timestamp(last)>=forward_start:return True
    return False


def monitor(cid):
    """Read-only metrics derived from durable records, including completed jobs."""
    with core.connect() as db:
        created=db.execute("SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation LIKE 'created:%'",(cid,)).fetchall()
        jobs=[json.loads(r[0])['job_id'] for r in created]
        rows=[];variants=0;unique=set();rejected=0;scientific=[]
        for job in jobs:
            for contract in db.execute("SELECT operation,result_json FROM durable_checkpoints WHERE scope=? AND operation LIKE 'hypothesis:%' ORDER BY created",('v41:'+job,)):
                scientific.append({'mission':job,'attempt':contract['operation'].split(':')[1],**json.loads(contract['result_json'])})
            for r in db.execute('SELECT scope,operation,result_json FROM durable_checkpoints WHERE scope LIKE ? ORDER BY created,rowid',(f'v4-state:{job}:%',)):
                item=json.loads(r['result_json'])
                if r['operation']=='HIPOTESIS' and item.get('formula_id'):unique.add(item['formula_id'])
                if r['operation']=='RECHAZADA_FORMULA':rejected+=1
                rows.append({'mission':job,'attempt':r['scope'].rsplit(':',1)[1],'state':r['operation'],'detail':item})
            variants+=db.execute("SELECT count(*) FROM durable_checkpoints WHERE scope=? AND operation LIKE 'variant:%'",('v4:'+job,)).fetchone()[0]
    return {'unique_hypotheses':len(unique),'rejected_formulas':rejected,'variants':variants,'events':rows,'scientific':scientific}
