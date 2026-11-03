import copy
import numpy as np
import pandas as pd
import pytest
import core
import discovery_v4 as discovery
from nested_walkforward import folds,optimize,PROTOCOL


def frame():
    index=pd.date_range('2025-01-01',periods=6000,freq='15min',tz='UTC')
    x=20000+np.random.default_rng(8).normal(0,3,len(index)).cumsum()
    return pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},index=index)


def test_nested_selection_is_frozen_before_outer_results():
    from scientific_research import preregister,demo_hypothesis
    data=frame();spec=discovery.scientific_demo_specs(1,'trend',[])
    cfg={**core.DEFAULTS,'nested_walkforward':True,'scientific_max_hypotheses':1,'max_drawdown_strategy_pct':4}
    contract=preregister('nested',1,demo_hypothesis(),spec['trend']['formula'],cfg,'data')
    assert contract['criteria']['planned_tests']==80
    calls=[]
    outer_starts={test.index[0] for _,test in folds(data)}
    def runner(data,spec,cfg,active_families):
        calls.append((data.index[0],data.index[-1],copy.deepcopy(spec)))
        bad=data.index[0] in outer_starts
        return {'summary':{'profit_factor':.5 if bad else 1.5,'trades':100,'total_pnl_usd':-10 if bad else 100,
                           'max_drawdown_pct':-1,'status':'OK'},'daily':[{'pnl':-1 if bad else 1}]*40}
    result=optimize(data,spec,'trend',{**cfg,'scientific_contract':contract},lambda:False,runner)
    assert len(calls)==76 and not result['approved_train']
    assert result['nested_validation']['protocol']==PROTOCOL
    assert 'nonpositive_net_pnl' in result['reasons']
    assert 'nonpositive_net_pnl' not in discovery.training_context(result)['reasons']
    assert 'nested_validation' not in discovery.training_context(result)
    for fold in result['nested_validation']['folds']:
        assert pd.Timestamp(fold['train_end'])<pd.Timestamp(fold['start'])
    for first,second in zip(result['nested_validation']['folds'][::2],result['nested_validation']['folds'][1::2]):
        assert first['selected_spec']==second['selected_spec']


def test_nested_real_engine_interruption_resume(tmp_path,monkeypatch):
    import engine
    data=tmp_path/'synthetic.csv';frame().to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'scientific_v41':True,'scientific_v42':True,'v4_pipeline':True,'nested_walkforward':True,
         'max_attempts':1,'max_requests':0,'scientific_max_hypotheses':1,'max_drawdown_strategy_pct':4,'scientific_cpu_seconds':360}
    job=core.new_job(data,cfg,'mock');real=engine._backtest_impl;calls=[]
    def interrupt(*a,**kw):
        calls.append(1)
        if len(calls)==3:raise OSError('simulated process interruption')
        return real(*a,**kw)
    monkeypatch.setattr(engine,'_backtest_impl',interrupt)
    discovery.run(job,discovery.scientific_demo_specs)
    assert core.get_job(job)['status']=='PAUSADO'
    with core.connect() as db:previous=[tuple(r) for r in db.execute('SELECT * FROM experiment_manifests')]
    assert len(previous)==2
    monkeypatch.setattr(engine,'_backtest_impl',real)
    result=discovery.run(job,lambda *a:pytest.fail('duplicate Gemini proposal'))
    assert core.get_job(job)['status']=='COMPLETADO'
    assert result[0]['nested_validation']['folds']
    with core.connect() as db:
        current=[tuple(r) for r in db.execute('SELECT * FROM experiment_manifests')]
    assert len(current)==76 and all(row in current for row in previous)
    discovery.run(job,lambda *a:pytest.fail('duplicate proposal'))
    with core.connect() as db:assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==76
    from experiment_archive import export_bundle,replay
    assert replay(export_bundle(core.DB,current[0][0],tmp_path/'bundle'))['passed']


def test_short_sample_is_scientific_rejection_not_technical_pause(tmp_path):
    data=tmp_path/'short.csv';frame().iloc[:1800].to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'scientific_v41':True,'scientific_v42':True,'v4_pipeline':True,'nested_walkforward':True,
         'max_attempts':1,'max_requests':0,'scientific_max_hypotheses':1,'max_drawdown_strategy_pct':4}
    job=core.new_job(data,cfg,'mock')
    result=discovery.run(job,discovery.scientific_demo_specs)
    assert core.get_job(job)['status']=='COMPLETADO'
    assert not result[0]['approved_train'] and result[0]['reasons']==['insufficient_nested_sample']
    with core.connect() as db:assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==0
