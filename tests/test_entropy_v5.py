import numpy as np
import pandas as pd
import pytest
import core
import math_dsl as dsl
from scientific_proposal import ScientificProposal,POLICY
from scientific_research import demo_hypothesis


def frame(values):
    x=np.array(values,dtype=float)
    return pd.DataFrame({'Open':x,'High':x+1,'Low':x-1,'Close':x},
        index=pd.date_range('2025-01-01',periods=len(x),freq='min',tz='UTC'))


def entropy(node,window=3):
    return {'version':4,'expression':{'op':'sign_entropy','window':window,'args':[node]},'threshold':.5}


def test_registry_matches_audited_types_windows_and_domains():
    registry=dsl.operator_registry()
    assert set(registry)==set(dsl.OPS)
    for name,record in registry.items():
        assert record['arity']==len(record['input_types'])==dsl.OPS[name]
        assert record['causality'] and record['domain'] and record['complexity']
        assert bool(record['window'])==(name in dsl.WINDOWS)
    assert registry['sign_entropy']['output_range']==[0,1]


def test_sign_entropy_known_distribution_prefix_causality_and_warmup():
    data=frame([100,101,100,100,101,100,100,101,100,100])
    formula=entropy({'op':'diff','window':1,'args':[{'op':'field','name':'Close'}]})
    score=dsl.evaluate(data,formula)
    assert score.iloc[:3].isna().all()
    np.testing.assert_allclose(score.iloc[3:],1.)
    prefix=dsl.evaluate(data.iloc[:7],formula)
    np.testing.assert_allclose(prefix,score.iloc[:7],equal_nan=True)
    future=frame([100,101,100,100,101,100,100,900,2,1000])
    np.testing.assert_allclose(dsl.evaluate(future,formula).iloc[:7],prefix,equal_nan=True)
    assert not dsl.signal(data.iloc[:3],formula).any()
    constant=entropy({'op':'const','value':2})
    assert (dsl.evaluate(data,constant).iloc[2:]==0).all()


def test_entropy_invalid_domains_and_future_windows_never_generate_signals():
    data=frame(np.arange(10)+100)
    bad_domain=entropy({'op':'log','args':[{'op':'const','value':-1}]})
    assert dsl.evaluate(data,bad_domain).isna().all()
    assert not dsl.signal(data,bad_domain).any()
    for window in (-1,0,1,257):
        with pytest.raises(ValueError):dsl.validate(entropy({'op':'field','name':'Close'},window))
    future=entropy({'op':'field','name':'Close'});future['expression']['center']=True
    with pytest.raises(ValueError):dsl.validate(future)


def test_nonlinear_entropy_model_backtests_and_archives(tmp_path):
    from research_fixtures import entropy_formula
    from engine import backtest
    from lab_runtime import job_context
    from experiment_archive import export_bundle,replay
    formula=entropy_formula()
    data=frame(20000+np.random.default_rng(12).normal(0,2,1600).cumsum())
    np.testing.assert_array_equal(dsl.signal(data.iloc[:800],formula),dsl.signal(data,formula)[:800])
    raw={'version':5,'research_lab':'B','hypothesis':demo_hypothesis(),
         'formula':formula,'execution_policy_id':POLICY}
    specs=ScientificProposal.parse(raw,'B').to_generic_execution()
    job=core.new_job('synthetic',core.DEFAULTS,'mock')
    with job_context(job):result=backtest(data,specs,core.DEFAULTS)
    assert result['summary']['trades']>0
    assert set(result['summary']['by_strategy'])=={specs['_strategy_id']}
    with core.connect() as db:experiment=db.execute('SELECT experiment_id FROM experiment_manifests').fetchone()[0]
    assert replay(export_bundle(core.DB,experiment,tmp_path/'bundle'),tmp_path/'replay.md')['passed']
