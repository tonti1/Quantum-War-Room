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
