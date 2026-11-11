import copy
import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import core
import math_dsl as dsl
import campaign_checkpoints as checkpoints


def mock_response(monkeypatch, text):
    from google import genai
    calls=[]
    class Client:
        def __init__(self,**kw):
            assert kw['http_options']['retry_options']['attempts']==1
            self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kw):
            calls.append(kw)
            return SimpleNamespace(text=text)
    monkeypatch.setattr(genai,'Client',Client)
    monkeypatch.setenv('GEMINI_API_KEY','mock-no-network')
    return calls


def test_generation_contract_is_derived_from_validator():
    contract=dsl.generation_contract()
    assert set(contract['operators'])==set(dsl.OPS)
    for op,arity in dsl.OPS.items():
        item=contract['operators'][op]
        assert item['arity']==arity
        assert ('window' in item['fields'])==(op in dsl.WINDOWS)
    assert all(dsl.validate(f)==f for f in dsl.syntax_examples().values())


@pytest.mark.parametrize('case,reason,path,operator',[
    ('field','Unauthorized fields','$.trend.formula.expression','mean'),
    ('operator','Unauthorized operator','$.trend.formula.expression.op','future_mean'),
    ('future','Noncausal or excessive window','$.trend.formula.expression.window','lag'),
    ('malformed','Malformed JSON','$',None),
])
def test_rejected_response_keeps_safe_diagnostics(tmp_path,monkeypatch,case,reason,path,operator):
    import worker
    from lab_runtime import job_context
    from research_fixtures import proposals
    payload=proposals()['A'][0]
    expr={'op':'mean','args':[{'op':'field','name':'Close'}],'window':20}
    if case=='field':expr['period']=expr.pop('window')
    if case=='operator':expr['op']='future_mean'
    if case=='future':expr.update(op='lag',window=-1)
    payload['trend']['formula']['expression']=expr
    text='{private malformed response' if case=='malformed' else json.dumps(payload)
    calls=mock_response(monkeypatch,text)
    jid=core.new_job('unused',core.DEFAULTS,'mock')
    with job_context(jid):
        monkeypatch.setenv('QWR_CURRENT_ATTEMPT','1')
        for _ in range(2):
            with pytest.raises(checkpoints.InvalidProposal,match=reason):
                worker.gemini_propose('mock',[],1,{'dsl_v4':True,'laboratory':'A'})
    assert len(calls)==1
    saved=checkpoints.proposal_state(jid,1)
    detail=saved['diagnostic']
    assert detail['field_path']==path and detail['operator']==operator
    assert detail['schema_version']==4 and detail['laboratory']=='A'
    assert detail['response_sha256']==hashlib.sha256(text.encode()).hexdigest()
    assert detail['validation_state']=='rejected'
    assert 'private malformed response' not in str(core.get_events(jid))
    with core.connect() as db:
        assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==0


@pytest.mark.parametrize('lab',['A','B','C'])
def test_lab_sdk_to_backtest_persistence_and_duplicate(tmp_path,monkeypatch,lab):
    import discovery_v4 as discovery
    import autonomous_campaign as campaign
    from research_fixtures import proposals
    from paper_evidence import demo_source
    monkeypatch.setattr(campaign,'final_holdout_once',lambda *a:pytest.fail('holdout must remain closed'))
    source=demo_source() if lab=='C' else None
    payload=copy.deepcopy(proposals()['B' if lab=='B' else 'A'][0])
    for family in ('trend','reversion','breakout'):
        payload[family]['formula']=dsl.syntax_examples()[lab]
        if lab=='C':
            payload['scientific_hypotheses'][family].update(origin='paper_extrapolation',sources=[source],
                mathematical_family='synthetic_covariance_extrapolation',
                rationale='Syntax integration fixture from reviewed synthetic passages; not a real paper.')
    calls=mock_response(monkeypatch,json.dumps(payload))
    x=20000+np.random.default_rng(5).normal(0,3,1800).cumsum()
    data=tmp_path/'synthetic.csv'
    pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},
                 index=pd.date_range('2025-01-01',periods=len(x),freq='15min',tz='UTC')).to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'max_attempts':1,'max_requests':1,'v4_pipeline':True,
         'scientific_v41':True,'scientific_v42':True,'scientific_labs':True,
         'scientific_prefilter':True,'campaign_iteration':'ABC'.index(lab),
         'scientific_source_ids':[source] if source else [],'allow_synthetic_sources':True}
    jid=core.new_job(data,cfg,'mock')
    result=discovery.run(jid)
    assert core.get_job(jid)['status']=='COMPLETADO'
    assert result[0]['laboratory']==lab and result[0]['formula_id']
    assert result[0]['base'] and result[0]['stress']
    with core.connect() as db:
        count=db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]
        assert count>0
    assert discovery.run(jid)==result and len(calls)==1
    second=core.new_job(data,cfg,'mock')
    duplicate=discovery.run(second)
    assert duplicate and (duplicate[0].get('duplicate') or 'DUPLICATE' in str(duplicate[0]['reasons']))
    with core.connect() as db:
        assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==count
    assert not discovery.memory('v4-forward:'+jid,'1')


@pytest.mark.parametrize('message',['429 requests per minute','503 UNAVAILABLE'])
def test_generic_error_never_authorizes_resend(message):
    calls=[]
    def fail():
        calls.append(1)
        raise RuntimeError(message)
    with pytest.raises(RuntimeError):checkpoints.durable_proposal('unknown',1,fail)
    with pytest.raises(RuntimeError,match='unknown'):checkpoints.durable_proposal('unknown',1,fail)
    assert len(calls)==1
