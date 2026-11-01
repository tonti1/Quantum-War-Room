"""V3.1: las estrategias descartadas NO acceden al holdout ni WFA por accidente."""
import json
import numpy as np
import pandas as pd
import pytest
import core
import worker
from engine import BASE_SPECS
from optimizer import diversify_failed_hypotheses


def bars(tmp_path, sessions=95):
    idx=[]
    for day in pd.bdate_range('2025-01-06',periods=sessions):
        idx.extend(pd.date_range(day.strftime('%Y-%m-%d')+' 09:30',periods=22,freq='15min',tz='America/New_York'))
    idx=pd.DatetimeIndex(idx).tz_convert('UTC')
    close=21000+np.cumsum(np.random.default_rng(39).normal(0,3,len(idx)))
    path=tmp_path/'history.csv'
    pd.DataFrame({'datetime':idx,'Open':np.r_[close[0],close[:-1]],
                  'High':np.maximum(close,np.r_[close[0],close[:-1]])+2,
                  'Low':np.minimum(close,np.r_[close[0],close[:-1]])-2,'Close':close}).to_csv(path,index=False)
    return path


def setup(tmp_path,monkeypatch,attempts=2,**extra):
    monkeypatch.setattr(core,'DB',tmp_path/'memory.sqlite')
    monkeypatch.setattr(worker,'REPORTS',tmp_path)
    monkeypatch.setattr(worker,'gemini_propose',lambda *args,**kwargs:BASE_SPECS)
    monkeypatch.setattr(worker,'export_obsidian',lambda *args,**kwargs:None)
    monkeypatch.setattr(worker,'save_figures',lambda *args,**kwargs:[])
    config={**core.DEFAULTS,'funding_profile':'zero','max_attempts':attempts,
            'max_requests':1,'research_mode':'fixed','mc_runs':20,
            'max_runtime_minutes':10,**extra}
    job=core.new_job(bars(tmp_path),config,'mock-model')
    return job


def test_rejections_skip_heavy_wfa_holdout_and_real_monte_carlo(tmp_path,monkeypatch):
    job=setup(tmp_path,monkeypatch,attempts=3)
    def fake_screen(*args,**kwargs):
        # Forces an explicit rejection irrespective of the random sample.
        x={'approved_train':False,'reasons':['pf_base_inferior_1_20'],
           'base':{'trades':0,'profit_factor':0,'total_pnl_usd':-20,'max_drawdown_pct':-1,'status':'PERIODO_FINALIZADO'},
           'stress':{'trades':0,'profit_factor':0,'total_pnl_usd':-40,'max_drawdown_pct':-1,'status':'PERIODO_FINALIZADO'}}
        return {'approved':[],'families':{f:x for f in worker.FAMILIES}}
    monkeypatch.setattr(worker,'screen_independent',fake_screen)
    monkeypatch.setattr(worker,'robustness',lambda *a,**k:pytest.fail('Robustez TRAIN completa ejecutada a pesar de prefiltro rechazado'))
    monkeypatch.setattr(worker,'evaluate_walk_forward',lambda *a,**k:pytest.fail('WFA ejecutado sobre descartadas'))
    # Avoid accidental opening of holdout: the only backtests allowed end within development.
    real_bt=worker.backtest
    highest=[]
    def observe_bt(frame,*a,**kw):
        highest.append(frame.index.max())
        return real_bt(frame,*a,**kw)
    monkeypatch.setattr(worker,'backtest',observe_bt)
    worker.run(job)
    assert core.get_job(job)['status']=='COMPLETADO'
    assert core.get_job(job)['attempts']==3
    records=core.get_trials(job)
    assert all(json.loads(t['metrics'])['stage_gate']=='RECHAZADO_PREFILTRO' for t in records)
    report=json.loads((tmp_path/f'{job}_resultado.json').read_text())
    assert not report['research_gate']['final_holdout_opened']
    assert report['walk_forward']['skipped_by_gate']
    assert not report['monte_carlo']['available']
    assert all(t < pd.Timestamp(report['data']['end_utc']) for t in highest)


def test_final_attempt_prefers_training_eligible_over_high_score():
    rows=[{'attempt':1,'metrics':json.dumps({'independent_screen':{'approved':[]},'passes_screen':False}),'score':5000},
          {'attempt':2,'metrics':json.dumps({'independent_screen':{'approved':['trend']},'passes_screen':True}),'score':10}]
    assert worker.choose_final_attempt(rows)['attempt']==2


def test_signal_diversification_stays_in_valid_dsl():
    a=diversify_failed_hypotheses(BASE_SPECS,4,2)
    b=diversify_failed_hypotheses(BASE_SPECS,4,3)
    assert a['trend']['signal_kind']=='intraday_momentum'
    assert b['trend']['signal_kind']=='ema_cross'
    assert a['breakout']['mode']!=b['breakout']['mode']


def test_api_budget_fallback_keeps_python_research(tmp_path,monkeypatch):
    job=setup(tmp_path,monkeypatch,attempts=3,python_candidates_per_idea=1)
    calls=[]
    def fake_api(*a,**k):
        calls.append(1)
        return BASE_SPECS
    monkeypatch.setattr(worker,'gemini_propose',fake_api)
    worker.run(job)
    assert core.get_job(job)['status']=='COMPLETADO'
    assert core.get_job(job)['attempts']==3
    assert len(calls)==1
    assert core.get_job(job)['requests']==0  # proposals mocked; no network request
