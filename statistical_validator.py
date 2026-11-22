"""Preregistered TRAIN event studies; block inference, no strategy PnL selection."""
import hashlib
import json
import math
import numpy as np
import pandas as pd
from math_dsl import validate, evaluate


def contract(raw):
    required={'id','description','rationale','asset','timeframe','formula','horizons','directions',
              'costs','criteria','parameters','dataset_sha256','scope','benchmark'}
    if not isinstance(raw,dict) or set(raw)-{'frozen_train_experiment'}!=required: raise ValueError('Invalid event-study contract fields')
    if raw['scope'] not in ('TRAIN','VALIDATION'): raise ValueError('FINAL_HOLDOUT is sealed')
    if raw['scope']=='VALIDATION' and not raw.get('frozen_train_experiment'):raise ValueError('Validation requires frozen TRAIN experiment')
    for key in ('id','description','rationale','asset','timeframe','dataset_sha256'):
        if not isinstance(raw[key],str) or not raw[key].strip(): raise ValueError('Missing '+key)
    if raw['benchmark']!='unconditional_same_direction': raise ValueError('Unsupported benchmark')
    horizons=raw['horizons']
    if not isinstance(horizons,list) or not 1<=len(horizons)<=8 or len(set(horizons))!=len(horizons) or any(type(h)!=int or not 1<=h<=256 for h in horizons): raise ValueError('Invalid horizons')
    if not raw['directions'] or len(set(raw['directions']))!=len(raw['directions']) or set(raw['directions'])-{'long','short'}: raise ValueError('Invalid directions')
    criteria=raw['criteria']
    if set(criteria)!={'alpha','min_events','min_sessions','bootstrap','block_sessions','planned_hypotheses','seed','embargo_bars','min_net_mean'}: raise ValueError('Incomplete statistical criteria')
    if not 0<float(criteria['alpha'])<=.05: raise ValueError('Invalid alpha')
    for key,lo,hi in [('min_events',10,1000000),('min_sessions',3,10000),('bootstrap',199,100000),('block_sessions',2,10000),('planned_hypotheses',1,100000),('embargo_bars',0,10000),('seed',0,2**32-1)]:
        if type(criteria[key])!=int or not lo<=criteria[key]<=hi: raise ValueError('Invalid '+key)
    if not math.isfinite(criteria['min_net_mean']) or criteria['min_net_mean']<0: raise ValueError('Invalid economic threshold')
    costs=raw['costs']
    if set(costs)!={'commission_roundtrip','spread_points','slippage_points','point_value'}: raise ValueError('Unknown cost model')
    if any(type(v) not in (float,int) or not math.isfinite(v) or v<0 for v in costs.values()) or costs['point_value']<=0: raise ValueError('Invalid costs')
    return {**raw,'formula':validate(raw['formula']),'horizons':sorted(horizons)}


def adjusted_pvalues(values, method='BY'):
    """BH for positive dependence; BY valid under arbitrary dependence."""
    p=np.asarray(values,dtype=float)
    if p.ndim!=1 or not np.isfinite(p).all() or ((p<0)|(p>1)).any(): raise ValueError('Invalid p values')
    if method not in ('BH','BY'): raise ValueError('Unknown FDR method')
    n=len(p)
    if not n:return []
    order=np.argsort(p); factor=sum(1/i for i in range(1,n+1)) if method=='BY' else 1
    q=np.minimum.accumulate((p[order]*n*factor/np.arange(1,n+1))[::-1])[::-1].clip(0,1)
    out=np.empty(n);out[order]=q
    return out.tolist()


def block_inference(values, block, replicates, seed, alpha, stop=lambda:False):
    values=np.asarray(values,dtype=float);n=len(values)
    if n<2 or not np.isfinite(values).all(): raise ValueError('Insufficient finite sample')
    block=min(block,max(1,n//2)); rng=np.random.default_rng(seed); means=[]
    for start in range(0,replicates,100):
        if stop(): raise InterruptedError('Statistical validation paused')
        starts=rng.integers(0,n,size=(min(100,replicates-start),math.ceil(n/block)))
        indices=((starts[:,:,None]+np.arange(block))%n).reshape(len(starts),-1)[:,:n]
        means.extend(values[indices].mean(axis=1).tolist())
    means=np.asarray(means);observed=float(values.mean())
    # Centered null bootstrap, one-sided superiority. Plus-one avoids zero p.
    p=(1+int(np.sum(means-observed>=observed)))/(replicates+1)
    rho=[]
    for lag in range(1,min(n//4,100)+1):
        if np.std(values[:-lag])==0 or np.std(values[lag:])==0:break
        r=float(np.corrcoef(values[:-lag],values[lag:])[0,1])
        if not np.isfinite(r) or r<=0:break
        rho.append(r)
    return {'mean':observed,'median':float(np.median(values)),'std':float(np.std(values,ddof=1)),
        'variance':float(np.var(values,ddof=1)),'percentiles':dict(zip(['5','25','75','95'],np.quantile(values,[.05,.25,.75,.95]).tolist())),
        'ci':np.quantile(means,[alpha/2,1-alpha/2]).tolist(),'p_one_sided':p,
        'effective_n_approx':max(1.,min(float(n),n/(1+2*sum(rho)))),'positive_acf':rho,
        'bootstrap_block_sessions':block,'bootstrap_replicates':replicates,'p_resolution':1/(replicates+1)}


def paired_session_bootstrap(frame, chosen, horizon, sign, point_value, cost, cfg, alpha, stop):
    """Joint resampling of event and control returns, including zero-event days."""
    n=len(frame);op=frame.Open.to_numpy(float)
    positions=np.arange(cfg['embargo_bars'],n-1-horizon)
    values=sign*(op[positions+1+horizon]-op[positions+1])*point_value-cost
    selected=np.isin(positions,chosen)
    daily=pd.DataFrame({'event_sum':values*selected,'event_n':selected.astype(int),
                        'control_sum':values,'control_n':1},index=frame.index[positions]).resample('D').sum()
    matrix=daily.to_numpy(float);days=len(matrix)
    # Trading labels spanning multiple days require a block at least that long.
    span=max(1,int(np.ceil(max((frame.index[positions+1+horizon]-frame.index[positions+1]).total_seconds())/86400)))
    block=max(cfg['block_sessions'],span+1)
    if days<2*block:raise ValueError('Insufficient calendar blocks for dependence-aware inference')
    rng=np.random.default_rng(cfg['seed']);net_samples=[];excess_samples=[]
    for start in range(0,cfg['bootstrap'],100):
        if stop():raise InterruptedError('Statistical study paused')
        starts=rng.integers(0,days,size=(min(100,cfg['bootstrap']-start),math.ceil(days/block)))
        indices=((starts[:,:,None]+np.arange(block))%days).reshape(len(starts),-1)[:,:days]
        totals=matrix[indices].sum(axis=1)
        valid=(totals[:,1]>0)&(totals[:,3]>0)
        net=totals[valid,0]/totals[valid,1];control=totals[valid,2]/totals[valid,3]
        net_samples.extend(net.tolist());excess_samples.extend((net-control).tolist())
    if len(net_samples)<cfg['bootstrap']*.95:raise ValueError('Sparse event blocks: bootstrap undefined')
    totals=matrix.sum(axis=0);observed_net=totals[0]/totals[1];observed_excess=observed_net-totals[2]/totals[3]
    excess=np.asarray(excess_samples)
    return {'net_ci':np.quantile(net_samples,[alpha/2,1-alpha/2]).tolist(),
            'excess_ci':np.quantile(excess,[alpha/2,1-alpha/2]).tolist(),
            'p':float((1+np.sum(excess-observed_excess>=observed_excess))/(len(excess)+1)),
            'calendar_block_days':block,'resampled_days':days,'replicates':len(excess),
            'benchmark_net':float(totals[2]/totals[3])}


def study(frame, raw, stop=lambda:False):
    from data_auditor import digest
    spec=contract(raw)
    if digest(frame)!=spec['dataset_sha256']: raise ValueError('Dataset hash mismatch')
    if frame.index.tz is None or frame.index.hasnans or frame.index.has_duplicates or not frame.index.is_monotonic_increasing: raise ValueError('Invalid time axis')
    if not np.isfinite(frame[['Open','High','Low','Close']]).all().all(): raise ValueError('Nonfinite OHLC')
    cfg=spec['criteria'];hmax=max(spec['horizons']); n=len(frame)
    if n<max(50,hmax*3): return {'status':'INVALID','reasons':['insufficient_bars'],'events':[],'tests':[],'contract':spec}
    score=evaluate(frame,spec['formula']); threshold=spec['formula']['threshold']
    costs=spec['costs']; cost=(costs['spread_points']+2*costs['slippage_points'])*costs['point_value']+costs['commission_roundtrip']
    opening=frame.Open.to_numpy(float);closing=frame.Close
    ret=closing.pct_change(fill_method=None);vol=ret.rolling(30,min_periods=30).std()
    highvol=vol>vol.expanding(min_periods=30).median()
    trend=closing>closing.rolling(30,min_periods=30).mean()
    # All events use next OPEN and future OPEN exits, not the signal bar close.
    # Greedy thinning is predetermined and independent of outcome, per direction.
    rows=[];tests=[];budget=cfg['planned_hypotheses']*len(spec['horizons'])*len(spec['directions'])
    adjusted_alpha=cfg['alpha']/budget
    for direction in spec['directions']:
        sign=1 if direction=='long' else -1
        eligible=np.flatnonzero((score.to_numpy()*sign>=threshold)&np.isfinite(score))
        chosen=[];last=-hmax-2
        for i in eligible:
            if i<cfg['embargo_bars'] or i+1+hmax>=n:continue # purge labels crossing boundary
            if i-last<=hmax:continue
            chosen.append(int(i));last=i
        for horizon in spec['horizons']:
            if stop():raise InterruptedError('Statistical validation paused')
            start=cfg['embargo_bars']+1
            benchmark=sign*(opening[start+horizon:]-opening[start:-horizon])*costs['point_value']-cost
            baseline=float(np.mean(benchmark)) if len(benchmark) else 0.
            events=[]
            for i in chosen:
                gross=sign*(opening[i+1+horizon]-opening[i+1])*costs['point_value']
                record={'signal_time':str(frame.index[i]),'entry_time':str(frame.index[i+1]),'exit_time':str(frame.index[i+1+horizon]),
                        'direction':direction,'horizon':horizon,'gross':float(gross),'net':float(gross-cost),'stress_net':float(gross-2*cost),
                        'gross_return':float(gross/(opening[i+1]*costs['point_value'])),
                        'net_return':float((gross-cost)/(opening[i+1]*costs['point_value'])),
                        'benchmark_net':baseline,'excess':float(gross-cost-baseline),
                        'year':int(frame.index[i].year),'month':str(frame.index[i].strftime('%Y-%m')),
                        'hour':int(frame.index[i].hour),'session':str(frame.index[i].date()),
                        'volatility':'high' if highvol.iloc[i] else 'low_or_warmup',
                        'trend':'above_trailing_mean' if trend.iloc[i] else 'below_or_warmup'}
                events.append(record)
            rows.extend(events); sessions=len({e['session'] for e in events})
            result={'direction':direction,'horizon':horizon,'events':len(events),'sessions':sessions,'benchmark_net':baseline}
            if len(events)<cfg['min_events'] or sessions<cfg['min_sessions']:
                result.update(status='INCONCLUSIVE',reasons=['insufficient_events_or_sessions'],p_one_sided=1.)
            else:
                values=np.array([e['net'] for e in events]);excess=np.array([e['excess'] for e in events])
                inference=block_inference(excess,cfg['block_sessions'],cfg['bootstrap'],cfg['seed'],adjusted_alpha,stop)
                net=block_inference(values,cfg['block_sessions'],cfg['bootstrap'],cfg['seed'],adjusted_alpha,stop)
                try:paired=paired_session_bootstrap(frame,chosen,horizon,sign,costs['point_value'],cost,cfg,adjusted_alpha,stop)
                except ValueError as exc:
                    result.update(status='INCONCLUSIVE',reasons=[str(exc)],p_one_sided=1.)
                    tests.append(result);continue
                inference.update(ci=paired['excess_ci'],p_one_sided=paired['p'])
                net['ci']=paired['net_ci']
                reasons=[]
                if net['mean']<=cfg['min_net_mean']: reasons.append('nonpositive_economic_expectancy')
                if float(np.mean([e['stress_net'] for e in events]))<=0: reasons.append('cost_stress_failed')
                if inference['p_resolution']>adjusted_alpha/2: reasons.append('insufficient_monte_carlo_resolution')
                if inference['p_one_sided']>adjusted_alpha or inference['ci'][0]<=0: reasons.append('benchmark_superiority_unproven')
                if net['ci'][0]<=cfg['min_net_mean']:reasons.append('net_expectancy_uncertain')
                sd=inference['std'];result.update(inference=inference,net=net,paired_bootstrap=paired,
                    effect_size=inference['mean']/sd if sd>0 else None,p_one_sided=inference['p_one_sided'],
                    stress_mean=float(np.mean([e['stress_net'] for e in events])),
                    status='PROMISING' if not reasons else ('REJECTED' if 'nonpositive_economic_expectancy' in reasons or 'cost_stress_failed' in reasons else 'INCONCLUSIVE'),reasons=reasons)
            tests.append(result)
    for r,q in zip(tests,adjusted_pvalues([r['p_one_sided'] for r in tests])):r['by_q_within_hypothesis']=q
    regimes={}
    if rows:
        table=pd.DataFrame(rows)
        for field in ('year','month','session','hour','direction','volatility','trend'):
            regimes[field]=table.groupby([field,'horizon']).net.agg(['count','mean','std']).reset_index().replace({np.nan:None}).to_dict('records')
    status='PROMISING' if any(t['status']=='PROMISING' for t in tests) else ('REJECTED' if tests and all(t['status']=='REJECTED' for t in tests) else 'INCONCLUSIVE')
    return {'schema':1,'status':status,'contract':spec,'events':rows,'tests':tests,'regimes':regimes,
        'method':{'H0':'conditional signed net return does not exceed unconditional same-direction benchmark',
                  'H1':'positive conditional net expectancy and superiority to benchmark',
                  'bootstrap':'joint circular blocks of calendar days with event/control sums and counts; centered null',
                  'selection_alpha':adjusted_alpha,'planned_tests':budget,'purged_boundary_bars':hmax+1,
                  'embargo_bars':cfg['embargo_bars'],'cost_units':'currency per one contract, round trip'},
        'limitations':['Exploratory TRAIN evidence, not profitability or independent validation.',
            'Event blocks preserve local event-order dependence; irregular event spacing and long memory can invalidate inference.',
            'Benchmark and event means jointly resampled; stationarity and sufficient calendar blocks remain assumptions.',
            'Regimes descriptive only; no retrospective selection. Long/short and horizons remain dependent.',
            'DSR/PBO not computed: no appropriate independent strategy-return panel.']}


def default_contract(formula, frame, hypothesis, cfg):
    from data_auditor import digest
    fields=('point_value_per_lot','commission_roundtrip_usd_per_lot','spread_points','slippage_points')
    if any(k not in cfg or cfg[k] is None for k in fields):
        raise ValueError('Explicit execution costs and point value required; unknown is not zero')
    return {'id':hashlib.sha256(json.dumps(formula,sort_keys=True).encode()).hexdigest(),
        'description':hypothesis.get('hypothesis','Audited formula event study'),
        'rationale':hypothesis.get('rationale','Preregistered formula-conditioned signed returns'),
        'asset':cfg.get('scientific_instrument','unspecified'),'timeframe':cfg.get('scientific_frequency','bars'),
        'formula':formula,'horizons':cfg.get('statistical_horizons',[1,5,15]),'directions':['long','short'],
        'costs':{'point_value':float(cfg.get('point_value_per_lot',1)),
                 'commission_roundtrip':float(cfg.get('commission_roundtrip_usd_per_lot',0)),
                 'spread_points':float(cfg.get('spread_points',0)),'slippage_points':float(cfg.get('slippage_points',0))},
        'criteria':{'alpha':.05,'min_events':30,'min_sessions':10,'bootstrap':9999,'block_sessions':5,
                    'planned_hypotheses':int(cfg.get('scientific_max_hypotheses',20)), 'seed':int(cfg.get('seed',42)),
                    'embargo_bars':max(cfg.get('statistical_horizons',[1,5,15])),'min_net_mean':0.,
                    **cfg.get('statistical_criteria',{})},'parameters':{},'dataset_sha256':digest(frame),
        'scope':'TRAIN','benchmark':'unconditional_same_direction'}
