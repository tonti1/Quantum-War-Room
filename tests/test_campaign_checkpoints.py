import json
import subprocess
import sys
import sqlite3
import pytest
import core
import autonomous_campaign as campaign
from campaign_checkpoints import finish_cycle, durable_proposal, proposal_state


def setup_campaign(tmp_path):
    source=tmp_path/'source.csv'
    source.write_text('synthetic')
    cid=campaign.new_campaign(source,core.DEFAULTS,'mock',max_cycles=1)
    jid=core.new_job(source,core.DEFAULTS,'mock',campaign_id=cid)
    return cid,jid,source


def test_creation_and_completion_idempotent(tmp_path):
    cid,jid,source=setup_campaign(tmp_path)
    assert core.new_job(source,core.DEFAULTS,'mock',campaign_id=cid)==jid
    assert len(core.get_jobs())==1
    core.update_job(jid,status='COMPLETADO',requests=3)
    assert finish_cycle(cid,jid)
    assert not finish_cycle(cid,jid)
    assert campaign.get(cid)['cycles']==1
    assert campaign.get(cid)['api_requests']==3


def test_failed_commit_keeps_pending_job_and_results(tmp_path):
    cid,jid,_=setup_campaign(tmp_path)
    core.update_job(jid,status='COMPLETADO',requests=2)
    core.add_trial(jid,1,{'x':1},{'pnl':5},5)
    before=core.get_trials(jid)
    with core.connect() as db:
        db.execute("CREATE TRIGGER fail_checkpoint BEFORE INSERT ON durable_checkpoints WHEN NEW.operation LIKE 'cycle:%' BEGIN SELECT RAISE(ABORT,'simulated disk failure'); END")
    with pytest.raises(sqlite3.IntegrityError):finish_cycle(cid,jid)
    assert campaign.get(cid)['current_job_id']==jid
    assert campaign.get(cid)['cycles']==0
    assert core.get_trials(jid)==before
    with core.connect() as db:db.execute('DROP TRIGGER fail_checkpoint')
    assert finish_cycle(cid,jid)
    assert core.get_trials(jid)==before


def test_committed_proposal_reused_after_restart():
    calls=[]
    def generate():
        calls.append(1)
        return {'formula':{'window':5}}
    expected=durable_proposal('job',1,generate)
    assert durable_proposal('job',1,lambda:pytest.fail('duplicate API request'))==expected
    assert calls==[1]


def test_killed_process_unknown_request_never_resent():
    code='''
import os
from pathlib import Path
import core
core.DB=Path(%r)
from campaign_checkpoints import durable_proposal
durable_proposal('crashed',1,lambda:os._exit(23))
''' % str(core.DB)
    child=subprocess.run([sys.executable,'-c',code],timeout=30)
    assert child.returncode==23
    assert proposal_state('crashed',1)['state']=='started'
    with pytest.raises(RuntimeError,match='unknown'):
        durable_proposal('crashed',1,lambda:pytest.fail('must not send'))


def test_explicit_429_can_retry_without_replacing_result():
    def rejection():
        from campaign_checkpoints import ProviderResponseError
        raise ProviderResponseError(429)
    with pytest.raises(RuntimeError):durable_proposal('j',1,rejection)
    assert proposal_state('j',1)['state']=='retryable'
    assert durable_proposal('j',1,lambda:{'ok':True})=={'ok':True}
    assert durable_proposal('j',1,lambda:pytest.fail('duplicate'))=={'ok':True}


def test_trial_commit_is_idempotent_and_never_overwrites():
    core.add_trial('j',1,{'x':1},{'result':2},2)
    original=core.get_trials('j')
    core.add_trial('j',1,{'x':1},{'result':2},2)
    assert core.get_trials('j')==original
    with pytest.raises(ValueError):core.add_trial('j',1,{'x':1},{'result':3},3)
    assert core.get_trials('j')==original


def test_restart_after_cycle_commit_does_not_increment_again(tmp_path):
    cid,jid,_=setup_campaign(tmp_path)
    core.update_job(jid,status='COMPLETADO',requests=2)
    code="import os; from pathlib import Path; import core; core.DB=Path(%r); from campaign_checkpoints import finish_cycle; finish_cycle(%r,%r); os._exit(24)" % (str(core.DB),cid,jid)
    child=subprocess.run([sys.executable,'-c',code],timeout=30)
    assert child.returncode==24
    assert not finish_cycle(cid,jid)
    assert campaign.get(cid)['cycles']==1
    assert campaign.get(cid)['api_requests']==2


def test_failed_association_does_not_leave_orphan_job(tmp_path):
    source=tmp_path/'source.csv'
    source.write_text('synthetic')
    cid=campaign.new_campaign(source,core.DEFAULTS,'mock',max_cycles=1)
    with core.connect() as db:
        db.execute("CREATE TRIGGER fail_association BEFORE UPDATE OF current_job_id ON autonomous_campaigns BEGIN SELECT RAISE(ABORT,'association failure'); END")
    with pytest.raises(sqlite3.IntegrityError):core.new_job(source,core.DEFAULTS,'mock',campaign_id=cid)
    assert core.get_jobs()==[]
    assert campaign.get(cid)['current_job_id']==''
