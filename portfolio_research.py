"""Read-only pre-portfolio diagnostics, never a trading or holdout executor."""
import itertools
import numpy as np
from strategy_independence import assess


def prepare(records,capital=100000.,max_signal_correlation=.8,max_trade_overlap=.5,max_pnl_correlation=.6):
    if not np.isfinite(capital) or capital<=0:raise ValueError('Invalid capital')
    if not 0<=max_signal_correlation<1 or not 0<=max_trade_overlap<1:raise ValueError('Invalid dependence thresholds')
    diagnostic=assess(records,max_pnl_correlation)
    reasons=list(diagnostic['reasons']);pairs=[]
    if len(records)!=3:return {**diagnostic,'ready':False}
    for a,b in itertools.combinations(records,2):
        sa=a.get('signals',{});sb=b.get('signals',{});times=sorted(set(sa)&set(sb))
        correlation=None
        if len(times)<200:reasons.append('insufficient_aligned_signals')
        else:
            x=np.array([sa[t] for t in times],float);y=np.array([sb[t] for t in times],float)
            if not np.isfinite(x).all() or not np.isfinite(y).all() or min(np.std(x),np.std(y))<=1e-12:reasons.append('undefined_signal_dependence')
            else:
                correlation=float(np.corrcoef(x,y)[0,1])
                if abs(correlation)>max_signal_correlation:reasons.append('signal_dependence')
        ta={tuple(t) for t in a.get('trades',[])};tb={tuple(t) for t in b.get('trades',[])}
        overlap=len(ta&tb)/len(ta|tb) if ta|tb else None
        if min(len(ta),len(tb))<8:reasons.append('insufficient_operations')
        elif overlap>max_trade_overlap:reasons.append('operation_overlap')
        pairs.append({'a':a['id'],'b':b['id'],'signal_correlation':correlation,'trade_jaccard':overlap})
    days=sorted(set.intersection(*(set(r['daily']) for r in records)))
    pnl=np.array([sum(r['daily'][day] for r in records)/3 for day in days])
    equity=capital+np.r_[0,pnl.cumsum()];peaks=np.maximum.accumulate(equity)
    return {'ready':not reasons,'reasons':sorted(set(reasons)),'dependence':diagnostic,'signal_operations':pairs,
            'fixed_weights':[1/3]*3,'net_pnl':float(pnl.sum()),'daily_close_drawdown_pct':float(np.max((peaks-equity)/peaks)*100),
            'scope':'EXPLORATORY_PREPARATION_NOT_INDEPENDENCE_PROOF_NO_HOLDOUT_NO_FUNDING_CERTIFICATION'}
