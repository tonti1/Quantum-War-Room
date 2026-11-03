"""Preregistered nested chronological validation entirely inside discovery TRAIN."""
import copy
import json
import os
import numpy as np
from temporal_split import futures_session_dates,split_by_sessions


PROTOCOL={'version':1,'outer_fractions':[.5,.75,1.], 'inner_train_fraction':.65,
          'embargo_sessions':1,'variants':6,'minimum_bars':200}


def embargo(frame):
    dates=futures_session_dates(frame.index)
    return frame.iloc[np.flatnonzero(dates!=dates[0])].copy() if len(frame) else frame


def folds(train):
    dates=futures_session_dates(train.index);sessions=np.unique(dates)
    cuts=[int(np.searchsorted(dates,sessions[int(len(sessions)*f)])) for f in (.5,.75)]
    return [(train.iloc[:a].copy(),embargo(train.iloc[a:b])) for a,b in zip(cuts,cuts[1:]+[len(train)])]


def optimize(train,specs,family,cfg,stop,runner,on_variant=None):
    from discovery_v4 import gates
    from scientific_research import uncertainty
    from experiment_archive import clean
    protocol=cfg.get('scientific_contract',{}).get('criteria',{}).get('nested_protocol')
    if protocol!=PROTOCOL:raise ValueError('Nested validation requires its preregistered protocol')
    criteria=cfg['scientific_contract']['criteria'];seed=cfg['scientific_contract']['seed']
    plan=folds(train)
    def enough_inner(data):
        if len(data)<400 or len(np.unique(futures_session_dates(data.index)))<4:return False
        cut,_=split_by_sessions(data,PROTOCOL['inner_train_fraction'])
        return min(cut,len(embargo(data.iloc[cut:])))>=PROTOCOL['minimum_bars']
    if not enough_inner(train) or any(not enough_inner(fit) or len(test)<PROTOCOL['minimum_bars'] for fit,test in plan):
        return {'specs':copy.deepcopy(specs),'approved_train':False,'score':0.,
                'reasons':['insufficient_nested_sample'],'training_reasons':['insufficient_nested_sample'],
                'base':{},'stress':{},'windows':[],'scope':'TRAIN_ONLY_NOT_OOS',
                'sensitivity':{'variants':0,'passing_variants':0,'scores':[]},
                'nested_validation':{'protocol':PROTOCOL,'folds':[],'passed':False,
                                     'scope':'VALIDATION_NOT_FOR_HYPOTHESIS_FEEDBACK'}}
    completed=0
    def evaluate(data,candidate,label,cost):
        if stop():raise InterruptedError('Nested validation interrupted')
        os.environ['QWR_BACKTEST_STAGE']='V4.3 '+label+' cost '+str(cost)
        effective={**cfg,**{k:float(cfg.get(k,0))*cost for k in
            ('spread_points','slippage_points','commission_roundtrip_usd_per_lot')}}
        return runner(data,candidate,effective,active_families=(family,))
    def select(data,label):
        nonlocal completed
        cut,_=split_by_sessions(data,PROTOCOL['inner_train_fraction'])
        fit=data.iloc[:cut];validation=embargo(data.iloc[cut:])
        if min(len(fit),len(validation))<PROTOCOL['minimum_bars']:raise ValueError('Insufficient nested inner sample')
        choices=[]
        for scale in (.8,1.,1.2):
            for risk in (.5,1.):
                candidate=copy.deepcopy(specs)
                candidate[family]['formula']['threshold']=min(10.,max(.01,specs[family]['formula']['threshold']*scale))
                candidate[family]['risk_multiplier']=risk
                evidence=[evaluate(block,candidate,label+' '+phase,cost)['summary']
                          for phase,block in (('inner train',fit),('inner validation',validation)) for cost in (1,2)]
                reasons=sorted(set(reason for summary in evidence for reason in gates(summary,cfg)))
                score=min(s['total_pnl_usd']/max(.5,abs(s['max_drawdown_pct'])) for s in evidence)-len(json.dumps(candidate[family]['formula']))*.01
                choices.append({'specs':candidate,'score':score,'approved_train':not reasons,'reasons':reasons,
                                'base':evidence[0],'stress':evidence[1],'windows':evidence,'scope':'TRAIN_ONLY_NOT_OOS'})
                completed+=1
                if on_variant:on_variant(completed)
        eligible=[c for c in choices if c['approved_train']]
        chosen=copy.deepcopy(max(eligible or choices,key=lambda c:c['score']))
        chosen['sensitivity']={'variants':6,'passing_variants':len(eligible),'scores':[c['score'] for c in choices]}
        if len(eligible)<3:
            chosen['approved_train']=False;chosen['reasons']=sorted(set(chosen['reasons']+['parameter_instability']))
        return chosen
    outer=[];reasons=[]
    for number,(fit,test) in enumerate(plan,1):
        if len(test)<PROTOCOL['minimum_bars']:raise ValueError('Insufficient nested outer sample')
        selected=select(fit,'fold '+str(number))
        if not selected['approved_train']:reasons.append('inner_selection_failed')
        # Freeze before examining either outer cost scenario. Never choose by outer PnL.
        for cost in (1,2):
            evaluated=evaluate(test,selected['specs'],'outer validation '+str(number),cost)
            inference=uncertainty([r['pnl'] for r in evaluated.get('daily',[])],criteria,seed+number)
            rejected=gates(evaluated['summary'],cfg)
            if not inference['passed']:rejected.append(inference.get('reason','uncertainty_or_multiplicity_not_passed'))
            reasons.extend(rejected)
            outer.append({'fold':number,'cost':cost,'train_end':str(fit.index[-1]),'start':str(test.index[0]),
                          'end':str(test.index[-1]),'selected_spec':selected['specs'][family],
                          'summary':evaluated['summary'],'uncertainty':inference,'reasons':rejected})
    final=select(train,'final refit')
    final['training_reasons']=list(final['reasons'])
    final['nested_validation']={'protocol':PROTOCOL,'folds':outer,'passed':not reasons,
                                'scope':'VALIDATION_NOT_FOR_HYPOTHESIS_FEEDBACK'}
    final['reasons']=sorted(set(final['reasons']+reasons))
    final['approved_train']=final['approved_train'] and not reasons
    return clean(final)
