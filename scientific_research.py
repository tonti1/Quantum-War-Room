"""V4.1 original hypothesis contracts and conservative exploratory uncertainty."""
import hashlib
import json
import math
import time
import numpy as np
import core
from math_dsl import identity,validate

TEXT_FIELDS={'mathematical_family','hypothesis','rationale','assumptions','failure_modes','data_requirements','frequency'}

PROMPT='''V4.1 requires scientific_hypotheses keyed by the requested execution family.
Each hypothesis must contain exactly: mathematical_family, hypothesis, rationale,
assumptions, failure_modes, data_requirements, frequency, origin, sources.
All first seven fields are nonempty strings (<=1500 characters).
For this increment origin must be original_agent and sources must be [].
Do not invent citations. Paper-inspired proposals require a future reviewed-source pipeline.
Propose falsifiable econometric/probabilistic mechanisms, not chart patterns or arbitrary indicators.
Use mathematical_family to name the mathematical mechanism, independently of legacy execution slots.
Only TRAIN evidence may inform revision. Selection thresholds are fixed by Python, not by the model.'''


def validate_hypothesis(raw,source_records=None):
    fields=TEXT_FIELDS
    if not isinstance(raw,dict) or set(raw)!=fields|{'origin','sources'}:raise ValueError('Incomplete scientific hypothesis contract')
    if any(not isinstance(raw[k],str) or not raw[k].strip() or len(raw[k])>1500 for k in fields):raise ValueError('Invalid scientific hypothesis text')
    if raw['origin']=='original_agent' and raw['sources']==[]:pass
    elif raw['origin']=='paper_extrapolation':
        allowed={r['source_id'] for r in (source_records or [])}
        if not isinstance(raw['sources'],list) or not 1<=len(raw['sources'])<=3 or any(not isinstance(s,str) or s not in allowed for s in raw['sources']):
            raise ValueError('Paper claims require selected reviewed source IDs')
    else:raise ValueError('Paper claims require reviewed evidence; use original_agent or paper_extrapolation')
    return {**{k:raw[k].strip() for k in sorted(fields)},'origin':raw['origin'],'sources':raw['sources']}


def preregister(job,attempt,raw,formula,cfg,dataset_hash,execution_spec=None):
    source_records=[]
    if cfg.get('scientific_v42'):
        from paper_evidence import evidence
        source_records=evidence(cfg.get('scientific_source_ids',[]))
        if not cfg.get('allow_synthetic_sources') and any(r.get('provider')=='synthetic_fixture' for r in source_records):
            raise ValueError('Synthetic sources are only allowed in explicit demonstrations')
    hypothesis=validate_hypothesis(raw,source_records)
    from scientific_labs import validate_origin
    validate_origin(cfg.get('research_laboratory'),hypothesis)
    formula=validate(formula)
    maximum=int(cfg.get('scientific_max_hypotheses',20))
    if not 1<=maximum<=100000:raise ValueError('Invalid preregistered hypothesis budget')
    alpha=float(cfg.get('scientific_alpha',.05))
    if not 0<alpha<=.05:raise ValueError('Scientific alpha must be in (0,.05]')
    bootstrap_cap=int(cfg.get('scientific_bootstrap_max_replicates',20000))
    if not 2000<=bootstrap_cap<=1000000:raise ValueError('Invalid bootstrap compute budget')
    criteria={'pf_min':max(1.2,float(cfg.get('min_profit_factor',1.2))),
              'drawdown_max_pct':float(cfg.get('max_drawdown_strategy_pct',4)),
              'min_trades':int(cfg.get('min_trades_per_strategy',8)),
              'alpha':alpha,'planned_tests':maximum*6*4,'cost_multipliers':[1,2],
              'bootstrap_replicates':min(bootstrap_cap,max(2000,math.ceil(maximum*24/alpha*2))),
              'block_sessions':5,'min_sessions':40,
              'parameter_grid':{'threshold_multipliers':[.8,1.,1.2],'risk_multipliers':[.5,1.]}}
    if not 0<criteria['drawdown_max_pct']<=100:raise ValueError('Invalid drawdown preregistration')
    if cfg.get('scientific_v42'):
        dependence=float(cfg.get('independence_max_abs_correlation',.6))
        if not 0<=dependence<1:raise ValueError('Invalid preregistered diversity threshold')
        criteria.update(independence_max_abs_correlation=dependence,min_passing_variants=3)
    if cfg.get('nested_walkforward'):
        from nested_walkforward import PROTOCOL
        # 72 inner evaluations + 4 nested outer + 4 subsequent forward.
        criteria.update(nested_protocol=PROTOCOL,planned_tests=maximum*(6*4*3+4+4),
                        portfolio_signal_correlation_max=.8,portfolio_trade_overlap_max=.5)
        criteria['bootstrap_replicates']=min(bootstrap_cap,max(2000,math.ceil(criteria['planned_tests']/alpha*2)))
    if cfg.get('scientific_prefilter'):
        criteria['prefilter_bars']=int(cfg.get('prefilter_bars',15000))
        if not 500<=criteria['prefilter_bars']<=100000:raise ValueError('Invalid prefilter budget')
        # Count the two screening tests as well as every full regime/cost test.
        criteria['planned_tests']=maximum*((80 if cfg.get('nested_walkforward') else 40)+2)
        criteria['bootstrap_replicates']=min(bootstrap_cap,max(2000,math.ceil(criteria['planned_tests']/alpha*2)))
    if cfg.get('scientific_paper_period_guard'):criteria['paper_period_independence_required']=True
    content={'schema':'4.1','hypothesis':hypothesis,'formula':formula,'formula_id':identity(formula),
             'dataset_hash':dataset_hash,'criteria':criteria,'seed':int(cfg.get('seed',42)),
             'execution_spec':execution_spec}
    if cfg.get('research_laboratory'):content['laboratory']=cfg['research_laboratory']
    if source_records:
        content.update(schema='4.2',source_evidence=[r for r in source_records if r['source_id'] in hypothesis['sources']])
        if cfg.get('scientific_training_period'):
            from paper_assessment import overlap
            start,end=cfg['scientific_training_period']
            content['paper_training_overlap']={s:overlap(s,start,end) for s in hypothesis['sources']}
    encoded=json.dumps(content,sort_keys=True,separators=(',',':'))
    identifier=hashlib.sha256(encoded.encode()).hexdigest()
    scope='v41:'+job;operation='hypothesis:'+str(attempt)
    with core.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,operation)).fetchone()
        if row:
            saved=json.loads(row[0])
            if saved['hypothesis_id']!=identifier:raise RuntimeError('Scientific preregistration conflict')
            return saved
        if cfg.get('scientific_v42'):
            # The same TRAIN dataset cannot reset its testing allowance by
            # starting another campaign. Include older recorded scientific trials.
            budget_scope='v42-budget:'+dataset_hash
            policy=json.dumps(criteria,sort_keys=True)
            previous=db.execute("SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation='policy'",(budget_scope,)).fetchone()
            if previous and previous[0]!=policy:raise RuntimeError('Scientific protocol changed for an already researched dataset')
            prior=db.execute("SELECT result_json FROM durable_checkpoints WHERE scope LIKE 'v41:%' AND operation LIKE 'hypothesis:%' AND json_extract(result_json,'$.dataset_hash')=?",(dataset_hash,)).fetchall()
            if cfg.get('research_laboratory'):
                from strategy_independence import structure
                for old in prior:
                    old=json.loads(old[0])
                    if cfg.get('reject_equivalent_hypotheses') and structure(old['formula'])==structure(formula):
                        raise ValueError('DUPLICATE_MECHANISM: formula structure already examined; parameter changes are variants')
                    if old.get('laboratory') and old['laboratory']!=cfg['research_laboratory'] and structure(old['formula'])==structure(formula):
                        raise ValueError('Another laboratory already examined this formula structure')
            if any(json.loads(r[0])['criteria']!=criteria for r in prior):raise RuntimeError('Prior scientific criteria differ; a fresh independent dataset is required')
            known={json.loads(r[0])['hypothesis_id'] for r in prior}
            if identifier not in known and len(known)>=maximum:raise RuntimeError('Dataset scientific hypothesis budget exhausted')
            db.execute('INSERT OR IGNORE INTO durable_checkpoints VALUES(?,?,?,?)',(budget_scope,'policy',policy,time.time()))
        record={**content,'hypothesis_id':identifier,'started_at':time.time()}
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',(scope,operation,json.dumps(record),time.time()))
    return record


def finish(job,attempt,contract,result):
    """Append result linkage; original contract remains unchanged."""
    from discovery_v4 import remember
    with core.connect() as db:
        manifests=db.execute("SELECT experiment_id FROM experiment_manifests WHERE json_extract(manifest_json,'$.job_id')=? AND CAST(json_extract(manifest_json,'$.attempt') AS TEXT)=?",(job,str(attempt))).fetchall()
    identifiers=[r[0] for r in manifests]
    remember('v41:'+job,'result:'+str(attempt),{'hypothesis_id':contract['hypothesis_id'],
             'finished_at':time.time(),'experiment_ids':identifiers,'train_verdict':result.get('approved_train',False),
             'reasons':result.get('reasons',[]),'sensitivity':result.get('sensitivity',{}),
             'training_cache_key':result.get('training_cache_key')})


def uncertainty(daily_pnl,criteria,seed=42):
    """Circular moving-block bootstrap of net session PnL; exploratory assumptions.

    Fixed five-session blocks and 2000..20000 replicates. Centered-null p-value with
    finite-simulation correction, Bonferroni across all planned variants.
    Not valid under arbitrary nonstationarity/dependence; never certifies profit.
    """
    x=np.asarray(daily_pnl,dtype=float)
    if x.ndim!=1 or len(x)<criteria['min_sessions'] or not np.isfinite(x).all():
        return {'passed':False,'reason':'insufficient_finite_sessions','sessions':len(x)}
    n=len(x);block=criteria['block_sessions'];reps=criteria['bootstrap_replicates']
    if 1/(reps+1)*criteria['planned_tests']>criteria['alpha']:
        return {'passed':False,'reason':'insufficient_monte_carlo_resolution',
                'minimum_resolvable_p':1/(reps+1),'planned_tests':criteria['planned_tests']}
    rng=np.random.default_rng(seed);means=[]
    for _ in range(reps):
        starts=rng.integers(0,n,size=math.ceil(n/block))
        indices=((starts[:,None]+np.arange(block))%n).reshape(-1)[:n]
        means.append(float(x[indices].mean()))
    means=np.asarray(means);observed=float(x.mean())
    p=float((1+np.count_nonzero(means-observed>=observed))/(reps+1))
    corrected=min(1.,p*criteria['planned_tests'])
    lo,hi=np.quantile(means,[.025,.975]).tolist()
    return {'passed':bool(observed>0 and lo>0 and corrected<=criteria['alpha']),
            'mean_daily_pnl':observed,'mean_ci95':[lo,hi],'p_centered_bootstrap':p,
            'p_bonferroni':corrected,'planned_tests':criteria['planned_tests'],'sessions':n,
            'minimum_resolvable_p':1/(reps+1),'scope':'EXPLORATORY_BLOCK_BOOTSTRAP_NOT_CERTIFICATION'}


def demo_hypothesis():
    return {'mathematical_family':'conditional_serial_dependence',
            'hypothesis':'Lag-one return dependence predicts the direction of the next executable return.',
            'rationale':'Estimate local serial dependence and scale exposure by causal return dispersion.',
            'assumptions':'Local weak stationarity; past OHLC sufficient for the proposed signal.',
            'failure_modes':'Dependence changes sign; costs exceed small conditional returns; volatility shifts.',
            'data_requirements':'Chronological positive OHLC without duplicate timestamps.',
            'frequency':'15 minute bars; fills at next open.', 'origin':'original_agent','sources':[]}
