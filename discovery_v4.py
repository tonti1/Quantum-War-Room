"""Bounded TRAIN-only mathematical discovery; no portfolio or holdout opening."""
import copy
import hashlib
import json
import os
from pathlib import Path
import time
import numpy as np
import pandas as pd
import core
from engine import BASE_SPECS,FAMILIES,backtest,validate_specs
from math_dsl import validate,identity
from lab_runtime import exclusive_run,job_context
from temporal_split import split_by_sessions


def memory(scope,operation):
    with core.connect() as db:
        row=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,operation)).fetchone()
    return json.loads(row[0]) if row else None


def remember(scope,operation,value):
    with core.connect() as db:
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?) ON CONFLICT(scope,operation) DO NOTHING',
                   (scope,operation,json.dumps(value,default=str),time.time()))


def gates(summary,cfg):
    reasons=[]
    pf=summary.get('profit_factor')
    if pf is None or not np.isfinite(pf) or pf<max(1.20,float(cfg.get('min_profit_factor',1.20))):reasons.append('pf_net_below_1.20')
    if summary.get('trades',0)<int(cfg.get('min_trades_per_strategy',8)):reasons.append('insufficient_trades')
    pnl=summary.get('total_pnl_usd',0)
    dd=summary.get('max_drawdown_pct',float('inf'))
    if pnl is None or not np.isfinite(pnl) or pnl<=0:reasons.append('nonpositive_net_pnl')
    if dd is None or not np.isfinite(dd) or abs(dd)>float(cfg.get('max_drawdown_strategy_pct',5)):reasons.append('drawdown')
    if str(summary.get('status','')).startswith('BRECHA'):reasons.append('risk_breach')
    return reasons


def optimize(train,specs,family,cfg,stop=lambda:False,runner=backtest):
    """Six predetermined variants; full TRAIN + two temporal TRAIN regimes."""
    original=validate(specs[family]['formula'])
    candidates=[]
    for scale in (.8,1.,1.2):
        for risk in (.5,1.):
            if stop():raise InterruptedError('Discovery paused')
            candidate=copy.deepcopy(specs)
            candidate[family]['formula']['threshold']=min(10.,max(.01,original['threshold']*scale))
            candidate[family]['risk_multiplier']=risk
            evidence=[];reasons=[]
            for window in (train,train.iloc[:len(train)//2],train.iloc[len(train)//2:]):
                for cost in (1,2):
                    if stop():raise InterruptedError('Discovery paused')
                    effective={**cfg,'spread_points':cfg['spread_points']*cost,
                               'slippage_points':cfg['slippage_points']*cost,
                               'commission_roundtrip_usd_per_lot':cfg.get('commission_roundtrip_usd_per_lot',0)*cost}
                    summary=runner(window,candidate,effective,active_families=(family,))['summary']
                    evidence.append(summary);reasons.extend(gates(summary,cfg))
            # Worst TRAIN regime, stressed costs, and explicit complexity penalty.
            score=min(x['total_pnl_usd']/max(.5,abs(x['max_drawdown_pct'])) for x in evidence)-len(json.dumps(candidate[family]['formula']))*.01
            candidates.append({'specs':candidate,'score':score,'approved_train':not reasons,
                               'reasons':sorted(set(reasons)),'base':evidence[0],'stress':evidence[1],
                               'windows':evidence,'scope':'TRAIN_ONLY_NOT_OOS'})
    eligible=[r for r in candidates if r['approved_train']]
    from experiment_archive import clean
    return clean(max(eligible or candidates,key=lambda r:r['score']))


def run(job_id,generator=None):
    import worker
    from research_registry import write_data_snapshot,upsert_candidate
    with exclusive_run('job',job_id),job_context(job_id):
        job=core.get_job(job_id)
        cfg=json.loads(job['config'])
        budget=int(cfg.get('max_attempts',2))
        if not 1<=budget<=20:raise ValueError('V4 requires 1..20 hypotheses')
        frame=core.load_data(job['data_path'])
        if cfg.get('data_timeframe_minutes'):frame=core.resample_ohlc(frame,int(cfg['data_timeframe_minutes']))
        pivot,meta=split_by_sessions(frame)
        train=frame.iloc[:pivot].copy()
        if len(train)<500:raise ValueError('At least 500 TRAIN bars required')
        fingerprint=hashlib.sha256(pd.util.hash_pandas_object(train,index=True).values.tobytes()).hexdigest()
        from experiment_archive import versions
        fingerprint+=json.dumps(versions(),sort_keys=True)
        fingerprint=hashlib.sha256((fingerprint+json.dumps(cfg,sort_keys=True)).encode()).hexdigest()
        scope='v4:'+job_id
        previous=memory(scope,'input')
        if previous and previous['hash']!=fingerprint:raise ValueError('Research input changed')
        remember(scope,'input',{'hash':fingerprint})
        write_data_snapshot(job_id,job['data_path'],frame,pivot,meta,float(frame.index.to_series().diff().dt.total_seconds().median()/60))
        deadline=time.monotonic()+min(240.,float(cfg.get('max_runtime_minutes',10)))*60
        os.environ['QWR_JOB_DEADLINE']=str(deadline)
        def stop():return bool(core.get_job(job_id)['stop_requested']) or time.monotonic()>=deadline
        feedback=[]
        if job['status']=='CANCELADO' or job['stop_requested']==2:return feedback
        if job['status']=='PAUSADO' and job['stop_requested']==1:
            core.update_job(job_id,stop_requested=0)
        core.update_job(job_id,status='EJECUTANDO')
        for attempt in range(1,budget+1):
            if stop():
                core.update_job(job_id,status='CANCELADO' if core.get_job(job_id)['stop_requested']==2 else 'PAUSADO')
                return feedback
            saved=memory(scope,str(attempt))
            if saved:feedback.append(saved);continue
            os.environ['QWR_CURRENT_ATTEMPT']=str(attempt)
            os.environ['QWR_BACKTEST_STAGE']='V4 TRAIN discovery'
            family=FAMILIES[(attempt-1)%len(FAMILIES)]
            specs=None
            proposal_audited=False
            try:
                if generator is None:
                    remaining=int(cfg.get('max_requests',1))-core.get_job(job_id)['requests']
                    from campaign_checkpoints import proposal_state
                    cached=proposal_state(job_id,attempt)
                    if remaining<=0 and not (cached and cached['state']=='completed'):
                        core.update_job(job_id,status='PAUSADO',stage='V4 API budget exhausted');return feedback
                    specs=worker.gemini_propose(job['model'],[],max(1,remaining),
                        {'dsl_v4':True,'family':family,'scope':'TRAIN_ONLY'},shared_memory=feedback[-4:])
                else:specs=generator(attempt,family,feedback[-4:])
                hypothesis=specs.get('_research_notes',{}).get(family,{})
                specs=validate_specs(specs)
                formula=validate(specs[family]['formula'])
                proposal_audited=True
                key=hashlib.sha256((fingerprint+family+identity(formula)+json.dumps(specs[family],sort_keys=True)).encode()).hexdigest()
                prior=memory('v4-science',key)
                if prior:
                    result={**prior,'duplicate':True}
                else:
                    result=optimize(train,specs,family,cfg,stop)
                    result.update({'family':family,'formula_id':identity(formula),'version':4,'hypothesis':hypothesis})
                    remember('v4-science',key,result)
                upsert_candidate(job_id,attempt,family,result['specs'][family],result,cfg,'V4 TRAIN mathematical discovery')
            except (ValueError,KeyError,TypeError) as exc:
                if proposal_audited:
                    # A validated proposal must not hide archive/engine failures
                    # as an ordinary scientific rejection.
                    core.update_job(job_id,status='PAUSADO',stage='V4 technical integrity review',error=str(exc)[:1000])
                    return feedback
                result={'family':family,'proposal':specs,'approved_train':False,'reasons':[str(exc)],'scope':'TRAIN_ONLY_NOT_OOS'}
            except Exception as exc:
                core.update_job(job_id,status='PAUSADO',error=str(exc)[:1000]);return feedback
            remember(scope,str(attempt),result)
            feedback.append(result)
            core.update_job(job_id,attempts=attempt)
        core.update_job(job_id,status='COMPLETADO',progress=100)
        report=core.REPORTS/f'{job_id}_v4.md'
        report.write_text('# V4: investigación matemática TRAIN\n\nSin validación OOS ni apertura de holdout. PF >=1.20 es filtro, no garantía.\n\n```json\n'+json.dumps(feedback,indent=2,default=str)+'\n```\n',encoding='utf-8')
        return feedback


def demo_specs(attempt,family,feedback):
    specs=copy.deepcopy(BASE_SPECS)
    expression={'op':'zscore','window':20+attempt,'args':[{'op':'sub','args':[
        {'op':'field','name':'Close'},{'op':'ema','window':12,'args':[{'op':'field','name':'Close'}]}]}]}
    specs[family]['formula']={'version':4,'expression':expression,'threshold':.6}
    specs[family]['mode' if family=='breakout' else 'signal_kind']='formula'
    return specs


if __name__=='__main__':
    import argparse
    os.environ['QWR_OFFLINE']='1'
    parser=argparse.ArgumentParser();parser.add_argument('--demo',type=Path,required=True)
    destination=parser.parse_args().demo.resolve();destination.mkdir(parents=True,exist_ok=False)
    core.DB=destination/'state.db';core.REPORTS=destination
    idx=pd.date_range('2025-01-01',periods=1600,freq='15min',tz='UTC')
    x=20000+np.cumsum(np.random.default_rng(42).normal(0,3,len(idx)))
    source=destination/'synthetic.csv'
    pd.DataFrame({'Open':x,'High':x+3,'Low':x-3,'Close':x},index=idx).to_csv(source,index_label='datetime')
    job=core.new_job(source,{**core.DEFAULTS,'max_attempts':2,'max_requests':0},'synthetic-no-api')
    result=run(job,demo_specs)
    print(json.dumps({'job_id':job,'status':core.get_job(job)['status'],'hypotheses':len(result),'requests':core.get_job(job)['requests']}))
