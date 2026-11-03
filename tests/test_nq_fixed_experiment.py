import numpy as np
import pandas as pd
import pytest
import core
import experiment_nq_m1 as experiment


def dataset(tmp_path,poison=False):
    starts=pd.date_range('2023-01-01 14:30',periods=600,freq='D',tz='UTC')
    dates=pd.DatetimeIndex([t+pd.Timedelta(minutes=m) for t in starts for m in range(10)])
    x=15000+np.random.default_rng(33).normal(0,2,len(dates)).cumsum()
    frame=pd.DataFrame({'datetime':dates,'open':x,'high':x+3,'low':x-3,'close':x})
    if poison:
        frame=frame.astype({'open':object,'high':object,'low':object,'close':object})
        frame.loc[2880:,['open','high','low','close']]='SEALED_DO_NOT_PARSE'
    path=tmp_path/'input.csv';frame.to_csv(path,index=False)
    return path


def test_price_reader_excludes_original_forward_and_holdout(tmp_path):
    source=dataset(tmp_path,True)
    audit=experiment.prepare(source,tmp_path/'experiment')
    assert audit['price_rows_audited']==2880
    assert audit['original_train_sessions']==288
    assert audit['nonfinite_ohlc']==0


def test_fixed_experiment_recovery_replay_and_vault(tmp_path,monkeypatch):
    from google import genai
    monkeypatch.setattr(genai,'Client',lambda *a,**kw:pytest.fail('real API'))
    source=dataset(tmp_path);destination=tmp_path/'experiment'
    experiment.prepare(source,destination)
    import engine
    real=engine._backtest_impl;calls=[]
    def fail(*a,**kw):
        calls.append(1)
        if len(calls)==3:raise OSError('interrupted')
        return real(*a,**kw)
    monkeypatch.setattr(engine,'_backtest_impl',fail)
    with pytest.raises(OSError):experiment.run(destination)
    with core.connect() as db:before=[tuple(r) for r in db.execute('SELECT * FROM experiment_manifests')]
    assert len(before)==2
    monkeypatch.setattr(engine,'_backtest_impl',real)
    result=experiment.run(destination)
    assert result['api_calls']==0 and not result['original_holdout_evaluated']
    assert len(result['experiments'])==10 and result['replay']['passed']
    assert result['candidate'] and len(result['evidence'])==8
    with core.connect() as db:after=[tuple(r) for r in db.execute('SELECT * FROM experiment_manifests')]
    assert all(row in after for row in before)
    assert experiment.run(destination)['experiments']==result['experiments']
    with core.connect() as db:assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==10
