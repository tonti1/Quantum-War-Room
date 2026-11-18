import copy
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import core
import discovery_v4 as discovery
from engine import validate_specs
from math_dsl import syntax_examples
from scientific_research import demo_hypothesis
from scientific_proposal import ScientificProposal,ProposalContractError,POLICY


def test_pytest_collection_is_offline(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path
    env=dict(os.environ)
    env.pop('QWR_OFFLINE',None)
    env.pop('GEMINI_API_KEY',None)
    env['PYTHONPATH']=str(Path(__file__).resolve().parents[1])
    script=("import dotenv\ndef forbidden(*a,**k): raise AssertionError('dotenv read during collection')\n"
            "dotenv.load_dotenv=forbidden\nimport core\nfrom pathlib import Path\n"
            f"core.DB=Path({str(tmp_path/'isolated-child.db')!r})\n"
            "import conftest\nimport worker\nimport os\nassert os.environ['QWR_OFFLINE']=='1'\n")
    result=subprocess.run([sys.executable,'-c',script],cwd=tmp_path,env=env,capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr


def proposal(lab='A',source=None):
    hypothesis=demo_hypothesis()
    if lab=='C':hypothesis.update(origin='paper_extrapolation',sources=[source])
    return {'version':5,'research_lab':lab,'hypothesis':hypothesis,
            'formula':syntax_examples()[lab],'execution_policy_id':POLICY}


def test_scientific_only_wire_reproduces_old_incompatibility_and_adapts():
    raw=proposal()
    with pytest.raises(ValueError,match='Falta trend'):validate_specs(raw)
    typed=ScientificProposal.parse(raw,'A')
    compiled=typed.to_execution('trend')
    assert compiled['trend']['formula']==raw['formula']
    assert compiled['_scientific_hypotheses']['trend']==raw['hypothesis']
    assert typed.record()['hypothesis_id']==ScientificProposal.parse(copy.deepcopy(raw),'A').record()['hypothesis_id']
    assert validate_specs(compiled)


@pytest.mark.parametrize('missing',['formula','hypothesis','execution_policy_id','research_lab','version'])
def test_missing_science_never_defaults(missing):
    raw=proposal();raw.pop(missing)
    with pytest.raises(ProposalContractError) as exc:ScientificProposal.parse(raw,'A')
    assert exc.value.path=='$.'+missing and exc.value.expected


def test_precise_science_and_unsupported_operator_diagnostics():
    raw=proposal();raw['hypothesis']['failure_modes']=None
    with pytest.raises(ProposalContractError) as exc:ScientificProposal.parse(raw,'A')
    assert exc.value.path=='$.hypothesis.failure_modes'
    raw=proposal();raw['formula']['expression']={'op':'entropy','args':[],'window':20}
    with pytest.raises(ProposalContractError,match='UNSUPPORTED_OPERATOR') as exc:ScientificProposal.parse(raw,'A')
    assert exc.value.path=='$.formula.expression.op' and exc.value.operator=='entropy'
    raw=proposal();raw['formula']['expression']={'op':'lag','args':[{'op':'field','name':'Close'}],'window':-1}
    with pytest.raises(ProposalContractError,match='Noncausal'):ScientificProposal.parse(raw,'A')


@pytest.mark.parametrize('lab',['A','B','C'])
def test_scientific_only_sdk_to_engine_and_recovery(tmp_path,monkeypatch,lab):
    from google import genai
    from paper_evidence import demo_source,evidence
    from campaign_checkpoints import proposal_state
    from experiment_archive import export_bundle,replay
    source=demo_source() if lab=='C' else None
    raw=proposal(lab,source)
    ScientificProposal.parse(raw,lab,evidence([source]) if source else [])
    calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kw):
            assert 'Do not supply trend/reversion/breakout' in kw['contents']
            assert 'Return all three required execution slots' not in kw['contents']
            calls.append(1)
            return SimpleNamespace(text=json.dumps(raw))
    monkeypatch.setattr(genai,'Client',Client)
    monkeypatch.setenv('GEMINI_API_KEY','fixture-not-real')
    x=20000+np.random.default_rng(5).normal(0,3,1800).cumsum()
    data=tmp_path/'synthetic.csv'
    pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},
                 index=pd.date_range('2025-01-01',periods=len(x),freq='15min',tz='UTC')).to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'max_attempts':1,'max_requests':1,'v4_pipeline':True,
         'scientific_v41':True,'scientific_v42':True,'scientific_labs':True,
         'proposal_contract_version':5,'scientific_prefilter':True,
         'campaign_iteration':'ABC'.index(lab),'scientific_source_ids':[source] if source else [],
         'allow_synthetic_sources':True}
    job=core.new_job(data,cfg,'mock')
    result=discovery.run(job)
    assert core.get_job(job)['status']=='COMPLETADO'
    assert result[0]['proposal_contract']['hypothesis_id'].startswith('HYP-')
    assert result[0]['base'] and result[0]['stress']
    assert proposal_state(job,1)['specs']['_proposal_contract']==result[0]['proposal_contract']
    with core.connect() as db:
        experiments=[r[0] for r in db.execute('select experiment_id from experiment_manifests')]
    assert experiments
    assert discovery.run(job)==result and len(calls)==1
    assert replay(export_bundle(core.DB,experiments[0],tmp_path/'bundle'),tmp_path/'replay.md')['passed']
    assert not discovery.memory('v4-forward:'+job,'1')


def test_v5_missing_field_diagnostic_survives_rejected_checkpoint(monkeypatch):
    from google import genai
    import worker
    from lab_runtime import job_context
    from campaign_checkpoints import InvalidProposal,proposal_state
    raw=proposal();raw.pop('formula');calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kw):calls.append(1);return SimpleNamespace(text=json.dumps(raw))
    monkeypatch.setattr(genai,'Client',Client);monkeypatch.setenv('GEMINI_API_KEY','fixture')
    job=core.new_job('unused',core.DEFAULTS,'mock')
    with job_context(job):
        monkeypatch.setenv('QWR_CURRENT_ATTEMPT','1')
        for _ in range(2):
            with pytest.raises(InvalidProposal):worker.gemini_propose('mock',[],1,{
                'proposal_contract_version':5,'laboratory':'A','family':'trend','scientific_v41':True})
    diagnostic=proposal_state(job,1)['diagnostic']
    assert len(calls)==1 and diagnostic['schema_version']==5
    assert diagnostic['field_path']=='$.formula' and diagnostic['expected']


def test_unknown_operator_archived_as_unexecutable_pending_review(monkeypatch):
    from google import genai
    import worker
    from lab_runtime import job_context
    from campaign_checkpoints import InvalidProposal,proposal_state
    raw=proposal();raw['formula']['expression']={'op':'unimplemented_model','args':[{'op':'field','name':'Close'}]}
    calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kw):calls.append(1);return SimpleNamespace(text=json.dumps(raw))
    monkeypatch.setattr(genai,'Client',Client);monkeypatch.setenv('GEMINI_API_KEY','fixture')
    job=core.new_job('unused',core.DEFAULTS,'mock')
    with job_context(job):
        monkeypatch.setenv('QWR_CURRENT_ATTEMPT','1')
        for _ in range(2):
            with pytest.raises(InvalidProposal,match='UNSUPPORTED_OPERATOR'):
                worker.gemini_propose('mock',[],1,{'proposal_contract_version':5,'laboratory':'A','family':'trend'})
    diagnostic=proposal_state(job,1)['diagnostic']
    with core.connect() as db:
        rows=db.execute("select result_json from durable_checkpoints where scope='v5-pending-operators'").fetchall()
        assert db.execute('select count(*) from experiment_manifests').fetchone()[0]==0
    record=json.loads(rows[0][0])
    assert len(rows)==len(calls)==1 and record['proposal']==raw
    assert record['status']=='PENDING_AUDITED_IMPLEMENTATION' and record['executable'] is False
    assert diagnostic['pending_operator_id']==record['proposal_sha256']


@pytest.mark.parametrize('response,reason',[
    (' ' * 128001 + '{}','Response exceeds local byte limit'),
    # JSON recursion limits vary with the host: either parsing or the root
    # object contract must reject this response, never leave an unknown send.
    ('[' * 2000 + '0' + ']' * 2000,'Invalid execution specification|Proposal must be an object'),
])
def test_oversized_or_deep_response_is_terminal_rejection(monkeypatch,response,reason):
    from google import genai
    import worker
    from lab_runtime import job_context
    from campaign_checkpoints import InvalidProposal,proposal_state
    calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kw):calls.append(1);return SimpleNamespace(text=response)
    monkeypatch.setattr(genai,'Client',Client);monkeypatch.setenv('GEMINI_API_KEY','fixture')
    job=core.new_job('unused',core.DEFAULTS,'mock')
    with job_context(job):
        monkeypatch.setenv('QWR_CURRENT_ATTEMPT','1')
        for _ in range(2):
            with pytest.raises(InvalidProposal,match=reason):
                worker.gemini_propose('mock',[],1,{'proposal_contract_version':5,'laboratory':'A'})
    assert len(calls)==1
    assert proposal_state(job,1)['diagnostic']['validation_state']=='rejected'
