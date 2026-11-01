import numpy as np
import pandas as pd
from core import DEFAULTS
from engine import BASE_SPECS, orb_signal, backtest, monte_carlo
from optimizer import apply_paper_slot, choose_anchor, local_variant


def sample_bars():
    # Cash session NY 09:30-16:00, con UTC DST explícito
    idx=pd.date_range('2026-06-01 09:30', '2026-06-25 16:00', freq='15min', tz='America/New_York')
    idx=idx[(idx.hour*60+idx.minute>=570)&(idx.hour*60+idx.minute<=960)].tz_convert('UTC')
    rng=np.random.default_rng(42)
    c=22000+np.cumsum(rng.normal(0,6,len(idx)))
    op=np.r_[c[0],c[:-1]]
    return pd.DataFrame({'Open':op,'High':np.maximum(op,c)+2,'Low':np.minimum(op,c)-2,'Close':c}, index=idx)


def test_orb_does_not_generate_pre_opening_range_signals():
    df=sample_bars()
    sig=orb_signal(df,30)
    ny=df.index.tz_convert('America/New_York')
    assert len(sig)==len(df)
    assert not np.any(sig[(ny.hour*60+ny.minute)<600])
    days=ny.date
    assert all(np.count_nonzero(sig[days==day])<=1 for day in set(days))


def test_isolated_backtest_and_mc():
    df=sample_bars()
    specs=apply_paper_slot(BASE_SPECS)
    cfg={**DEFAULTS,'funding_profile':'zero','daily_loss_pct':3.,'max_loss_pct':5.}
    full=backtest(df,specs,cfg)
    assert set(full['summary']['by_strategy'])=={'trend','reversion','breakout'}
    isolated=[]
    for family in ('trend','reversion','breakout'):
        solo=backtest(df,specs,cfg,active_families=(family,))
        assert all(t['strategy']==family for t in solo['trades'])
        assert len(solo['daily'])>=12
        result=monte_carlo(solo['daily'],cfg,repetitions=30,seed=44)
        assert result['available']
        isolated.append(result)
    assert len(isolated)==3


def test_local_optimizer_is_deterministic_and_paper_slot_stays_orb():
    anchor=choose_anchor([])
    a=local_variant(anchor,9,123)
    b=local_variant(anchor,9,123)
    assert a==b
    assert a['breakout']['mode']=='orb'
    assert a['breakout']['opening_minutes'] in (15,30,60)
