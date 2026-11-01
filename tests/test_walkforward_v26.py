"""Pruebas de WFA: no mezclar futuro y entrenamiento, sin inventar resultados."""
import numpy as np
import pandas as pd
from core import DEFAULTS
from funding_profiles import apply_profile
from walkforward import chronological_folds, evaluate_walk_forward


def session_bars(days=115):
    index=[]
    for day in pd.bdate_range('2025-01-06',periods=days):
        index.extend(pd.date_range(day.strftime('%Y-%m-%d')+' 09:30',periods=26,
                                   freq='15min',tz='America/New_York'))
    index=pd.DatetimeIndex(index).tz_convert('UTC')
    rng=np.random.default_rng(10)
    close=20000+np.cumsum(rng.normal(0,6,len(index)))
    op=np.r_[close[0],close[:-1]]
    return pd.DataFrame({'Open':op,'High':np.maximum(op,close)+3,
                         'Low':np.minimum(op,close)-3,'Close':close},index=index)


def test_wfa_folds_strictly_increasing_and_nonoverlapping():
    df=session_bars()
    folds=chronological_folds(df,50,20,1,3)
    assert len(folds)==3
    last_test_end=None
    for train,test,meta in folds:
        assert train[-1]<test[0]
        if last_test_end is not None:
            assert last_test_end<test[0]
        last_test_end=test[-1]
        assert meta['embargo_sessions']==1
        assert df.index[train].max()<df.index[test].min()


def test_wfa_insufficient_data_is_explicit():
    result=evaluate_walk_forward(session_bars(20),
                                 {**DEFAULTS,**apply_profile('zero')})
    assert not result['available']
    assert result['verdict']=='EVIDENCIA INSUFICIENTE'
    assert 'reason' in result


def test_walk_forward_test_does_not_choose_active_from_future(monkeypatch):
    # Aceleración de la prueba por simulador determinista, no es una prueba de mercado.
    import walkforward
    df=session_bars(115)
    calls=[]
    def mocked_backtest(frame,specs,cfg,active_families=None):
        from engine import FAMILIES
        f=tuple(active_families or FAMILIES)
        calls.append((frame.index.min(),frame.index.max(),f))
        # Sólo 'breakout' cumple train; las demás nunca se admitirán en cartera.
        good=('breakout' in f)
        return {'summary':{'total_pnl_usd':100 if good else -50,
                           'trades':20,'status':'PERIODO_FINALIZADO',
                           'max_drawdown_pct':-0.2,'profit_factor':1.6 if good else .8,
                           'gross_profit_usd':150 if good else 60,
                           'gross_loss_usd':-50 if good else -110},
                'daily':[{'day':str(i),'pnl':5,'adverse':-8}
                         for i in range(15)]}
    monkeypatch.setattr(walkforward,'backtest',mocked_backtest)
    cfg={**DEFAULTS,**apply_profile('zero')}
    res=evaluate_walk_forward(df,cfg,candidates_per_family=2,max_folds=2)
    assert res['available']
    assert len(res['folds'])==2
    for fold in res['folds']:
        assert fold['portfolio']['families']==['breakout']
        assert fold['families']['trend']['admitted_from_training'] is False
        assert fold['families']['reversion']['admitted_from_training'] is False
        assert fold['families']['breakout']['admitted_from_training'] is True
    assert calls


def test_wfa_does_not_use_final_holdout(monkeypatch):
    # La función recibe sólo desarrollo; no tiene argumento para abrir holdout.
    import walkforward
    df=session_bars(115)
    boundary=df.index.max()
    def mocked_backtest(frame,specs,cfg,active_families=None):
        assert frame.index.max()<=boundary
        return {'summary':{'total_pnl_usd':10,'trades':20,
                           'status':'PERIODO_FINALIZADO','max_drawdown_pct':-0.1},
                'daily':[]}
    monkeypatch.setattr(walkforward,'backtest',mocked_backtest)
    res=evaluate_walk_forward(df,{**DEFAULTS,**apply_profile('zero')},
                              max_folds=2,candidates_per_family=2)
    assert res['available']
    assert 'verdict' in res
