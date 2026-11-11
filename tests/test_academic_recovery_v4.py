import copy
import json
import sqlite3
import pytest
import core
import worker
import autonomous_campaign as campaign
from academic_protocol import academic_protocol
from engine import BASE_SPECS
from symbolic_formulas import generate
from discovery_v4 import demo_specs
from campaign_checkpoints import durable_proposal, InvalidProposal, proposal_state, claim_recovery


@pytest.mark.parametrize('v4',[False,True])
def test_academic_formula_uses_engine_schema(v4):
    specs=demo_specs(1,'breakout',[]) if v4 else copy.deepcopy(BASE_SPECS)
    if not v4:
        specs['breakout'].update(mode='formula',formula=generate(42,2,'breakout'))
    audit=academic_protocol(specs,{}, {'cited_pages':[99]})
    assert audit['audit_passed'] and audit['audited_formula']
    assert audit['implemented_mode']=='formula'
    assert audit['cited_pages_available_in_extract']==[]
    assert 'NO RÉPLICA' in audit['reproduction_status']


@pytest.mark.parametrize('field,value',[('mode','ema_cross'),('formula',{'code':'__import__("os").system("calc")'})])
def test_academic_rejects_incompatible_family_and_code(field,value):
    specs=demo_specs(1,'breakout',[]);specs['breakout'][field]=value
    with pytest.raises(ValueError):academic_protocol(specs,{})


def test_received_invalid_response_is_terminal_not_unknown():
    def invalid():raise InvalidProposal('Invalid formula')
    with pytest.raises(InvalidProposal):durable_proposal('j',1,invalid)
    assert proposal_state('j',1)['state']=='rejected'
    with pytest.raises(InvalidProposal):
        durable_proposal('j',1,lambda:pytest.fail('must not resend rejected response'))
    assert durable_proposal('j',2,lambda:{'safe':True})=={'safe':True}


def test_recovery_budget_persists():
    assert claim_recovery('c','j')
    assert claim_recovery('c','j')
    assert not claim_recovery('c','j')


def test_quota_wait_cancellation_can_resume_without_dispatch(monkeypatch):
    import gemini_quota
    from lab_runtime import job_context
    from campaign_checkpoints import ProposalNotSent
    job=core.new_job('synthetic',core.DEFAULTS,'mock')
    monkeypatch.setenv('GEMINI_API_KEY','mock-never-dispatched')
    def cancelled(*a,**kw):raise InterruptedError('local wait cancelled')
    monkeypatch.setattr(gemini_quota,'reserve',cancelled)
    with job_context(job):
        monkeypatch.setenv('QWR_CURRENT_ATTEMPT','1')
        with pytest.raises(ProposalNotSent):worker.gemini_propose('mock',[],1)
    assert core.get_job(job)['requests']==0
    assert proposal_state(job,1)['state']=='retryable'
    assert durable_proposal(job,1,lambda:{'safe':True})=={'safe':True}


def campaign_fixture(tmp_path,monkeypatch):
    import pandas as pd
    import numpy as np
    index=pd.date_range('2025-01-01',periods=1600,freq='15min',tz='UTC')
    close=20000+np.cumsum(np.random.default_rng(42).normal(0,3,len(index)))
    data=pd.DataFrame({'Open':close,'High':close+3,'Low':close-3,'Close':close},index=index)
    source=tmp_path/'synthetic.csv';data.to_csv(source,index_label='datetime')
    cid=campaign.new_campaign(source,core.DEFAULTS,'mock',max_cycles=3)
    monkeypatch.setattr(campaign,'save_campaign_report',lambda *a:None)
    monkeypatch.setattr(campaign,'inspect_completed',lambda *a:0)
    monkeypatch.setattr(campaign,'preselected_candidates',lambda *a:{})
    monkeypatch.setattr(campaign,'final_holdout_once',lambda *a:pytest.fail('holdout opened'))
    return cid


def test_campaign_continues_after_rejections_and_lock_then_restart(tmp_path,monkeypatch):
    cid=campaign_fixture(tmp_path,monkeypatch);seen=[]
    def mission(jid):
        seen.append(jid)
        if len(seen)==1:raise sqlite3.OperationalError('database is locked')
        # Simulate a received invalid formula, then a statistically rejected trial.
        def invalid():raise InvalidProposal('Unauthorized operator')
        with pytest.raises(InvalidProposal):durable_proposal(jid,1,invalid)
        core.add_trial(jid,2,BASE_SPECS,{'stage_gate':'RECHAZADO_PREFILTRO'},-100)
        core.update_job(jid,status='COMPLETADO')
    monkeypatch.setattr(worker,'run',mission)
    campaign.run(cid)
    assert campaign.get(cid)['cycles']==3
    assert seen[0]==seen[1] and len(seen)==4
    before=[dict(r) for r in core.get_jobs()]
    campaign.run(cid)
    assert campaign.get(cid)['cycles']==3 and len(seen)==4
    assert core.get_jobs()==before


@pytest.mark.parametrize('exception',[sqlite3.IntegrityError('checksum'),RuntimeError('Gemini outcome unknown')])
def test_serious_failure_keeps_current_mission(tmp_path,monkeypatch,exception):
    cid=campaign_fixture(tmp_path,monkeypatch);calls=[]
    def fail(jid):calls.append(jid);raise exception
    monkeypatch.setattr(worker,'run',fail)
    campaign.run(cid)
    state=campaign.get(cid)
    assert state['status']=='PAUSADA' and state['cycles']==0
    assert state['current_job_id']==calls[0] and len(calls)==1


def test_real_worker_multicycle_mock_gemini_invalid_429_and_losses(tmp_path,monkeypatch):
    from google import genai
    from types import SimpleNamespace
    import gemini_quota
    cid=campaign_fixture(tmp_path,monkeypatch)
    state=campaign.get(cid);settings=json.loads(state['settings_json'])
    settings.update(batch_attempts=3,gemini_per_cycle=3,python_variants_per_idea=1)
    cfg=json.loads(state['base_config']);cfg.update(mathematical_discovery_v4=True)
    campaign.change(cid,settings_json=json.dumps(settings),base_config=json.dumps(cfg))
    calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kw):
            calls.append(1)
            if len(calls)==1:return SimpleNamespace(text='{"unsafe":"rejected"}')
            if len(calls)==2:
                # Model an actual HTTP rejection, not an ambiguous local error
                # whose message merely contains the digits 429.
                from google.genai.errors import ClientError
                raise ClientError(429,{'error':{'message':'requests per minute retry in 0s'}})
            specs=demo_specs(1,'breakout',[])
            # A valid constant-zero signal is a losing/no-evidence hypothesis.
            specs['breakout']['formula']['expression']={'op':'const','value':0}
            return SimpleNamespace(text=json.dumps(specs))
    monkeypatch.setattr(genai,'Client',Client)
    monkeypatch.setenv('GEMINI_API_KEY','mock-no-network')
    # Exercise the actual global limiter with a deterministic advancing clock.
    reserve=gemini_quota.reserve;clock=[1800000000.]
    def reserve_at(*a,**kw):
        clock[0]+=61
        return reserve(*a,**kw,clock=lambda:clock[0])
    monkeypatch.setattr(gemini_quota,'reserve',reserve_at)
    monkeypatch.setattr(gemini_quota,'note_rate_limit',lambda e:65)
    monkeypatch.setattr(worker.time,'sleep',lambda s:None)
    # Report plotting is tested separately; retain academic validation here.
    monkeypatch.setattr(worker,'safe_final',lambda jid,best,*args:
                        academic_protocol(json.loads(best['specs']),{}) if best else None)
    campaign.run(cid)
    assert campaign.get(cid)['cycles']==3
    assert len(calls)==9
    jobs=core.get_jobs()
    assert all(j['status']=='COMPLETADO' for j in jobs)
    assert sum(j['requests'] for j in jobs)==9
    assert any(proposal_state(j['id'],1) and proposal_state(j['id'],1)['state']=='rejected' for j in jobs)
    before=len(calls);campaign.run(cid)
    assert len(calls)==before and campaign.get(cid)['cycles']==3


def test_three_train_candidates_never_open_portfolio_or_holdout(tmp_path,monkeypatch):
    cid=campaign_fixture(tmp_path,monkeypatch)
    monkeypatch.setattr(campaign,'preselected_candidates',lambda *a:{f:{} for f in BASE_SPECS})
    monkeypatch.setattr(campaign,'portfolio_assessment',lambda *a:pytest.fail('TRAIN portfolio selection'))
    monkeypatch.setattr(worker,'run',lambda jid:core.update_job(jid,status='COMPLETADO'))
    campaign.run(cid)
    assert campaign.get(cid)['cycles']==3
