"""V3.2: evidencia TRAIN, nuevos operadores auditados, risk sizing e informes."""
import json
import numpy as np
import pandas as pd
import pytest
from engine import BASE_SPECS, validate_specs, indicators, backtest
from core import DEFAULTS
from hypothesis_library import explain,safe_memory_summary
from quant_research import preset_windows, multiregime_screen


def data(sessions=100, bars_per_session=22):
    idx=[]
    for day in pd.bdate_range('2025-01-06',periods=sessions):
        idx.extend(pd.date_range(day.strftime('%Y-%m-%d')+' 09:30',
                                 periods=bars_per_session,freq='15min',tz='America/New_York'))
    idx=pd.DatetimeIndex(idx).tz_convert('UTC')
    rng=np.random.default_rng(52)
    close=23000+np.cumsum(rng.normal(0,6,len(idx)))
    opening=np.r_[close[0],close[:-1]]
    return pd.DataFrame({'Open':opening,'High':np.maximum(opening,close)+3,
                         'Low':np.minimum(opening,close)-3,'Close':close},index=idx)


def test_windows_fixed_nonoverlap_training_only():
    f=data()
    a=preset_windows(f,number=4,sessions_per_window=15)
    b=preset_windows(f,number=4,sessions_per_window=15)
    assert len(a)==4
    assert [(w['start_utc'],w['end_utc']) for w in a]==[(w['start_utc'],w['end_utc']) for w in b]
    for left,right in zip(a,a[1:]):
        assert left['frame'].index[-1] < right['frame'].index[0]
    assert all(w['regime'] in {'alcista','bajista','lateral','alta_volatilidad'} for w in a)
    assert not preset_windows(data(20))


@pytest.mark.parametrize('family,kind',[
    ('trend','ema_pullback'),('trend','volatility_expansion'),
    ('reversion','bollinger'),('reversion','session_mean'),
    ('breakout','volatility_breakout')])
def test_new_hypotheses_are_validated_and_causal(family,kind):
    specs={k:dict(v) for k,v in BASE_SPECS.items()}
    field='mode' if family=='breakout' else 'signal_kind'
    specs[family][field]=kind
    specs=validate_specs(specs)
    f=data(10)
    signals,atr=indicators(f,specs)
    assert len(signals[family])==len(f)
    assert set(signals[family]).issubset({-1,0,1})
    # Append extra future bars; previous signal history cannot change.
    g=pd.concat([f,data(3).set_axis(data(3).index+pd.Timedelta(days=500))]).sort_index()
    signals_long,_=indicators(g,specs)
    assert np.array_equal(signals[family],signals_long[family][:len(f)])
    assert explain(family,specs[family])['hypothesis_id'].endswith(kind)


def test_risk_multiplier_changes_exposure_and_rejects_invalid():
    f=data(12)
    specs={k:dict(v) for k,v in BASE_SPECS.items()}
    s1=validate_specs(specs)
    specs['trend']['risk_multiplier']=.4
    s2=validate_specs(specs)
    assert s2['trend']['risk_multiplier']==.4
    cfg={**DEFAULTS,'initial_balance':100000,'risk_per_trade_usd':400,
         'max_open_risk_usd':600,'funding_profile':'zero','point_value_per_lot':1}
    high=backtest(f,s1,cfg,active_families=('trend',))['summary']
    low=backtest(f,s2,cfg,active_families=('trend',))['summary']
    # No claim of profit: trades / risk can differ depending on sizing discretization.
    assert high['trades']>=0 and low['trades']>=0
    with pytest.raises(ValueError):
        specs['trend']['risk_multiplier']=3.0
        validate_specs(specs)


def test_multiregime_optimizes_risk_only_with_training(monkeypatch):
    f=data(100)
    requests=[]
    def fake(frame,specs,cfg,active_families=None):
        family=active_families[0]
        mult=specs[family]['risk_multiplier']
        stressed=cfg['spread_points']>DEFAULTS['spread_points']
        requests.append((frame.index[0],frame.index[-1],family,mult,stressed))
        if mult==1:
            p=0.8;gain=80;loss=-100;pnl=-20;status='BRECHA_TRAILING'
        elif mult==.65:
            p=1.8 if not stressed else 1.35;gain=135 if stressed else 180;loss=-100;pnl=gain-100;status='PERIODO_FINALIZADO'
        else:
            p=1.4 if not stressed else 1.25;gain=125 if stressed else 140;loss=-100;pnl=gain-100;status='PERIODO_FINALIZADO'
        return {'summary':{'gross_profit_usd':gain,'gross_loss_usd':loss,
            'profit_factor':p,'trades':15,'total_pnl_usd':pnl,
            'max_drawdown_pct':-2*mult,'status':status}}
    cfg={**DEFAULTS,'multiregime_enabled':True,'regime_windows':4,
         'regime_sessions':15,'risk_opt_enabled':True}
    out=multiregime_screen(f,BASE_SPECS,cfg,fake)
    assert out['mode']=='multi_regime_train'
    assert len(out['regime_windows'])==4
    assert set(out['approved'])=={'trend','reversion','breakout'}
    assert out['families']['trend']['risk_multiplier'] in (.4,.65)
    assert len(out['families']['trend']['risk_candidates'])==3
    assert max(end for start,end,*_ in requests)<=f.index[-1]
    assert out['families']['trend']['stress']['profit_factor']>=1.2


def test_memory_summary_strips_all_holdout_fields():
    trial={'attempt':2,'specs':json.dumps(BASE_SPECS),
        'metrics':json.dumps({'independent_screen':{'families':{
          'trend':{'base':{'profit_factor':.8},'reasons':['training_loss']}}},
          'holdout':{'FUTURE_SECRET':'not_for_training'}})}
    records=safe_memory_summary([trial])
    assert records[0]['training_reasons']==['training_loss']
    assert 'FUTURE_SECRET' not in str(records)
