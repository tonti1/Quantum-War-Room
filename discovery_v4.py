"""Bounded TRAIN-only mathematical discovery; no portfolio or holdout opening."""
import copy
import hashlib
import json
import os
import sqlite3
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


def training_memory(dataset_hash,laboratory=None):
    """Only TRAIN records: forward/Vault outcomes never enter Gemini context."""
    with core.connect() as db:
        rows=db.execute("SELECT result_json FROM durable_checkpoints WHERE scope IN ('v4-science','v4-rejections') ORDER BY created DESC LIMIT 100").fetchall()
    result=[]
    for row in rows:
        record=json.loads(row[0])
        if record.get('training_dataset_sha256')==dataset_hash and (laboratory is None or record.get('laboratory')==laboratory):
            result.append(training_context(record))
            if len(result)==4:break
    return result


def training_context(record):
    result={k:record.get(k) for k in ('formula_id','family','hypothesis','reasons','base','stress','scope')}
    if 'nested_validation' in record:result['reasons']=record['training_reasons']
    statistical=record.get('statistical_validation')
    if statistical and statistical.get('scope')=='TRAIN':
        result['statistical_train']={'status':statistical['status'],
            'reasons':sorted({reason for test in statistical.get('tests',[]) for reason in test.get('reasons',[])}),
            'tests':[{k:t.get(k) for k in ('horizon','direction','events','sessions','status')} for t in statistical.get('tests',[])]}
    return result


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


def optimize(train,specs,family,cfg,stop=lambda:False,runner=backtest,on_variant=None):
    """Six predetermined variants; full TRAIN + two temporal TRAIN regimes."""
    if cfg.get('scientific_prefilter'):
        # A fixed chronological TRAIN prefix is only a rejection gate. It cannot
        # promote a candidate or choose a favorable period after seeing results.
        prefix=train.iloc[:min(len(train),int(cfg.get('prefilter_bars',15000)))]
        evidence=[];reasons=[]
        for cost in (1,2):
            if stop():raise InterruptedError('Discovery paused')
            effective={**cfg,**{k:float(cfg.get(k,0))*cost for k in
                ('spread_points','slippage_points','commission_roundtrip_usd_per_lot')}}
            summary=runner(prefix,specs,effective,active_families=(family,))['summary']
            evidence.append(summary);reasons.extend(gates(summary,cfg))
        if reasons:
            from experiment_archive import clean
            return clean({'specs':specs,'approved_train':False,'score':None,
                'reasons':sorted(set(reasons+['economic_prefilter_rejected'])),
                'base':evidence[0],'stress':evidence[1],'windows':evidence,
                'sensitivity':{'variants':0,'passing_variants':0,'not_run':'prefilter'},
                'scope':'TRAIN_ONLY_NOT_OOS'})
    if cfg.get('nested_walkforward'):
        from nested_walkforward import optimize as nested
        return nested(train,specs,family,cfg,stop,runner,on_variant)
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
            if on_variant:on_variant(len(candidates))
    eligible=[r for r in candidates if r['approved_train']]
    from experiment_archive import clean
    chosen=copy.deepcopy(max(eligible or candidates,key=lambda r:r['score']))
    chosen['sensitivity']={'variants':len(candidates),'passing_variants':len(eligible),
                           'scores':[r['score'] for r in candidates]}
    if cfg.get('scientific_v41') and len(eligible)<3:
        chosen['approved_train']=False
        chosen['reasons']=sorted(set(chosen['reasons']+['parameter_instability']))
    return clean(chosen)


def run(job_id,generator=None):
    import worker
    from research_registry import write_data_snapshot,upsert_candidate
    with exclusive_run('job',job_id),job_context(job_id):
        job=core.get_job(job_id)
        cfg=json.loads(job['config'])
        scientific=bool(cfg.get('scientific_v41'))
        if cfg.get('nested_walkforward') and not (scientific and cfg.get('scientific_v42') and cfg.get('v4_pipeline')):
            raise ValueError('Nested discovery requires the scientific V4.2 pipeline')
        if scientific and not cfg.get('v4_pipeline'):raise ValueError('V4.1 requires separated forward pipeline')
        if scientific and not 0<float(cfg.get('scientific_cpu_seconds',120))<=3600:
            raise ValueError('V4.1 CPU budget must be positive and <=3600 seconds')
        budget=int(cfg.get('max_attempts',2))
        if not 1<=budget<=20:raise ValueError('V4 requires 1..20 hypotheses')
        if cfg.get('statistical_validation'):
            from data_auditor import load_raw
            from science_service import audit_cached
            raw=load_raw(job['data_path'],cfg.get('data_audit',{}).get('source_timezone'))
            if raw.index.tz is None:raise ValueError('Data Auditor requires verified source timezone')
            # Establish partition using timestamps only, never values outside TRAIN.
            topology=pd.DataFrame(index=raw.index[~raw.index.isna()].unique().sort_values())
            if cfg.get('v4_pipeline'):
                from v4_lifecycle import partition
                raw_end=partition(topology)[0].index[-1]
            else:raw_end=topology.index[split_by_sessions(topology)[0]-1]
            quality=audit_cached(raw.loc[(raw.index<=raw_end)|raw.index.isna()],cfg.get('data_audit',{}))
            if quality['status']=='FAIL':
                core.update_job(job_id,status='PAUSADO',stage='Data Auditor FAIL',error=quality['audit_id'])
                return []
        frame=core.load_data(job['data_path'])
        if cfg.get('data_timeframe_minutes'):frame=core.resample_ohlc(frame,int(cfg['data_timeframe_minutes']))
        pivot,meta=split_by_sessions(frame)
        train=frame.iloc[:pivot].copy()
        pipeline=bool(cfg.get('v4_pipeline'))
        windows=[]
        if pipeline:
            from v4_lifecycle import partition,transition,validate_forward
            train,windows,pivot,meta=partition(frame)
            meta={**meta,'v4_train_end':str(train.index[-1]),
                  'v4_forward_windows':[{'start':str(w.index[0]) if len(w) else None,
                                         'end':str(w.index[-1]) if len(w) else None} for w in windows]}
        if len(train)<500:raise ValueError('At least 500 TRAIN bars required')
        train_hash=hashlib.sha256(pd.util.hash_pandas_object(train,index=True).values.tobytes()).hexdigest()
        fingerprint=train_hash
        if pipeline:
            # Integrity only: never expose forward prices/results to optimization.
            fingerprint+=hashlib.sha256(pd.util.hash_pandas_object(frame,index=True).values.tobytes()).hexdigest()
        from experiment_archive import versions
        code_version=json.dumps(versions(),sort_keys=True)
        fingerprint+=code_version
        operational={'max_attempts','max_requests','max_runtime_minutes','research_mode',
                     'campaign_iteration','python_candidates_per_idea','campaign_defer_wfa','campaign_formula_explore'}
        scientific_cfg={k:v for k,v in cfg.items() if k not in operational}
        science_fingerprint=hashlib.sha256((train_hash+code_version+json.dumps(scientific_cfg,sort_keys=True)).encode()).hexdigest()
        fingerprint=hashlib.sha256((fingerprint+json.dumps(cfg,sort_keys=True)).encode()).hexdigest()
        scope='v4:'+job_id
        previous=memory(scope,'input')
        if previous and previous['hash']!=fingerprint:raise ValueError('Research input changed')
        remember(scope,'input',{'hash':fingerprint})
        write_data_snapshot(job_id,job['data_path'],frame,pivot,meta,float(frame.index.to_series().diff().dt.total_seconds().median()/60))
        deadline=min(time.monotonic()+min(240.,float(cfg.get('max_runtime_minutes',10)))*60,
                     float(os.environ.get('QWR_CAMPAIGN_DEADLINE','inf')))
        os.environ['QWR_JOB_DEADLINE']=str(deadline)
        cpu_start=time.process_time()
        def stop():return (bool(core.get_job(job_id)['stop_requested']) or time.monotonic()>=deadline or
                          (scientific and time.process_time()-cpu_start>=float(cfg.get('scientific_cpu_seconds',120))))
        feedback=[]
        prior_train=training_memory(train_hash)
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
            family=FAMILIES[(int(cfg.get('campaign_iteration',0))*budget+attempt-1)%len(FAMILIES)]
            from scientific_labs import selected
            laboratory=selected(cfg,attempt)
            research_task=None
            specs=None
            proposal_audited=False
            contract=None
            try:
                if scientific and int(cfg.get('campaign_iteration',0))*budget+attempt>int(cfg.get('scientific_max_hypotheses',20)):break
                if cfg.get('research_policy')=='ROBUST_EDGE_FIRST':
                    if not scientific or cfg.get('proposal_contract_version')!=5 or not laboratory:
                        raise RuntimeError('ROBUST_EDGE_FIRST requires the V5 scientific laboratory pipeline')
                    from research_policy import claim
                    research_task=claim(cfg,train_hash,job_id,attempt)
                    laboratory=research_task['laboratory']
                prior_train=training_memory(train_hash,laboratory)
                lab_feedback=[training_context(r) if cfg.get('nested_walkforward') else r for r in feedback if not laboratory or r.get('laboratory')==laboratory]
                if laboratory=='C' and not cfg.get('scientific_source_ids') and not cfg.get('scientific_candidate_source_ids') and not cfg.get('academic_searches'):
                    raise ValueError('SOURCE_UNAVAILABLE: laboratory C requires reviewed passages')
                if generator is None:
                    remaining=int(cfg.get('max_requests',1))-core.get_job(job_id)['requests']
                    from campaign_checkpoints import proposal_state
                    cached=proposal_state(job_id,attempt)
                    if remaining<=0 and not (cached and cached['state'] in ('completed','rejected')):
                        if feedback:break  # Local budget ends this batch, not the campaign.
                        core.update_job(job_id,status='PAUSADO',stage='V4 API budget exhausted');return feedback
                    def propose():
                        available=int(cfg.get('max_requests',1))-core.get_job(job_id)['requests']
                        paper_context=None
                        if cfg.get('scientific_v42'):
                            from paper_evidence import prompt_context,candidate_context
                            candidates=cfg.get('scientific_candidate_source_ids',[]) if laboratory=='C' and cfg.get('proposal_contract_version')==5 else []
                            chosen=research_task['source_ids'] if research_task else cfg.get('scientific_source_ids',[])
                            candidate=next((s for s in chosen if s in candidates),None)
                            if not chosen and candidates:candidate=candidates[int(cfg.get('campaign_iteration',0))%len(candidates)]
                            if laboratory=='C' and not chosen and not candidate and cfg.get('academic_searches'):
                                from academic_retrieval import campaign_source
                                candidate=campaign_source(cfg['academic_searches'],research_task['index'] if research_task else int(cfg.get('campaign_iteration',0)))
                            paper_context=candidate_context(candidate) if candidate else prompt_context(chosen)
                        return worker.gemini_propose(job['model'],[],max(1,available),
                            {'dsl_v4':True,'proposal_contract_version':cfg.get('proposal_contract_version',4),'scientific_v41':scientific,'scientific_v42':bool(cfg.get('scientific_v42')),'laboratory':laboratory,'family':family,'scope':'TRAIN_ONLY',
                             'instrument':cfg.get('scientific_instrument','unspecified'),'frequency':cfg.get('scientific_frequency','infer from declared data requirements'),
                             'available_fields':['Open','High','Low','Close'],
                             **({'research_task':{k:research_task[k] for k in ('kind','question','index','plan_sha256')}} if research_task else {})},
                            paper_context=paper_context,shared_memory=(prior_train+lab_feedback)[-4:])
                    while True:
                        try:
                            specs=propose()
                            break
                        except Exception:
                            from campaign_checkpoints import claim_recovery
                            cached=proposal_state(job_id,attempt)
                            available=int(cfg.get('max_requests',1))-core.get_job(job_id)['requests']
                            if stop() or not cached or cached['state']!='retryable' or available<=0 or not claim_recovery('v4-quota:'+job_id,str(attempt),limit=2):raise
                else:
                    from campaign_checkpoints import durable_proposal
                    specs=durable_proposal(job_id,attempt,lambda:generator(attempt,family,(prior_train+lab_feedback)[-4:]))
                family=specs.get('_strategy_id',family)
                hypothesis=specs.get('_research_notes',{}).get(family,{})
                scientific_hypothesis=specs.get('_scientific_hypotheses',{}).get(family)
                proposal_contract=specs.get('_proposal_contract')
                specs=validate_specs(specs)
                formula=validate(specs[family]['formula'])
                if scientific:
                    from scientific_research import preregister
                    contract_cfg={**cfg,'research_laboratory':laboratory} if laboratory else cfg
                    if cfg.get('proposal_contract_version')==5:
                        contract_cfg={**contract_cfg,'scientific_source_ids':scientific_hypothesis['sources'],
                                      'scientific_training_period':[str(train.index[0].date()),str(train.index[-1].date())]}
                    contract=preregister(job_id,attempt,scientific_hypothesis,formula,contract_cfg,train_hash,specs[family])
                    hypothesis=contract['hypothesis']
                proposal_audited=True
                if pipeline:
                    transition(job_id,attempt,'HIPOTESIS',{'formula_id':identity(formula),'family':family})
                    transition(job_id,attempt,'TRAIN')
                key=hashlib.sha256((science_fingerprint+family+identity(formula)+json.dumps(specs[family],sort_keys=True)).encode()).hexdigest()
                prior=memory('v4-science',key)
                if prior:
                    result={**prior,'duplicate':True}
                else:
                    execution_cfg={**cfg,'scientific_contract':contract} if contract else cfg
                    statistical=None
                    if cfg.get('statistical_validation'):
                        from statistical_validator import default_contract
                        from science_service import run as validate_events
                        statistical=validate_events(train,default_contract(formula,train,hypothesis,cfg),cfg.get('data_audit',{}),stop)
                    if statistical and statistical['status']!='PROMISING':
                        result={'specs':specs,'approved_train':False,'reasons':['statistical_'+statistical['status'].lower()],
                                'base':{},'stress':{},'score':-1e30}
                    elif pipeline:
                        result=optimize(train,specs,family,execution_cfg,stop,on_variant=lambda n:
                            remember(scope,f'variant:{attempt}:{n}',{'attempt':attempt,'variant':n}))
                    else:result=optimize(train,specs,family,execution_cfg,stop)
                    if statistical:result['statistical_validation']={k:v for k,v in statistical.items() if k not in ('events','regimes')}
                    result.update({'family':family,'formula_id':identity(formula),'version':4,'hypothesis':hypothesis,
                                   'training_dataset_sha256':train_hash,'laboratory':laboratory})
                    remember('v4-science',key,result)
                result={**result,'training_cache_key':key}
                if proposal_contract:result['proposal_contract']=proposal_contract
                if contract:
                    result={**result,'scientific_contract':contract,'hypothesis':contract['hypothesis']}
                    from scientific_research import finish
                    finish(job_id,attempt,contract,result)
                cid=upsert_candidate(job_id,attempt,family,result['specs'][family],result,cfg,'V4 TRAIN mathematical discovery')
                if pipeline:
                    transition(job_id,attempt,'CANDIDATA' if result['approved_train'] else 'RECHAZADA_TRAIN',{'reasons':result['reasons']})
                    if not result['approved_train']:transition(job_id,attempt,'VAULT',{'candidate_id':cid,'verdict':'RECHAZADA_TRAIN'})
            except (ValueError,KeyError,TypeError) as exc:
                from paper_evidence import PaperIntegrityError
                if proposal_audited or isinstance(exc,PaperIntegrityError):
                    # A validated proposal must not hide archive/engine failures
                    # as an ordinary scientific rejection.
                    core.update_job(job_id,status='PAUSADO',stage='V4 technical integrity review',error=str(exc)[:1000])
                    return feedback
                result={'family':family,'proposal':specs,'approved_train':False,'reasons':[str(exc)],'scope':'TRAIN_ONLY_NOT_OOS'}
                if getattr(exc,'diagnostic',None):result['proposal_diagnostic']=exc.diagnostic
                result['training_dataset_sha256']=train_hash
                result['laboratory']=laboratory
                rejection_key=hashlib.sha256((train_hash+json.dumps(specs,sort_keys=True,default=str)+str(exc)).encode()).hexdigest()
                remember('v4-rejections',rejection_key,result)
                if pipeline:
                    transition(job_id,attempt,'HIPOTESIS',{'family':family})
                    transition(job_id,attempt,'RECHAZADA_FORMULA',{'reasons':[str(exc)]})
            except Exception as exc:
                core.update_job(job_id,status='CANCELADO' if core.get_job(job_id)['stop_requested']==2 else 'PAUSADO',error=str(exc)[:1000])
                if isinstance(exc,sqlite3.OperationalError):raise
                return feedback
            if research_task:result['research_task']=research_task
            remember(scope,str(attempt),result)
            feedback.append(result)
            core.update_job(job_id,attempts=attempt)
        # Freeze all TRAIN proposals before opening evaluation windows. These
        # results NEVER enter feedback or the scientific hypothesis memory.
        if pipeline:
            try:
                for attempt,result in enumerate(feedback,1):
                    if result.get('approved_train'):
                        os.environ['QWR_CURRENT_ATTEMPT']=str(attempt)
                        validate_forward(job_id,attempt,result,windows,cfg,stop)
            except Exception as exc:
                core.update_job(job_id,status='CANCELADO' if core.get_job(job_id)['stop_requested']==2 else 'PAUSADO',error=str(exc)[:1000])
                if isinstance(exc,sqlite3.OperationalError):raise
                return feedback
        report=core.REPORTS/f'{job_id}_v4.md'
        forward={}
        if pipeline:
            forward={str(n):memory('v4-forward:'+job_id,str(n)) for n in range(1,budget+1)}
        report.write_text('# V4: investigación matemática\n\nHoldout final sellado. PF >=1.20 es filtro, no garantía. Forward exploratorio separado de TRAIN.\n\n```json\n'+json.dumps({'train':feedback,'forward':forward},indent=2,default=str)+'\n```\n',encoding='utf-8')
        core.update_job(job_id,status='COMPLETADO',progress=100)
        return feedback


def demo_specs(attempt,family,feedback):
    specs=copy.deepcopy(BASE_SPECS)
    expression={'op':'zscore','window':20+attempt,'args':[{'op':'sub','args':[
        {'op':'field','name':'Close'},{'op':'ema','window':12,'args':[{'op':'field','name':'Close'}]}]}]}
    specs[family]['formula']={'version':4,'expression':expression,'threshold':.6}
    specs[family]['mode' if family=='breakout' else 'signal_kind']='formula'
    return specs


def scientific_demo_specs(attempt,family,feedback):
    from scientific_research import demo_hypothesis
    specs=copy.deepcopy(BASE_SPECS)
    returns={'op':'return','window':1,'args':[{'op':'field','name':'Close'}]}
    dependence={'op':'corr','window':40+attempt,'args':[returns,{'op':'lag','window':1,'args':[returns]}]}
    expression={'op':'mul','args':[dependence,{'op':'div','args':[returns,{'op':'std','window':20,'args':[returns]}]}]}
    specs[family].update({'mode' if family=='breakout' else 'signal_kind':'formula',
                         'formula':{'version':4,'expression':expression,'threshold':.3}})
    specs['_scientific_hypotheses']={family:demo_hypothesis()}
    return specs


if __name__=='__main__':
    import argparse
    os.environ['QWR_OFFLINE']='1'
    parser=argparse.ArgumentParser();parser.add_argument('--demo',type=Path,required=True)
    parser.add_argument('--pipeline',action='store_true')
    parser.add_argument('--scientific',action='store_true')
    parser.add_argument('--papers',action='store_true',help='Synthetic reviewed-source demo; no network')
    args=parser.parse_args()
    if args.papers:args.scientific=True
    destination=args.demo.resolve();destination.mkdir(parents=True,exist_ok=False)
    core.DB=destination/'state.db';core.REPORTS=destination
    idx=pd.date_range('2025-01-01',periods=6000 if args.pipeline or args.scientific else 1600,freq='15min',tz='UTC')
    x=20000+np.cumsum(np.random.default_rng(42).normal(0,3,len(idx)))
    source=destination/'synthetic.csv'
    pd.DataFrame({'Open':x,'High':x+3,'Low':x-3,'Close':x},index=idx).to_csv(source,index_label='datetime')
    cfg={**core.DEFAULTS,'max_attempts':2,'max_requests':0,'v4_pipeline':args.pipeline or args.scientific,
         'scientific_v41':args.scientific,'scientific_max_hypotheses':2}
    if args.scientific:cfg['max_drawdown_strategy_pct']=4.
    generator=scientific_demo_specs if args.scientific else demo_specs
    if args.papers:
        from paper_evidence import demo_source
        core.initialize()
        source_id=demo_source()
        cfg.update(scientific_v42=True,scientific_source_ids=[source_id],allow_synthetic_sources=True)
        def generator(attempt,family,feedback):
            specs=scientific_demo_specs(attempt,family,feedback)
            specs['_scientific_hypotheses'][family].update(origin='paper_extrapolation',sources=[source_id])
            return specs
    job=core.new_job(source,cfg,'synthetic-no-api')
    result=run(job,generator)
    print(json.dumps({'job_id':job,'status':core.get_job(job)['status'],'hypotheses':len(result),'requests':core.get_job(job)['requests']}))
