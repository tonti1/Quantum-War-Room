import json
import numpy as np
import pandas as pd
import pytest

from funding_profiles import apply_profile


@pytest.mark.parametrize('mode,expected',[('until_preliminary',1),('fixed',3)])
def test_research_cycle_can_stop_at_candidate_or_run_full_budget(mode,expected,monkeypatch,tmp_path):
    import core, worker
    monkeypatch.setattr(core,'DB',tmp_path/'state.db')
    monkeypatch.setattr(worker,'REPORTS',tmp_path)
    monkeypatch.setattr(worker,'gemini_propose',lambda *args,**kwargs:worker.BASE_SPECS)
    monkeypatch.setattr(worker,'safe_final',lambda *args,**kwargs:None)
    monkeypatch.setattr(worker,'monte_carlo',lambda *args,**kwargs:{'available':False})
    def fake_robustness(*args,**kwargs):
        return {'base':{'summary':{'trades':100,'total_pnl_usd':1000.},'daily':[], 'curve':[]},
                'adverse_summary':{'total_pnl_usd':700.},'passes_screen':True,'score':10.}
    monkeypatch.setattr(worker,'robustness',fake_robustness)
    # La nueva compuerta requiere aprobación individual antes de valorar robustez.
    monkeypatch.setattr(worker,'screen_independent',lambda *a,**kw:{'approved':list(worker.FAMILIES),'families':{},'none_approved':False})
    idx=pd.date_range('2026-01-01',periods=1600,freq='15min',tz='UTC')
    close=20000+np.cumsum(np.random.default_rng(4).normal(0,2,len(idx)))
    file=tmp_path/'prices.csv'
    pd.DataFrame({'datetime':idx,'Open':close,'High':close+2,
                  'Low':close-2,'Close':close}).to_csv(file,index=False)
    cfg={**core.DEFAULTS,**apply_profile('zero'), 'research_mode':mode,
         'max_attempts':3,'max_requests':3,'max_runtime_minutes':30,'mc_runs':30}
    job=core.new_job(file,cfg,'fake-gemini')
    worker.run(job)
    j=core.get_job(job)
    assert j['status']=='COMPLETADO'
    assert j['attempts']==expected
    assert len(core.get_trials(job))==expected
