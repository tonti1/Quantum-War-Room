"""V2.9: probar decisiones sin fabricar resultados OOS ni Monte Carlo."""
import json
import numpy as np
import pandas as pd
from temporal_split import split_by_sessions, futures_session_dates
from strategy_screen import screen_independent, recent_training_sessions
from research_lessons import failure_ledger
from engine import BASE_SPECS, backtest
from core import DEFAULTS


def bars(n=1400):
    idx=pd.date_range('2026-02-02',periods=n,freq='15min',tz='UTC')
    rng=np.random.default_rng(57)
    close=22200+np.cumsum(rng.normal(0,18,n))
    op=np.r_[close[0],close[:-1]]
    return pd.DataFrame({'Open':op,'High':np.maximum(op,close)+8,
                         'Low':np.minimum(op,close)-8,'Close':close},index=idx)


def test_session_split_does_not_cut_calendar_day():
    frame=bars()
    cut,meta=split_by_sessions(frame,development_fraction=.8)
    a=futures_session_dates(frame.index[cut-1:cut])[0]
    b=futures_session_dates(frame.index[cut:cut+1])[0]
    assert a<b and cut>0 and cut<len(frame)
    assert meta['dev_sessions']>=2


def test_split_requires_multiple_sessions():
    import pytest
    frame=bars().iloc[:4]
    with pytest.raises(ValueError,match='sesiones'):
        split_by_sessions(frame)


def test_screen_rejects_pf_and_produces_structured_reasons():
    data=bars()
    def fake(_frame,_specs,cfg,active_families=None):
        family=active_families[0]
        good=family=='trend'
        summary={'status':'PERIODO_FINALIZADO','total_pnl_usd':300 if good else -200,
          'trades':40,'profit_factor':1.5 if good else .7,'max_drawdown_pct':-1.5}
        return {'summary':summary}
    result=screen_independent(data,BASE_SPECS,DEFAULTS,run_backtest=fake)
    assert result['approved']==['trend']
    assert 'pf_base_inferior_1_20' in result['families']['breakout']['reasons']
    assert result['families']['trend']['approved_train']


def test_breach_contains_timestamp_threshold_and_position_context():
    frame=bars()
    cfg={**DEFAULTS,'funding_profile':'zero','max_loss_pct':5,
          'daily_loss_pct':.01,'risk_per_trade_usd':3000,'max_open_risk_usd':5500}
    result=backtest(frame,BASE_SPECS,cfg)
    if result['summary']['status'].startswith('BRECHA'):
        evidence=result['summary']['breach_evidence']
        assert evidence['timestamp_utc']
        assert 'daily_floor_usd' in evidence
        assert isinstance(evidence['open_positions'],list)
    else:
        assert result['summary']['breach_evidence'] is None


def test_failure_ledger_never_opens_oos():
    trial={'attempt':1,'specs':json.dumps(BASE_SPECS),
       'metrics':json.dumps({'base':{'status':'BRECHA_DIARIA',
        'breach_evidence':{'timestamp_utc':'2026-03-04T12:00Z'},
        'by_strategy':{'trend':{'profit_factor':.8,'pnl_usd':-10}}},
        'holdout':{'future_secret':987}})}
    output=failure_ledger([trial])
    assert 'PF' in ' '.join(output[0]['training_failures'])
    assert 'future_secret' not in str(output)


def test_screen_recent_train_only():
    f=bars(14000)
    reduced=recent_training_sessions(f,45)
    assert reduced.index.max()==f.index.max()
    assert len(reduced)<=len(f)


def test_csv_mixed_dst_offsets_normalizes_to_utc():
    from core import normalize_data
    raw=pd.DataFrame({'datetime':['2026-03-06 09:30:00-0500','2026-03-09 09:30:00-0400'],
                      'open':[20000,20100],'high':[20002,20102],
                      'low':[19998,20098],'close':[20001,20101]})
    out=normalize_data(raw,min_rows=2)
    assert str(out.index.tz)=='UTC'
    assert str(out.index[0].hour)=='14' and str(out.index[1].hour)=='13'
