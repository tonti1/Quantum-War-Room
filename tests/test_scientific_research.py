import copy
import json
import numpy as np
import pandas as pd
import pytest
import core
import math_dsl
import discovery_v4 as discovery
from scientific_research import demo_hypothesis,validate_hypothesis,preregister,uncertainty


def frame():
    index=pd.date_range('2025-01-01',periods=6000,freq='15min',tz='UTC')
    x=20000+np.random.default_rng(91).normal(0,4,len(index)).cumsum()
    return pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},index=index)


@pytest.mark.parametrize('op',['log','sqrt','diff','return','cov','corr'])
def test_econometric_operators_are_prefix_causal(op):
    node={'op':op,'args':[{'op':'field','name':'Close'}]}
    if op in ('diff','return','cov','corr'):node['window']=12
    if op in ('cov','corr'):node['args'].append({'op':'lag','window':1,'args':[{'op':'field','name':'Close'}]})
    formula={'version':4,'expression':node,'threshold':.5}
    data=frame().iloc[:800]
    full=math_dsl.evaluate(data,formula)
    pd.testing.assert_series_equal(full.iloc[:400],math_dsl.evaluate(data.iloc[:400],formula))
    future=data.copy();future.iloc[400:]*=2
    pd.testing.assert_series_equal(full.iloc[:400],math_dsl.evaluate(future,formula).iloc[:400])


def test_domains_and_unsafe_contracts():
    f={'version':4,'expression':{'op':'log','args':[{'op':'const','value':-1}]},'threshold':.5}
    assert math_dsl.evaluate(frame().iloc[:100],f).isna().all()
    bad=demo_hypothesis();bad.update(origin='paper',sources=['invented DOI'])
    with pytest.raises(ValueError,match='reviewed'):validate_hypothesis(bad)
    with pytest.raises(ValueError):validate_hypothesis({'hypothesis':'trust me'})


def test_contract_is_immutable_and_criteria_precede_testing():
    spec=discovery.scientific_demo_specs(1,'trend',[])['trend']['formula']
    cfg={**core.DEFAULTS,'scientific_max_hypotheses':2,'max_drawdown_strategy_pct':4}
    record=preregister('j',1,demo_hypothesis(),spec,cfg,'data')
    assert record==preregister('j',1,demo_hypothesis(),spec,cfg,'data')
    assert record['criteria']['planned_tests']==48
    assert record['criteria']['drawdown_max_pct']==4
    changed=demo_hypothesis();changed['hypothesis']='Changed after seeing results'
    with pytest.raises(RuntimeError,match='conflict'):preregister('j',1,changed,spec,cfg,'data')
    with core.connect() as db:assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==0


def test_uncertainty_is_deterministic_and_multiple_search_conservative():
    c={'min_sessions':40,'block_sessions':5,'bootstrap_replicates':2000,'planned_tests':48,'alpha':.05}
    assert not uncertainty([10]*10,c)['passed']
    assert not uncertainty([-1]*100,c)['passed']
    positive=uncertainty([10]*100,c,42)
    assert positive['passed'] and positive==uncertainty([10]*100,c,42)
    assert not uncertainty([10]*100,{**c,'planned_tests':100000},42)['passed']
    noisy=np.random.default_rng(1).normal(-.1,10,100)
    assert not uncertainty(noisy,c)['passed']


def test_scientific_demo_registry_resume_and_replay(tmp_path):
    source=tmp_path/'synthetic.csv';frame().to_csv(source,index_label='datetime')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_max_hypotheses':2,
         'max_attempts':2,'max_requests':0,'max_drawdown_strategy_pct':4,'scientific_cpu_seconds':120}
    jid=core.new_job(source,cfg,'mock')
    first=discovery.run(jid,discovery.scientific_demo_specs)
    assert core.get_job(jid)['status']=='COMPLETADO' and len(first)==2
    assert all('scientific_contract' in r for r in first)
    assert first==discovery.run(jid,lambda *a:pytest.fail('repeated proposal'))
    assert core.get_job(jid)['requests']==0
    with core.connect() as db:
        done=json.loads(db.execute("SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation='result:1'",('v41:'+jid,)).fetchone()[0])
        manifest=json.loads(db.execute('SELECT manifest_json FROM experiment_manifests WHERE experiment_id=?',(done['experiment_ids'][0],)).fetchone()[0])
        assert manifest['config']['scientific_contract']['hypothesis_id']==done['hypothesis_id']
    assert done['experiment_ids'] and done['finished_at']>=first[0]['scientific_contract']['started_at']
    from experiment_archive import export_bundle,replay
    assert replay(export_bundle(core.DB,done['experiment_ids'][0],tmp_path/'bundle'))['passed']
    assert (core.REPORTS/f'{jid}_v4.md').exists()


def test_forward_pf_alone_cannot_pass_scientific_gate(tmp_path,monkeypatch):
    source=tmp_path/'synthetic.csv';frame().to_csv(source,index_label='datetime')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'max_attempts':1,'max_requests':0,'scientific_max_hypotheses':1}
    jid=core.new_job(source,cfg,'mock')
    def trained(train,specs,family,cfg,stop,**kw):
        return {'specs':specs,'approved_train':True,'reasons':[],'base':{},'stress':{},'score':1}
    monkeypatch.setattr(discovery,'optimize',trained)
    import engine
    monkeypatch.setattr(engine,'backtest',lambda *a,**kw:{'summary':{'profit_factor':2,'trades':100,
        'total_pnl_usd':100,'max_drawdown_pct':-1,'status':'OK'},'daily':[{'pnl':10}]*5})
    discovery.run(jid,discovery.scientific_demo_specs)
    verdict=discovery.memory('v4-forward:'+jid,'1')
    assert verdict['state']=='OOS_RECHAZADA'
    assert 'insufficient_finite_sessions' in verdict['reasons']


def test_parameter_island_is_rejected():
    specs=discovery.scientific_demo_specs(1,'trend',[])
    def fake(data,spec,cfg,active_families):
        pf=1.4 if spec['trend']['formula']['threshold']<.27 else 1.1
        return {'summary':{'profit_factor':pf,'trades':100,'total_pnl_usd':100,'max_drawdown_pct':-1,'status':'OK'}}
    result=discovery.optimize(frame().iloc[:800],specs,'trend',{**core.DEFAULTS,'scientific_v41':True},runner=fake)
    assert result['sensitivity']['passing_variants']==2
    assert not result['approved_train'] and 'parameter_instability' in result['reasons']


def test_scientific_campaign_sdk_contract_and_global_hypothesis_cap(tmp_path,monkeypatch):
    import autonomous_campaign as campaign
    from google import genai
    from types import SimpleNamespace
    source=tmp_path/'synthetic.csv';frame().to_csv(source,index_label='datetime')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_max_hypotheses':2,'max_drawdown_strategy_pct':4}
    cid=campaign.new_campaign(source,cfg,'mock',max_cycles=5,batch_attempts=1,gemini_per_cycle=1)
    calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kw):
            assert 'scientific_hypotheses' in kw['contents']
            assert 'quantitative researcher' in kw['contents']
            calls.append(1)
            specs=copy.deepcopy(discovery.BASE_SPECS)
            for family in specs:specs[family]=discovery.scientific_demo_specs(1,family,[])[family]
            specs['scientific_hypotheses']={f:demo_hypothesis() for f in discovery.FAMILIES}
            return SimpleNamespace(text=json.dumps(specs))
    monkeypatch.setattr(genai,'Client',Client)
    monkeypatch.setenv('GEMINI_API_KEY','mock-no-network')
    monkeypatch.setattr(campaign,'save_campaign_report',lambda *a:None)
    campaign.run(cid)
    assert campaign.get(cid)['cycles']==2 and len(calls)==2
    assert campaign.get(cid)['phase']=='Presupuesto científico agotado'
    campaign.run(cid)
    assert len(calls)==2
    with core.connect() as db:
        assert db.execute("SELECT count(*) FROM durable_checkpoints WHERE scope LIKE 'v41:%' AND operation LIKE 'hypothesis:%'").fetchone()[0]==2
