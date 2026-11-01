import json
import time
import numpy as np
import pandas as pd
import core
import worker
from engine import BASE_SPECS, backtest, monte_carlo


def sample(n=1600):
    times=pd.date_range('2026-01-01',periods=n,freq='15min',tz='UTC')
    rng=np.random.default_rng(9)
    close=24500+np.cumsum(rng.normal(0,9,n))
    op=np.r_[close[0],close[:-1]]
    return pd.DataFrame({'Open':op,'High':np.maximum(close,op)+2,
        'Low':np.minimum(close,op)-2,'Close':close},index=times)


def test_mc_adds_plot_samples_and_master_proxy():
    days=[{'pnl':260 if d%4 else -100,'adverse':-150} for d in range(45)]
    cfg={**core.DEFAULTS,'target_pct':1.}
    r=monte_carlo(days,cfg,repetitions=90,seed=5)
    assert len(r['sample_paths'])==40
    assert len(r['final_capital_sample'])==90
    assert 'master_proxy' in r
    assert r['master_proxy']['evaluation_passes']>=0


def test_summary_contains_per_strategy_metrics():
    r=backtest(sample(),BASE_SPECS,core.DEFAULTS)
    for strat in ('trend','reversion','breakout'):
        stats=r['summary']['by_strategy'][strat]
        assert 'expectancy_usd' in stats and 'win_rate_pct' in stats
        assert stats['trades']>=0


def test_job_finished_at_freezes_clock(monkeypatch,tmp_path):
    monkeypatch.setattr(core,'DB',tmp_path/'db.sqlite')
    job=core.new_job('dummy.csv',core.DEFAULTS,'demo')
    assert core.get_job(job)['finished_at'] is None
    core.update_job(job,status='COMPLETADO')
    finished=core.get_job(job)['finished_at']
    assert finished is not None and finished <=time.time()
    core.update_job(job,stage='Informe disponible')
    assert core.get_job(job)['finished_at']==finished


def test_report_three_hypotheses_and_obsidian(monkeypatch,tmp_path):
    monkeypatch.setattr(core,'DB',tmp_path/'db.sqlite')
    reports=tmp_path/'reports';reports.mkdir()
    obs=tmp_path/'vault'
    monkeypatch.setenv('OBSIDIAN_VAULT_PATH',str(obs))
    monkeypatch.setattr(worker,'REPORTS',reports)
    data=sample()
    target=tmp_path/'sample.csv';data.to_csv(target,index_label='datetime')
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**k:BASE_SPECS)
    cfg={**core.DEFAULTS,'max_attempts':1,'mc_runs':30}
    job=core.new_job(target,cfg,'simulado')
    worker.run(job)
    assert core.get_job(job)['status']=='COMPLETADO'
    assert core.get_job(job)['finished_at']
    record=json.loads((reports/f'{job}_resultado.json').read_text())
    assert set(record['hypotheses'])=={'trend','reversion','breakout'}
    for family in ('trend','reversion','breakout'):
        assert (reports/f'{job}_hipotesis_{family}.md').is_file()
        assert (obs/'Quantum War Room'/job/f'{job}_hipotesis_{family}.md').is_file()


def test_community_source_selection(monkeypatch,tmp_path):
    monkeypatch.setattr(core,'DB',tmp_path/'db.sqlite')
    reports=tmp_path/'reports';reports.mkdir()
    monkeypatch.setattr(worker,'REPORTS',reports)
    path=tmp_path/'cached_community.csv'
    df=sample()
    df.to_csv(path,index_label='datetime')
    def fake_fetch():
        return path,df
    monkeypatch.setattr(worker,'community_snapshot',fake_fetch)
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**k:BASE_SPECS)
    cfg={**core.DEFAULTS,'max_attempts':1,'mc_runs':20}
    job=core.new_job(core.COMMUNITY_SOURCE,cfg,'demo')
    worker.run(job)
    assert core.get_job(job)['status']=='COMPLETADO'
    assert core.get_job(job)['data_path']==str(path)
