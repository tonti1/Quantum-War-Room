import json
import numpy as np
import pandas as pd
from funding_profiles import apply_profile


def test_full_mission_report_has_joint_and_three_standalone_mcs(tmp_path, monkeypatch):
    import core, worker
    monkeypatch.setattr(core,'DB',tmp_path/'state.db')
    monkeypatch.setattr(worker,'REPORTS',tmp_path)
    monkeypatch.setattr(worker,'gemini_propose',lambda *args,**kwargs:worker.BASE_SPECS)
    monkeypatch.setattr(worker,'export_obsidian',lambda *args,**kwargs:None)
    monkeypatch.setattr(worker,'save_figures',lambda *args,**kwargs:[])
    rng=np.random.default_rng(13)
    idx=pd.date_range('2026-05-01',periods=2400,freq='15min',tz='UTC')
    cl=22000+np.cumsum(rng.normal(0,6,len(idx)))
    op=np.r_[cl[0],cl[:-1]]
    path=tmp_path/'bars.csv'
    pd.DataFrame({'datetime':idx,'Open':op,'High':np.maximum(op,cl)+2,
                  'Low':np.minimum(op,cl)-2,'Close':cl}).to_csv(path,index=False)
    cfg={**core.DEFAULTS,**apply_profile('zero'),'research_mode':'fixed','max_attempts':2,
         'max_requests':1,'python_candidates_per_idea':6,'mc_runs':20,'max_runtime_minutes':10}
    job=core.new_job(path,cfg,'mock-model')
    worker.run(job)
    final=core.get_job(job)
    assert final['status']=='COMPLETADO'
    assert final['attempts']==2
    assert final['requests']==0  # mock proposal does not dispatch an API request
    data=json.loads((tmp_path/f'{job}_resultado.json').read_text())
    assert set(data['standalone'])=={'trend','reversion','breakout'}
    assert 'monte_carlo' in data
    assert data['specs']['breakout']['mode']=='orb'
    assert 'resumen' not in data  # JSON estructurado, no texto inventado
    md=(tmp_path/f'{job}_reporte.md').read_text()
    assert 'Experimentos en aislamiento' in md
    for family in data['standalone']:
        assert (tmp_path/f'{job}_hipotesis_{family}.md').exists()
