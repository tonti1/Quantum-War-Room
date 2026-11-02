import copy
import json
import numpy as np
import pandas as pd
import pytest
import core
import math_dsl as dsl
from discovery_v4 import run,demo_specs,optimize,gates


def frame():
    idx=pd.date_range('2025-01-01',periods=1200,freq='15min',tz='UTC')
    x=20000+np.random.default_rng(7).normal(0,3,len(idx)).cumsum()
    return pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},index=idx)


def formula():return demo_specs(1,'trend',[])['trend']['formula']


def test_causal_composite_expression_and_no_future_dependency():
    data=frame();f=formula()
    original=dsl.evaluate(data,f)
    changed=data.copy();changed.iloc[700:]*=2
    pd.testing.assert_series_equal(original.iloc[:700],dsl.evaluate(changed,f).iloc[:700])
    pd.testing.assert_series_equal(original.iloc[:700],dsl.evaluate(data.iloc[:700],f))
    assert np.isfinite(dsl.signal(data,f)).all()


@pytest.mark.parametrize('expression',[
    {'op':'__import__','args':[]}, {'op':'field','name':'future_Close'},
    {'op':'const','value':float('inf')},
    {'op':'lag','window':-1,'args':[{'op':'field','name':'Close'}]},
    {'op':'div','args':[{'op':'const','value':1},{'op':'const','value':0}]},
    {'op':'and','args':[{'op':'const','value':1},{'op':'const','value':2}]},
])
def test_invalid_and_unsafe_expressions_rejected(expression):
    with pytest.raises(ValueError):dsl.validate({'version':4,'expression':expression,'threshold':.5})


def test_commutative_normalization_and_budget():
    f={'version':4,'threshold':.5,'expression':{'op':'add','args':[{'op':'field','name':'Close'},{'op':'const','value':1}]}}
    g=copy.deepcopy(f);g['expression']['args'].reverse()
    assert dsl.identity(f)==dsl.identity(g)
    for _ in range(12):f['expression']={'op':'neg','args':[f['expression']]}
    with pytest.raises(ValueError):dsl.validate(f)


def test_dynamic_zero_and_nonfinite_input():
    f={'version':4,'threshold':.5,'expression':{'op':'div','args':[{'op':'field','name':'Close'},{'op':'sub','args':[{'op':'field','name':'Close'},{'op':'field','name':'Close'}]}]}}
    assert not dsl.signal(frame(),f).any()
    bad=frame();bad.iloc[0,0]=float('inf')
    with pytest.raises(ValueError):dsl.evaluate(bad,formula())


def test_optimizer_is_bounded_and_train_only():
    train=frame().iloc[:800];seen=[]
    def fake(data,specs,cfg,active_families):
        seen.append((data.index.max(),cfg['spread_points']))
        return {'summary':{'profit_factor':1.3,'trades':20,'total_pnl_usd':20,'max_drawdown_pct':-1,'status':'OK'}}
    result=optimize(train,demo_specs(1,'trend',[]),'trend',core.DEFAULTS,runner=fake)
    assert result['approved_train']
    assert len(seen)==36
    assert all(end<=train.index[-1] for end,_ in seen)
    assert set(cost for _,cost in seen)=={2,4}
    assert gates({'profit_factor':1.19,'trades':100,'total_pnl_usd':100,'max_drawdown_pct':-1}, {'min_profit_factor':1.0})


def test_discovery_resume_memory_vault_and_offline_replay(tmp_path):
    from research_registry import get_candidates
    from experiment_archive import export_bundle,replay
    source=tmp_path/'synthetic.csv';frame().to_csv(source,index_label='datetime')
    job=core.new_job(source,{**core.DEFAULTS,'max_attempts':1,'max_requests':0},'mock')
    calls=[]
    def generator(*args):calls.append(1);return demo_specs(*args)
    first=run(job,generator)
    assert core.get_job(job)['status']=='COMPLETADO'
    second=run(job,lambda *a:pytest.fail('Repeated generation'))
    assert first==second and calls==[1]
    assert core.get_job(job)['requests']==0
    assert get_candidates()
    with core.connect() as db:
        identifier=db.execute('SELECT experiment_id FROM experiment_manifests LIMIT 1').fetchone()[0]
        assert not db.execute("SELECT 1 FROM durable_checkpoints WHERE operation LIKE '%holdout%'").fetchone()
    path=export_bundle(core.DB,identifier,tmp_path/'bundle')
    assert replay(path)['passed']
    assert (core.REPORTS/f'{job}_v4.md').exists()


def test_gemini_structured_transport_uses_quota_and_checkpoint(monkeypatch):
    import worker
    from google import genai
    from types import SimpleNamespace
    from lab_runtime import job_context
    seen=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kw):
            assert 'Maximum 64 nodes' in kw['contents']
            seen.append(1)
            return SimpleNamespace(text=json.dumps(demo_specs(1,'trend',[])))
    monkeypatch.setattr(genai,'Client',Client)
    monkeypatch.setenv('GEMINI_API_KEY','mock-no-network')
    job=core.new_job('synthetic',core.DEFAULTS,'mock')
    with job_context(job):
        monkeypatch.setenv('QWR_CURRENT_ATTEMPT','1')
        first=worker.gemini_propose('mock',[],1,{'dsl_v4':True})
        again=worker.gemini_propose('mock',[],1,{'dsl_v4':True})
    assert first==again and seen==[1]
    assert core.get_job(job)['requests']==1


def test_failures_inform_next_hypothesis_and_no_holdout(tmp_path):
    from temporal_split import split_by_sessions
    data=frame();source=tmp_path/'data.csv';data.to_csv(source,index_label='datetime')
    job=core.new_job(source,{**core.DEFAULTS,'max_attempts':2,'max_requests':0},'mock')
    seen=[]
    def generate(attempt,family,feedback):
        seen.append(copy.deepcopy(feedback))
        if attempt==1:return {'arbitrary_code':'not allowed'}
        return demo_specs(attempt,family,feedback)
    result=run(job,generate)
    assert result[0]['reasons'] and seen[1][0]['reasons']
    pivot,_=split_by_sessions(data)
    with core.connect() as db:
        manifests=[json.loads(row[0]) for row in db.execute('SELECT manifest_json FROM experiment_manifests')]
    assert manifests
    assert all(pd.Timestamp(m['window']['end'])<data.index[pivot] for m in manifests)
    assert all(not m['protected_holdout'] for m in manifests)


def test_v4_engine_integrity_error_is_not_scientific_rejection(tmp_path,monkeypatch):
    import discovery_v4
    source=tmp_path/'data.csv';frame().to_csv(source,index_label='datetime')
    job=core.new_job(source,{**core.DEFAULTS,'max_attempts':2,'max_requests':0},'mock')
    def corrupt(*a,**kw):raise ValueError('Archive integrity mismatch')
    monkeypatch.setattr(discovery_v4,'optimize',corrupt)
    assert run(job,demo_specs)==[]
    assert core.get_job(job)['status']=='PAUSADO'
    assert discovery_v4.memory('v4:'+job,'1') is None
