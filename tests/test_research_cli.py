import copy
import json
import os
import numpy as np
import pandas as pd
import pytest
import core


def source(tmp_path):
    days=pd.date_range('2023-01-01 14:00',periods=600,freq='D',tz='UTC')
    dates=pd.DatetimeIndex([d+pd.Timedelta(minutes=m) for d in days for m in range(10)])
    x=15000+np.random.default_rng(9).normal(0,2,len(dates)).cumsum()
    path=tmp_path/'source.csv'
    pd.DataFrame({'datetime':dates,'open':x,'high':x+3,'low':x-3,'close':x}).to_csv(path,index=False)
    return path


def test_cli_resume_and_second_batch_skip_equivalents(tmp_path,monkeypatch):
    import research_cli as cli
    import autonomous_campaign as campaign
    from research_fixtures import proposals
    from experiment_archive import export_bundle,replay
    monkeypatch.setenv('QWR_QUOTA_DB','unused')
    monkeypatch.setenv('OBSIDIAN_VAULT_PATH','unused')
    workspace=tmp_path/'research'
    cid=cli.create(workspace,source(tmp_path),cycles=3,total_hypotheses=6)
    (workspace/'fixtures.json').write_text(json.dumps(proposals()))
    original=campaign.save_campaign_report
    def pause(cid):
        if campaign.get(cid)['cycles']==1:campaign.request_stop(cid)
    monkeypatch.setattr(campaign,'save_campaign_report',pause)
    first=cli.run(workspace,cid)
    assert first['campaign']['cycles']==1
    first_ids=set(first['experiment_ids'])
    monkeypatch.setattr(campaign,'save_campaign_report',original)
    result=cli.run(workspace,cid)
    assert result['campaign']['cycles']==3 and result['holdout'] is None
    assert first_ids<=set(result['experiment_ids'])
    assert len(result['monitor']['scientific'])==2
    assert 'SOURCE_UNAVAILABLE' in str(result['train_results'][-1]['reasons'])
    assert replay(export_bundle(core.DB,result['experiment_ids'][0],workspace/'bundle'))['passed']
    assert cli.run(workspace,cid)['experiment_ids']==result['experiment_ids']
    second=cli.create(workspace,cycles=3,total_hypotheses=6)
    duplicated=cli.run(workspace,second)
    assert not duplicated['experiment_ids']
    assert 'DUPLICATE_MECHANISM' in str(duplicated['train_results'])


def test_ten_fixture_mechanisms_are_distinct_and_causal():
    from research_fixtures import proposals
    from strategy_independence import structure
    from math_dsl import evaluate
    rng=np.random.default_rng(7);x=100+np.cumsum(rng.normal(0,.1,500))
    frame=pd.DataFrame({'Open':x,'High':x+1,'Low':x-1,'Close':x})
    formulae=[r['trend']['formula'] for items in proposals().values() for r in items]
    assert len({structure(f) for f in formulae})==10
    for f in formulae:
        pd.testing.assert_series_equal(evaluate(frame,f).iloc[:300],evaluate(frame.iloc[:300],f))


def test_live_mode_requires_explicit_authorization(tmp_path,monkeypatch):
    import research_cli as cli
    monkeypatch.setenv('QWR_QUOTA_DB','unused');monkeypatch.setenv('OBSIDIAN_VAULT_PATH','unused')
    limits={'verified_free_tier':True,'rpm':1,'rpd':3,'tpm':64000,'max_input_bytes':48000,'max_output_tokens':1600}
    cid=cli.create(tmp_path/'live',source(tmp_path),cycles=1,total_hypotheses=3,model='configured-model',limits=limits)
    from google import genai
    monkeypatch.setattr(genai,'Client',lambda **kw:pytest.fail('No live calls'))
    with pytest.raises(ValueError,match='disabled'):cli.run(tmp_path/'live',cid)


def test_model_token_and_request_limits(monkeypatch):
    import gemini_quota as quota
    monkeypatch.delenv('QWR_QUOTA_DB',raising=False)
    clock=[1700000000.]
    def sleep(seconds):clock[0]+=seconds
    reserve=lambda model,**kw:quota.reserve('j',model,clock=lambda:clock[0],sleep=sleep,**kw)
    a=reserve('a',rpm=14,tpm=100,tokens=80)
    b=reserve('a',rpm=14,tpm=100,tokens=80)
    assert b['reserved_at']-a['reserved_at']>=60
    c=reserve('b',rpm=1,tpm=100,tokens=80)
    assert c['reserved_at']-b['reserved_at']>=60
    with pytest.raises(ValueError):reserve('a',tpm=100,tokens=101)


def test_preregistered_resolution_supports_the_entire_search_budget():
    from scientific_research import preregister,demo_hypothesis,uncertainty
    from discovery_v4 import scientific_demo_specs
    cfg={**core.DEFAULTS,'scientific_v42':True,'nested_walkforward':True,
         'scientific_prefilter':True,'scientific_max_hypotheses':30,
         'scientific_bootstrap_max_replicates':400000}
    contract=preregister('resolution',1,demo_hypothesis(),scientific_demo_specs(1,'trend',[])['trend']['formula'],cfg,'resolution-dataset')
    criteria=contract['criteria']
    assert criteria['planned_tests']==2460
    assert criteria['planned_tests']/(criteria['bootstrap_replicates']+1)<=criteria['alpha']
    # More simulations must not turn negative evidence into acceptance.
    assert not uncertainty([-1.]*40,criteria)['passed']
