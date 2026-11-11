import json
from types import SimpleNamespace
import numpy as np
import pandas as pd
import pytest
import core
import campaign_checkpoints as checkpoints


@pytest.mark.parametrize('codes',[(503,503),(429,503)])
def test_explicit_failures_recover_through_real_transport_and_engine(tmp_path,monkeypatch,codes):
    import discovery_v4,gemini_quota
    from google import genai
    from google.genai.errors import ServerError,ClientError
    from research_fixtures import proposals
    # No wall-clock waits or provider calls; reservation behavior is tested separately.
    monkeypatch.setattr(gemini_quota,'reserve',lambda *a,**k:{})
    monkeypatch.setattr(gemini_quota,'note_rate_limit',lambda e:65)
    now=[1700000000.]
    monkeypatch.setattr(checkpoints.time,'time',lambda:now[0])
    monkeypatch.setattr(checkpoints.time,'sleep',lambda s:now.__setitem__(0,now[0]+s))
    monkeypatch.setenv('GEMINI_API_KEY','test-secret-do-not-log')
    sends=[]
    class Client:
        def __init__(self,**kw):
            assert kw['http_options']['retry_options']['attempts']==1
            self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kw):
            assert kw['config']['response_mime_type']=='application/json'
            sends.append(kw)
            if len(sends)<=len(codes):
                code=codes[len(sends)-1]
                raise (ServerError if code==503 else ClientError)(code,{'error':{'message':'private prompt test-secret-do-not-log'}})
            return SimpleNamespace(text=json.dumps(proposals()['A'][0]))
    monkeypatch.setattr(genai,'Client',Client)
    x=100+np.random.default_rng(5).normal(0,.1,1500).cumsum()
    data=tmp_path/'bars.csv'
    pd.DataFrame({'Open':x,'High':x+1,'Low':x-1,'Close':x},index=pd.date_range('2025-01-01',periods=len(x),freq='15min',tz='UTC')).to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'max_attempts':1,'max_requests':3,'v4_pipeline':True,'scientific_prefilter':True}
    job=core.new_job(data,cfg,'mock')
    result=discovery_v4.run(job)
    assert len(sends)==3 and core.get_job(job)['status']=='COMPLETADO'
    assert result and result[0]['formula_id']
    assert checkpoints.proposal_state(job,1)['state']=='completed'
    with core.connect() as db:
        assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]>0
    discovery_v4.run(job)
    assert len(sends)==3  # Successful proposal/result recovery never dispatches again.
    events=str(core.get_events(job,limit=100))
    assert 'prompt_bytes' in events and 'test-secret-do-not-log' not in events
    assert 'private prompt' not in events


def test_unknown_outcome_is_never_inferred_from_message():
    calls=[]
    def unknown():
        calls.append(1)
        raise TimeoutError('503 text without an HTTP response')
    with pytest.raises(TimeoutError):checkpoints.durable_proposal('unknown503',1,unknown)
    with pytest.raises(RuntimeError,match='unknown'):checkpoints.durable_proposal('unknown503',1,unknown)
    assert len(calls)==1


def test_single_send_and_exhaustion_survive_restart():
    job=core.new_job('unused',{**core.DEFAULTS,'gemini_max_attempts':1},'mock')
    calls=[]
    def unavailable():
        calls.append(1);raise checkpoints.ProviderResponseError(503)
    with pytest.raises(checkpoints.ProviderResponseError):checkpoints.durable_proposal(job,1,unavailable)
    assert checkpoints.proposal_state(job,1)['state']=='failed'
    with pytest.raises(RuntimeError,match='failure'):checkpoints.durable_proposal(job,1,unavailable)
    assert len(calls)==1


def test_backoff_is_persisted_and_pause_does_not_resend(monkeypatch):
    job=core.new_job('unused',core.DEFAULTS,'mock')
    before=checkpoints.time.time()
    def unavailable():raise checkpoints.ProviderResponseError(503)
    with pytest.raises(checkpoints.ProviderResponseError):checkpoints.durable_proposal(job,1,unavailable)
    saved=checkpoints.proposal_state(job,1)
    assert saved['sends']==1 and 2<=saved['not_before']-before<4
    core.update_job(job,stop_requested=1)
    with pytest.raises(checkpoints.ProposalNotSent):
        checkpoints.durable_proposal(job,1,lambda:pytest.fail('must not send while paused'))
    assert checkpoints.proposal_state(job,1)==saved
