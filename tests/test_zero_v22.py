import json
import numpy as np
import pandas as pd
import pytest
from engine import backtest, monte_carlo, BASE_SPECS
from core import DEFAULTS
from research_reports import hypothesis_record, strategy_markdown


def cfg_zero():
    return {**DEFAULTS, 'funding_profile':'zero', 'daily_loss_pct':3.0,
            'max_loss_pct':5.0,'mc_horizon_days':40}


def market(n=1200):
    rng=np.random.default_rng(2)
    close=21000+np.cumsum(rng.normal(0,4,n))
    opening=np.r_[close[0],close[:-1]]
    times=pd.date_range('2025-01-01',periods=n,freq='15min',tz='UTC')
    return pd.DataFrame({'Open':opening,'High':np.maximum(close,opening)+1,
                         'Low':np.minimum(close,opening)-1,'Close':close},index=times)


def test_zero_has_no_evaluation_goal_and_follows_trailing_floor():
    result=backtest(market(),BASE_SPECS,cfg_zero())
    s=result['summary']
    assert s['funding_profile']=='zero'
    assert s['status'] in ('PERIODO_FINALIZADO','BRECHA_DIARIA','BRECHA_TRAILING','BRECHA_RIESGO_ABIERTO')
    assert s['trailing_floor_proxy_usd']>=95000
    assert s['trailing_floor_proxy_usd']<=100000
    assert s['status']!='OBJETIVO_ALCANZADO'


def test_zero_monte_carlo_does_not_claim_evaluation_probability():
    obs=[{'pnl':250 if i%3!=0 else -90,'adverse':-150} for i in range(50)]
    result=monte_carlo(obs,cfg_zero(),repetitions=60,seed=5)
    assert result['profile']=='zero'
    assert 0<=result['survival_pct']<=100
    assert 0<=result['partial_eligibility_pct']<=100
    assert result['runs']==60
    assert 'pass_pct' not in result


def test_obsidian_report_is_readable_working_paper():
    hypothesis=hypothesis_record('trend', BASE_SPECS['trend'],
        {'by_strategy':{'trend':{'trades':15,'pnl_usd':-30}}},None,None)
    md=strategy_markdown('demo123','trend',hypothesis,cfg=cfg_zero(),
        data_info={'source':'nq.csv','rows':1500},attempt=3)
    assert '> [!abstract]' in md
    assert '## 4. Resultados cuantitativos' in md
    assert 'No publicado' in md
    assert '| Indicador | Desarrollo | Costos ×2 | Holdout |' in md


def test_zero_worker_creates_reports_with_zero_metrics(monkeypatch,tmp_path):
    import json
    import core, worker
    monkeypatch.setattr(core,'DB',tmp_path/'state.db')
    reports=tmp_path/'reports';reports.mkdir()
    monkeypatch.setattr(worker,'REPORTS',reports)
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**kw:BASE_SPECS)
    vault=tmp_path/'vault'
    monkeypatch.setenv('OBSIDIAN_VAULT_PATH',str(vault))
    data=market(1600);file=tmp_path/'data.csv';data.to_csv(file,index_label='datetime')
    cfg={**cfg_zero(),'max_attempts':1,'mc_runs':30}
    job=core.new_job(file,cfg,'fake-gemini')
    worker.run(job)
    record=json.loads((reports/f'{job}_resultado.json').read_text('utf-8'))
    assert record['funding_profile']=='zero'
    assert 'survival_pct' in record['monte_carlo']
    paper=(vault/'Quantum War Room'/job/f'{job}_reporte.md').read_text('utf-8')
    assert 'FundingPips Zero' in paper
    assert 'Resumen' in paper
    assert '[[%s_hipotesis_trend' % job in paper


def test_report_svg_embeds_are_written_in_obsidian(monkeypatch,tmp_path):
    import core, worker
    monkeypatch.setattr(core,'DB',tmp_path/'d.db')
    reports=tmp_path/'reports';reports.mkdir()
    monkeypatch.setattr(worker,'REPORTS',reports)
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**kw:BASE_SPECS)
    vault=tmp_path/'vault'; monkeypatch.setenv('OBSIDIAN_VAULT_PATH',str(vault))
    dataset=tmp_path/'data.csv';market(1600).to_csv(dataset,index_label='datetime')
    job=core.new_job(dataset,{**cfg_zero(),'max_attempts':1,'mc_runs':25},'fake')
    worker.run(job)
    directory=vault/'Quantum War Room'/job
    main=(directory/f'{job}_reporte.md').read_text(encoding='utf-8')
    assert f'![[{job}_equity.svg]]' in main
    assert (directory/f'{job}_equity.svg').is_file()
    # V2.9 no fabrica trayectorias Monte Carlo cuando el prefiltro no admite familias.
    report=json.loads((reports/f'{job}_resultado.json').read_text('utf-8'))
    if report['monte_carlo'].get('available'):
        assert (directory/f'{job}_montecarlo.svg').is_file()
    else:
        assert report['monte_carlo']['reason']
