"""Ten explicitly hand-authored scientific SDK fixtures, not Gemini research."""
import copy
import json
import argparse
from pathlib import Path
from engine import BASE_SPECS,FAMILIES
from scientific_research import demo_hypothesis
from math_dsl import validate


def proposals():
    def field(name):return {'op':'field','name':name}
    def op(name,*args,window=None):
        node={'op':name,'args':list(args)}
        if window is not None:node['window']=window
        return node
    close=field('Close');r=op('return',close,window=1)
    sigma=op('std',r,window=20);lag=op('lag',r,window=1)
    vol_ratio=op('div',sigma,op('mean',sigma,window=100))
    normalized=op('div',r,sigma)
    catalog={
        'A':[
            ('standardized_reversal',op('neg',op('zscore',r,window=60)),
             'Standardized one-bar return surprises reverse at the next executable open.'),
            ('drift_to_dispersion',op('div',op('mean',r,window=20),sigma),
             'A trailing positive mean relative to return dispersion predicts continuation.'),
            ('serial_sign_projection',op('div',op('mul',op('corr',r,lag,window=40),lag),sigma),
             'Lag-one serial dependence times the previous return predicts the next direction.'),
            ('relative_level_reversion',op('neg',op('div',op('sub',close,op('mean',close,window=30)),op('std',close,window=30))),
             'Relative displacement from a trailing price mean reverses after costs.'),
            ('lag_covariance_ratio',op('div',op('cov',r,op('lag',r,window=3),window=60),op('mean',op('mul',r,r),window=60)),
             'Lag-three return covariance normalized by trailing second moment predicts direction.')],
        'B':[
            ('volatility_weighted_continuation',op('mul',normalized,vol_ratio),
             'Return continuation strengthens when recent volatility exceeds its trailing baseline.'),
            ('quiet_regime_reversal',op('neg',op('div',normalized,vol_ratio)),
             'Mean reversion strengthens when recent volatility is below its trailing baseline.'),
            ('volatility_change_predictability',op('div',op('diff',op('log',sigma),window=1),op('std',op('log',sigma),window=40)),
             'A standardized increase in log volatility predicts positive next-bar returns; reject if absent.'),
            ('range_scaled_log_drift',op('div',op('diff',op('log',close),window=30),op('mean',op('div',op('sub',field('High'),field('Low')),close),window=30)),
             'Log-price drift scaled by trailing relative range predicts continuation.'),
            ('volatility_cluster_body',op('mul',op('corr',op('abs',r),op('lag',op('abs',r),window=1),window=60),op('div',op('sub',close,field('Open')),op('sub',field('High'),field('Low')))),
             'Volatility persistence conditions the predictive direction of the signed within-bar return.')],
        'C':[]}
    result={}
    for lab,items in catalog.items():
        result[lab]=[]
        for mechanism,expression,hypothesis in items:
            specs=copy.deepcopy(BASE_SPECS);contracts={}
            formula=validate({'version':4,'expression':expression,'threshold':.3})
            for family in FAMILIES:
                specs[family].update({'mode' if family=='breakout' else 'signal_kind':'formula','formula':copy.deepcopy(formula)})
                contracts[family]={**demo_hypothesis(),'mathematical_family':mechanism,'hypothesis':hypothesis,
                    'rationale':'Hand-authored falsifiable fixture of '+mechanism+'; no claim of academic provenance or advantage.',
                    'frequency':'NQ M1; causal trailing windows and next-open execution.',
                    'failure_modes':'No predictive dependence, unstable regime, sparse signals, costs exceeding returns.'}
            result[lab].append({**specs,'scientific_hypotheses':contracts})
    return result


def entropy_formula():
    """Falsifiable composition, not a claim of worldwide novelty or an edge."""
    r={'op':'return','window':1,'args':[{'op':'field','name':'Close'}]}
    rms={'op':'sqrt','args':[{'op':'mean','window':20,'args':[{'op':'mul','args':[r,r]}]}]}
    expression={'op':'mul','args':[
        {'op':'sub','args':[{'op':'const','value':1},{'op':'sign_entropy','window':20,'args':[r]}]},
        {'op':'div','args':[r,rms]}]}
    return validate({'version':4,'expression':expression,'threshold':.3})


def scientific_proposals():
    from scientific_proposal import POLICY
    output={lab:[] for lab in ('A','B','C')}
    for lab,items in proposals().items():
        family={'A':'trend','B':'reversion','C':'breakout'}[lab]
        for item in items:
            output[lab].append({'version':5,'research_lab':lab,
                'hypothesis':item['scientific_hypotheses'][family],
                'formula':item[family]['formula'],'execution_policy_id':POLICY})
    hypothesis={**demo_hypothesis(),'mathematical_family':'entropy_conditioned_return',
                'hypothesis':'Lower trailing sign entropy strengthens return continuation after costs.',
                'rationale':'Scale the dimensionless return/RMS score by one minus empirical ternary sign entropy.',
                'assumptions':'Returns are dimensionless; this statistical entropy is not physical temperature or proof of thermodynamic laws.',
                'failure_modes':'Reject if net costs erase returns, dependence is unstable, or uncertainty is insufficient.'}
    output['B'].insert(0,{'version':5,'research_lab':'B','hypothesis':hypothesis,
                         'formula':entropy_formula(),'execution_policy_id':POLICY})
    return output


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--scientific-contract',action='store_true');a=p.parse_args()
    with a.output.open('x',encoding='utf-8') as handle:json.dump(scientific_proposals() if a.scientific_contract else proposals(),handle,indent=2)
