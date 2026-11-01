"""Reproductions of audit findings, without external services or real data."""
import json
import sqlite3
import os
import pytest
import pandas as pd
import core
import autonomous_campaign as campaign


def test_connections_close_after_transaction():
    with core.connect() as db:
        db.execute('SELECT 1')
    with pytest.raises(sqlite3.ProgrammingError):
        db.execute('SELECT 1')


def test_nonfinite_ohlc_rejected():
    frame = pd.DataFrame({'datetime': pd.date_range('2025-01-01', periods=4, tz='UTC'),
                          'Open': 10., 'High': float('inf'), 'Low': 9., 'Close': 10.})
    with pytest.raises(ValueError):
        core.normalize_data(frame, min_rows=1)


def test_completed_cycle_survives_inspection_crash(tmp_path, monkeypatch):
    import worker
    src = tmp_path / 'bars.csv'
    src.write_text('placeholder')
    cid = campaign.new_campaign(src, core.DEFAULTS, 'mock', max_cycles=1)
    jid = core.new_job(src, core.DEFAULTS, 'mock')
    core.update_job(jid, status='COMPLETADO', requests=2)
    campaign.change(cid, current_job_id=jid)
    frame = pd.DataFrame({'Close': range(500)}, index=pd.date_range('2025-01-01', periods=500, freq='h', tz='UTC'))
    monkeypatch.setattr(campaign, 'load_data', lambda _: frame)
    monkeypatch.setattr(worker, 'run', lambda _: pytest.fail('Completed job must not rerun'))
    def crash(*args):
        raise RuntimeError('inspection crash')
    monkeypatch.setattr(campaign, 'inspect_completed', crash)
    with pytest.raises(RuntimeError, match='inspection crash'):
        campaign.run(cid)
    state = campaign.get(cid)
    assert state['cycles'] == 0
    assert state['current_job_id'] == jid
    monkeypatch.setattr(campaign, 'inspect_completed', lambda *a: 0)
    campaign.run(cid)
    state = campaign.get(cid)
    assert state['cycles'] == 1 and state['api_requests'] == 2
    assert state['current_job_id'] == ''


def test_worker_restores_context_and_marks_error(monkeypatch):
    import worker
    jid = core.new_job('missing.csv', core.DEFAULTS, 'mock')
    monkeypatch.setenv('QWR_ACTIVE_JOB_ID', 'outer')
    with pytest.raises(FileNotFoundError):
        worker.run(jid)
    assert os.environ['QWR_ACTIVE_JOB_ID'] == 'outer'
    assert core.get_job(jid)['status'] == 'ERROR'


def test_campaign_replay_is_not_oos():
    from engine import BASE_SPECS
    frame = pd.DataFrame({'Close': range(800)}, index=pd.date_range('2025-01-01', periods=800, freq='h', tz='UTC'))
    def good(*args, **kwargs):
        return {'summary': {'profit_factor': 1.5, 'total_pnl_usd': 50, 'trades': 30,
                            'max_drawdown_pct': -1, 'status': 'PERIODO_FINALIZADO'}}
    result = campaign.frozen_wfa(frame, BASE_SPECS, 'trend', core.DEFAULTS,
                                 windows=[(200,450),(450,750)], runner=good)
    assert result['status'] == 'REPLAY_TRAIN_FAVORABLE'
    assert result['independent_oos'] is False


def test_lock_excludes_second_process_and_releases():
    import subprocess, sys
    from lab_runtime import exclusive_run
    script = "from pathlib import Path; import core; core.DB=Path(%r); from lab_runtime import exclusive_run; from contextlib import ExitStack; s=ExitStack(); s.enter_context(exclusive_run('job','shared')); s.close()" % str(core.DB)
    with exclusive_run('job', 'shared'):
        child = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True)
        assert child.returncode != 0 and 'AlreadyRunning' in child.stderr
    child = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True)
    assert child.returncode == 0, child.stderr


def test_holdout_cannot_be_reopened_across_campaigns():
    from holdout_guard import claim
    frame = pd.DataFrame(index=pd.date_range('2025-01-01', periods=200, freq='h', tz='UTC'))
    assert claim('campaign-a', frame, ['a'])
    assert not claim('campaign-b', frame.iloc[20:], ['b'])
    assert not claim('mission-c', frame, ['c'])
    future = frame.set_axis(frame.index + pd.Timedelta(days=90))
    assert claim('future', future, ['d'])


def test_backtests_count_and_log_during_tests(monkeypatch):
    import engine
    from lab_runtime import job_context
    from research_registry import get_test_executions
    import numpy as np
    idx = pd.date_range('2025-01-01', periods=500, freq='15min', tz='UTC')
    x = 100 + np.sin(np.arange(500)/20)
    frame = pd.DataFrame({'Open':x,'High':x+1,'Low':x-1,'Close':x}, index=idx)
    jid = core.new_job('synthetic', core.DEFAULTS, 'mock')
    with job_context(jid):
        engine.backtest(frame, engine.BASE_SPECS, core.DEFAULTS)
    assert core.get_backtest_counters(jid) == {'total':1,'job':1}
    assert len(get_test_executions(jid)) == 1


def test_gemini_counts_only_dispatched_calls(monkeypatch):
    import worker, gemini_quota
    from google import genai
    from types import SimpleNamespace
    from lab_runtime import job_context
    jid = core.new_job('synthetic', core.DEFAULTS, 'mock')
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only-no-network')
    seen = []
    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs['http_options']['retry_options']['attempts'] == 1
            self.models = self
        def __enter__(self):return self
        def __exit__(self, *args):seen.append('closed')
        def generate_content(self, **kwargs):
            seen.append('sent')
            return SimpleNamespace(text=json.dumps(worker.BASE_SPECS))
    monkeypatch.setattr(genai, 'Client', FakeClient)
    with job_context(jid):
        worker.gemini_propose('mock', [], 1)
        assert core.get_job(jid)['requests'] == 1
        def cancelled(*a, **k):raise InterruptedError('cancelled')
        monkeypatch.setattr(gemini_quota, 'reserve', cancelled)
        with pytest.raises(InterruptedError):worker.gemini_propose('mock', [], 1)
    assert seen == ['sent','closed']
    assert core.get_job(jid)['requests'] == 1


def test_streamlit_dashboard_renders():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=30).run()
    assert not app.exception, str(app.exception)
    for page in ('Configuración','Memoria y bitácoras','Strategy Vault','Investigación autónoma'):
        app.radio(key='qwr_page').set_value(page).run()
        assert not app.exception, str(app.exception)


def test_supervisor_complete_synthetic_cycle(tmp_path, monkeypatch):
    import worker
    import numpy as np
    idx = pd.date_range('2025-01-01', periods=1500, freq='15min', tz='UTC')
    x = 20000 + np.cumsum(np.random.default_rng(12).normal(0,2,len(idx)))
    frame = pd.DataFrame({'Open':x,'High':x+3,'Low':x-3,'Close':x},index=idx)
    src=tmp_path/'source.csv'
    frame.to_csv(src,index_label='datetime')
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**k: worker.BASE_SPECS)
    cid=campaign.new_campaign(src,{**core.DEFAULTS,'mc_runs':10},'mock',max_cycles=1,batch_attempts=1)
    campaign.run(cid)
    state=campaign.get(cid)
    assert state['cycles']==1 and state['status']=='PAUSADA'
    assert core.get_jobs()[0]['status']=='COMPLETADO'
    assert core.get_backtest_counters()['total']>0
    assert (campaign.REPORTS/f'{cid}_resumen.md').exists()
    assert campaign.holdout_result(cid) is None


def test_holding_duration_consistent_for_all_entry_points(monkeypatch):
    import engine
    observed=[]
    def fake(df,specs,cfg,**kwargs):
        observed.append(cfg['hold_bars'])
        return {'summary':{}}
    monkeypatch.setattr(engine,'_backtest_impl',fake)
    frame=pd.DataFrame(index=pd.date_range('2025-01-01',periods=5,freq='5min',tz='UTC'))
    engine.backtest(frame,engine.BASE_SPECS,{**core.DEFAULTS,'hold_minutes':20})
    assert observed==[4]


def test_quota_wait_respects_job_deadline(monkeypatch):
    import worker
    from lab_runtime import job_context
    jid=core.new_job('synthetic',core.DEFAULTS,'mock')
    monkeypatch.setenv('GEMINI_API_KEY','test-only-no-network')
    with job_context(jid):
        monkeypatch.setenv('QWR_JOB_DEADLINE','0')
        with pytest.raises(InterruptedError):
            worker.gemini_propose('mock',[],1)
        assert worker.interrupted(jid)
    assert core.get_job(jid)['status']=='PAUSADO'
    assert core.get_job(jid)['requests']==0
