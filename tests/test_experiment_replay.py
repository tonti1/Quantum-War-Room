import json
import subprocess
import sys
import numpy as np
import pandas as pd
import pytest
import core
import engine
import experiment_archive as archive
from lab_runtime import job_context


def experiment(tmp_path):
    idx=pd.date_range('2025-01-01',periods=1500,freq='15min',tz='UTC')
    x=20000+np.random.default_rng(41).normal(0,3,len(idx)).cumsum()
    frame=pd.DataFrame({'Open':x,'High':x+5,'Low':x-5,'Close':x},index=idx)
    job=core.new_job('synthetic',core.DEFAULTS,'mock')
    with job_context(job):
        result=engine.backtest(frame,engine.BASE_SPECS,core.DEFAULTS)
        again=engine.backtest(frame,engine.BASE_SPECS,core.DEFAULTS)
    with core.connect() as db:
        rows=db.execute('SELECT experiment_id FROM experiment_manifests').fetchall()
        assert len(rows)==1
    assert archive.digest(result)==archive.digest(again)
    assert core.get_backtest_counters(job)['job']==1
    manifest=archive.export_bundle(core.DB,rows[0][0],tmp_path/'bundle')
    return manifest,job


def test_offline_replay_and_markdown(tmp_path,monkeypatch):
    path,job=experiment(tmp_path)
    import socket
    monkeypatch.setattr(socket.socket,'connect',lambda *a:pytest.fail('network forbidden'))
    before=core.get_backtest_counters(job)
    report=tmp_path/'audit.md'
    result=archive.replay(path,report)
    assert result['passed'] and all(result['checks'].values())
    assert report.exists()
    assert core.get_backtest_counters(job)==before


@pytest.mark.parametrize('failure',['altered_data','missing_data','altered_manifest','version'])
def test_reject_invalid_inputs(tmp_path,monkeypatch,failure):
    path,_=experiment(tmp_path)
    data=path.parent/'dataset.json'
    if failure=='altered_data':data.write_text('{}')
    if failure=='missing_data':data.unlink()
    if failure=='altered_manifest':path.write_text('{}')
    if failure=='version':monkeypatch.setattr(archive,'versions',lambda:{'engine':'different'})
    with pytest.raises((ValueError,FileNotFoundError)):archive.replay(path)


def test_holdout_never_exported(tmp_path,monkeypatch):
    path,_=experiment(tmp_path)
    record=json.loads(path.read_text())
    record['protected_holdout']=True
    path.write_text(archive.encode(record))
    (path.parent/'manifest.sha256').write_text(archive.digest(record))
    with pytest.raises(ValueError,match='holdout'):archive.replay(path)


def test_cli_separate_process(tmp_path):
    path,_=experiment(tmp_path)
    child=subprocess.run([sys.executable,'reproduce.py','run',str(path)],capture_output=True,text=True,timeout=30)
    assert child.returncode==0,child.stderr
    assert json.loads(child.stdout)['passed']


def test_comparison_detects_changed_trades_and_metrics(tmp_path,monkeypatch):
    path,_=experiment(tmp_path)
    original=engine._backtest_impl
    def changed(*args,**kwargs):
        result=original(*args,**kwargs)
        result['trades'].append({'unexpected':'trade'})
        result['summary']['total_pnl_usd']+=1
        return result
    monkeypatch.setattr(engine,'_backtest_impl',changed)
    result=archive.replay(path)
    assert not result['passed']
    assert not result['checks']['operations']
    assert not result['checks']['total_pnl_usd']


def test_archive_checkpoint_and_counter_roll_back_together():
    import sqlite3
    request={'job_id':'rollback'}
    with core.connect() as db:
        db.execute("CREATE TRIGGER fail_ledger BEFORE INSERT ON counter_ledger BEGIN SELECT RAISE(ABORT,'disk failure'); END")
    with pytest.raises(sqlite3.IntegrityError):archive.commit('id',request,{}, {'summary':{}})
    with core.connect() as db:
        assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM durable_checkpoints').fetchone()[0]==0
        db.execute('DROP TRIGGER fail_ledger')
    assert core.get_backtest_counters()['total']==0
    archive.commit('id',request,{}, {'summary':{}})
    archive.commit('id',request,{}, {'summary':{}})
    assert core.get_backtest_counters('rollback')=={'total':1,'job':1}
