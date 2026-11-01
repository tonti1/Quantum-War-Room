"""Regresiones V2.8: cobertura sin fuga, memoria acotada y contadores honestos."""
import os
import pandas as pd
from validation_plan import recommend_walkforward, describe_coverage
from core import DEFAULTS
import core


def make_frame(sessions,begin='2024-01-02'):
    days=pd.bdate_range(begin,periods=sessions)
    idx=pd.DatetimeIndex([d for day in days for d in [day+pd.Timedelta(hours=14),day+pd.Timedelta(hours=15)]]).tz_localize('UTC')
    return pd.DataFrame({'Open':1.0,'High':1.2,'Low':.8,'Close':1.1},index=idx)


def test_single_day_never_becomes_year():
    frame=make_frame(1)
    info=describe_coverage(frame)
    assert info['sessions']==1
    assert recommend_walkforward(frame,DEFAULTS)['available'] is False


def test_78_sessions_only_diagnostic():
    frame=make_frame(78)
    result=recommend_walkforward(frame,DEFAULTS)
    assert result['type']=='sessions'
    assert result['evidence_level'].startswith('DIAGNÓSTICO')
    assert result['max_folds']==2


def test_3_annual_years_without_return_peeking():
    days=[]
    for y in (2021,2022,2023):
        days.extend(pd.bdate_range(f'{y}-02-01',periods=180))
    idx=pd.DatetimeIndex([d for day in days for d in [day+pd.Timedelta(hours=14),day+pd.Timedelta(hours=15)]]).tz_localize('UTC')
    frame=pd.DataFrame({'Open':1.0,'High':1.2,'Low':.8,'Close':1.1},index=idx)
    r=recommend_walkforward(frame,DEFAULTS)
    assert r['type']=='annual'
    assert r['config']['wfa_test_start_year']==2023
    # Cambiar retornos jamás debe modificar qué fechas se seleccionan.
    altered=frame.copy();altered['Close']*=200
    assert recommend_walkforward(altered,DEFAULTS)['config']==r['config']


def test_counters_are_persistent_and_job_specific(monkeypatch,tmp_path):
    monkeypatch.setattr(core,'DB',tmp_path/'counter_test.db')
    core.initialize()
    assert core.get_backtest_counters('mission')['total']==0
    core.increment_backtests('mission',3)
    core.increment_backtests('another',2)
    assert core.get_backtest_counters('mission')=={'total':5,'job':3}
    assert core.get_backtest_counters('another')=={'total':5,'job':2}


def test_memory_summary_never_opens_holdout(monkeypatch):
    import research_memory
    monkeypatch.setattr(research_memory,'get_jobs',lambda limit=60:[{'id':'past','status':'COMPLETADO'}])
    monkeypatch.setattr(research_memory,'get_trials',lambda jid:[{
        'attempt':1,'score':100.0,'metrics':'{"base":{"total_pnl_usd":25,"by_strategy":{}}}',
    }])
    summary=research_memory.memory_brief('current')
    assert summary[0]['development_only_pnl_usd']==25
    assert 'holdout_pnl' not in summary[0]
    assert 'development_only_best_attempt' in summary[0]
