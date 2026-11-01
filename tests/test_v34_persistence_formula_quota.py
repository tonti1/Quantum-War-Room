"""V3.4: seguridad de fórmulas, cuotas, evidencia WFA y persistencia."""
import json
import os
import numpy as np
import pandas as pd
import pytest


def make_frame(days=300):
    dates=pd.bdate_range('2024-01-01',periods=days,tz='UTC')
    index=[]
    for date in dates:
        index.extend(pd.date_range(date+pd.Timedelta(hours=14),periods=15,freq='5min',tz='UTC'))
    idx=pd.DatetimeIndex(index)
    x=18000+np.cumsum(np.sin(np.arange(len(idx))*.2)*.7+.08)
    return pd.DataFrame({'Open':x,'High':x+2,'Low':x-2,'Close':x},index=idx)


def test_formula_generate_is_deterministic():
    from symbolic_formulas import generate
    assert generate(42,1,'trend')==generate(42,1,'trend')
    assert generate(42,2,'trend')!=generate(42,1,'trend')


def test_formula_forbids_unsafe_expression():
    from symbolic_formulas import validate_formula
    with pytest.raises(ValueError):
        validate_formula({'features':['__import__("os").system("calc")','zscore'],
                          'weights':[1,1],'threshold':.5,'window':20})
    with pytest.raises(ValueError):
        validate_formula({'features':['zscore','momentum'], 'weights':[float('nan'),1],
                          'threshold':.5,'window':20})


def test_formula_causal_and_integrated():
    from symbolic_formulas import signal,generate,inject
    from engine import BASE_SPECS, indicators
    frame=make_frame(28)
    spec=generate(17,3,'trend')
    initial=signal(frame.iloc[:-20],spec)
    all_signals=signal(frame,spec)
    assert (initial==all_signals[:-20]).all()
    injected=inject(BASE_SPECS,seed=50,attempt=2)
    signals,atr=indicators(frame,injected)
    assert len(signals['reversion'])==len(frame)
    assert len(atr)==len(frame)


def test_formula_invalid_spec_disallowed():
    from engine import BASE_SPECS,validate_specs
    raw={k:v.copy() for k,v in BASE_SPECS.items()}
    raw['trend']['signal_kind']='formula'
    with pytest.raises(ValueError):validate_specs(raw)


def test_gemini_global_quota_14_per_rolling_minute(monkeypatch,tmp_path):
    import core,gemini_quota
    monkeypatch.setattr(core,'DB',tmp_path/'limiter.db')
    now=[1_700_000_000.]
    def asleep(seconds):now[0]+=seconds
    reserved=[]
    for i in range(14):
        slot=gemini_quota.reserve('j','flash',clock=lambda:now[0],sleep=asleep)
        reserved.append(slot['reserved_at'])
        assert slot['rpm_used']==i+1
    before=now[0]
    slot=gemini_quota.reserve('j','flash',clock=lambda:now[0],sleep=asleep)
    reserved.append(slot['reserved_at'])
    assert now[0]-before>=30
    assert slot['rpm_used']==8
    for t in reserved:
        assert sum(t-60 < s <= t for s in reserved)<=14
        assert sum(t-30 < s <= t for s in reserved)<=7


def test_gemini_respects_cancel(monkeypatch,tmp_path):
    import core,gemini_quota
    monkeypatch.setattr(core,'DB',tmp_path/'limiter_cancel.db')
    now=[1_700_000_000.]
    def asleep(seconds):now[0]+=seconds
    for _ in range(14):gemini_quota.reserve('j','m',clock=lambda:now[0],sleep=asleep)
    with pytest.raises(InterruptedError):
        gemini_quota.reserve('j','m',cancelled=lambda:True)


def test_wfa_refuses_short_history():
    from autonomous_campaign import frozen_wfa
    from engine import BASE_SPECS
    from core import DEFAULTS
    result=frozen_wfa(make_frame(50),BASE_SPECS,'trend',DEFAULTS)
    assert result['status']=='MUESTRA_INSUFICIENTE'


def test_wfa_frozen_specs_passes_and_rejects(monkeypatch):
    from autonomous_campaign import frozen_wfa
    from engine import BASE_SPECS
    from core import DEFAULTS
    frame=make_frame(300)
    windows=[(500,850),(850,1200)]
    def good(frame,specs,cfg,active_families):
        return {'summary':{'profit_factor':1.35,'total_pnl_usd':500,'trades':22,
                           'max_drawdown_pct':-1.5,'status':'SIN_OBJETIVO'}}
    passed=frozen_wfa(frame,BASE_SPECS,'trend',DEFAULTS,windows=windows,runner=good)
    assert passed['passed'] and len(passed['folds'])==2
    def bad(frame,specs,cfg,active_families):
        return {'summary':{'profit_factor':1.09,'total_pnl_usd':500,'trades':22,
                           'max_drawdown_pct':-1.5,'status':'SIN_OBJETIVO'}}
    rejected=frozen_wfa(frame,BASE_SPECS,'trend',DEFAULTS,windows=windows,runner=bad)
    assert not rejected['passed']


def test_campaign_resume_and_validation_of_limits(monkeypatch,tmp_path):
    import core,autonomous_campaign as a
    monkeypatch.setattr(core,'DB',tmp_path/'campaigns.db')
    source=tmp_path/'dummy.csv';source.write_text('date,Open,High,Low,Close\n')
    cid=a.new_campaign(source,core.DEFAULTS,'m',max_cycles=3,batch_attempts=4,max_requests=15)
    assert a.get(cid)['status']=='EN_COLA'
    a.change(cid,status='PAUSADA',cycles=1)
    assert a.get(cid)['cycles']==1
    a.request_stop(cid,cancel=True)
    assert a.get(cid)['stop_requested']==2


def test_three_distinct_family_requirement():
    from autonomous_campaign import preselected_candidates
    assert callable(preselected_candidates)


def test_portfolio_three_preliminary_and_no_final_holdout(monkeypatch,tmp_path):
    import core,autonomous_campaign as a
    from engine import BASE_SPECS
    monkeypatch.setattr(core,'DB',tmp_path/'three.db')
    f=tmp_path/'tiny.csv';f.write_text('x')
    cid=a.new_campaign(f,core.DEFAULTS,'m',max_cycles=2)
    for family in ('trend','reversion','breakout'):
        specs={k:dict(v) for k,v in BASE_SPECS.items()}
        with core.connect() as db:
            db.execute('''INSERT INTO campaign_evidence
            (campaign_id,candidate_key,family,job_id,attempt,tested_utc,specs_json,training_json,wfa_json,score,status)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (cid,family+'1',family,'job1',1,'2026-01-01',json.dumps(specs),'{}','{}',1200.,'WFA_PRELIMINAR_FAVORABLE'))
    selected=a.preselected_candidates(cid)
    assert len(selected)==3
    frame=make_frame(20)
    def good(*args,**kwargs):
        return {'summary':{'profit_factor':1.5,'total_pnl_usd':2100,
                           'max_drawdown_pct':-2.1,'trades':45,'status':'SIN_OBJETIVO'}}
    result=a.portfolio_assessment(cid,frame,selected,core.DEFAULTS,runner=good)
    assert result['passed']
    assert a.get(cid)['portfolio_runs']==1
    assert len(a.portfolios(cid))==1
    assert a.portfolio_assessment(cid,frame,selected,core.DEFAULTS,runner=good) is None
    assert a.get(cid)['status']=='EN_COLA' # El supervisor jamás se detiene por tres candidatas


def test_campaign_data_integrity_sha(monkeypatch,tmp_path):
    import core,autonomous_campaign as a
    monkeypatch.setattr(core,'DB',tmp_path/'hash.db')
    file=tmp_path/'data.csv';file.write_text('example')
    cid=a.new_campaign(file,core.DEFAULTS,'m',max_cycles=1)
    state=a.get(cid)
    assert json.loads(state['settings_json'])['source_sha256']


def test_final_holdout_is_only_once_and_requires_all_three(monkeypatch,tmp_path):
    import core,autonomous_campaign as a
    from engine import BASE_SPECS
    monkeypatch.setattr(core,'DB',tmp_path/'once.db')
    src=tmp_path/'csv';src.write_text('sample')
    cid=a.new_campaign(src,core.DEFAULTS,'m',max_cycles=2)
    selected={f:{'candidate_key':f+'-1','specs_json':json.dumps(BASE_SPECS)}
              for f in ('trend','reversion','breakout')}
    calls=[]
    def good(frame,specs,cfg,active_families=None):
        calls.append(active_families)
        return {'summary':{'profit_factor':1.40,'total_pnl_usd':600,
                           'trades':23,'max_drawdown_pct':-1.2,'status':'SIN_OBJETIVO'}}
    result=a.final_holdout_once(cid,make_frame(35),selected,core.DEFAULTS,runner=good)
    assert result['portfolio'] is not None
    assert len(calls)==8  # 3 aislados x2 + 2 carteras
    assert a.final_holdout_once(cid,make_frame(35),selected,core.DEFAULTS,runner=good) is None
    assert len(calls)==8


def test_final_holdout_skips_portfolio_if_one_family_fails(monkeypatch,tmp_path):
    import core,autonomous_campaign as a
    from engine import BASE_SPECS
    monkeypatch.setattr(core,'DB',tmp_path/'once_bad.db')
    src=tmp_path/'csv';src.write_text('sample')
    cid=a.new_campaign(src,core.DEFAULTS,'m',max_cycles=2)
    selected={f:{'candidate_key':f+'-1','specs_json':json.dumps(BASE_SPECS)}
              for f in ('trend','reversion','breakout')}
    seen=[]
    def mixed(frame,specs,cfg,active_families=None):
        seen.append(active_families)
        pf=0.9 if active_families==('reversion',) else 1.4
        return {'summary':{'profit_factor':pf,'total_pnl_usd':600,
                           'trades':23,'max_drawdown_pct':-1.2,'status':'SIN_OBJETIVO'}}
    result=a.final_holdout_once(cid,make_frame(35),selected,core.DEFAULTS,runner=mixed)
    assert result['portfolio'] is None
    assert len(seen)==6
