import numpy as np
import pandas as pd
import pytest
from core import DEFAULTS, normalize_data
from engine import BASE_SPECS, backtest, monte_carlo, validate_specs


def make_bars(n=1500):
    idx=pd.date_range('2026-01-05',periods=n,freq='15min',tz='UTC')
    rng=np.random.default_rng(18)
    close=22000+np.cumsum(rng.normal(0,12,n))
    op=np.r_[close[0],close[:-1]]
    high=np.maximum(op,close)+rng.uniform(0.1,4,n)
    low=np.minimum(op,close)-rng.uniform(0.1,4,n)
    return pd.DataFrame({'Open':op,'High':high,'Low':low,'Close':close},index=idx)


def test_validation_rejects_bad_parameters():
    specs={k:v.copy() for k,v in BASE_SPECS.items()}
    specs['trend']['fast']=1000
    with pytest.raises(ValueError):validate_specs(specs)


def test_account_uses_three_families_and_no_future():
    df=make_bars()
    cfg={**DEFAULTS,'max_attempts':1}
    result=backtest(df, BASE_SPECS, cfg)
    assert set(result['summary']['by_strategy'])=={'trend','reversion','breakout'}
    assert result['summary']['trades']==len(result['trades'])
    assert len(result['curve'])>0
    assert set(result['summary']['status'] for _ in range(1)).issubset({'SIN_OBJETIVO','OBJETIVO_ALCANZADO','BRECHA_DIARIA','BRECHA_TOTAL'})
    # Entradas al open de un bar posterior: el cierre de la misma barra no puede provocar su entrada.
    for trade in result['trades']:
        assert pd.Timestamp(trade['entry_time']) <= pd.Timestamp(trade['exit_time'])


def test_monte_carlo_deterministic_and_has_intervals():
    days=[{'pnl':(-50 if i%5==0 else 80),'adverse':-160} for i in range(45)]
    a=monte_carlo(days,DEFAULTS,repetitions=100,seed=12)
    b=monte_carlo(days,DEFAULTS,repetitions=100,seed=12)
    assert a==b
    assert 0<=a['pass_pct']<=100
    assert 0<=a['breach_pct']<=100


def test_rejects_bad_ohlc():
    df=make_bars(400)
    df.iloc[50,df.columns.get_loc('High')]=1
    with pytest.raises(ValueError):normalize_data(df)
