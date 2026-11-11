import copy
import json
import numpy as np
import pandas as pd
import pytest
import core
import discovery_v4 as discovery
import v4_lifecycle as lifecycle
import autonomous_campaign as campaign


def dataset(tmp_path):
    index=pd.date_range('2025-01-01',periods=6000,freq='15min',tz='UTC')
    x=20000+np.random.default_rng(17).normal(0,4,len(index)).cumsum()
    frame=pd.DataFrame({'Open':x,'High':x+5,'Low':x-5,'Close':x},index=index)
    path=tmp_path/'synthetic.csv';frame.to_csv(path,index_label='datetime')
    return path,frame


def job(tmp_path,**extra):
    path,frame=dataset(tmp_path)
    jid=core.new_job(path,{**core.DEFAULTS,'v4_pipeline':True,'max_attempts':1,'max_requests':0,**extra},'mock')
    return jid,frame


def test_partition_and_illegal_transition(tmp_path):
    jid,frame=job(tmp_path)
    train,windows,end,_=lifecycle.partition(frame)
    assert train.index[-1]<windows[0].index[0]<windows[0].index[-1]<windows[1].index[0]
    assert windows[1].index[-1]<frame.index[end]
    lifecycle.transition(jid,1,'HIPOTESIS')
    with pytest.raises(ValueError):lifecycle.transition(jid,1,'OOS_FAVORABLE_NO_CERTIFICADA')


def test_real_runner_resume_does_not_duplicate_backtests_or_generation(tmp_path,monkeypatch):
    import engine
    jid,frame=job(tmp_path)
    real=engine._backtest_impl;calls=[]
    def interrupt(*a,**kw):
        calls.append(1)
        if len(calls)==2:raise OSError('simulated shutdown')
        return real(*a,**kw)
    monkeypatch.setattr(engine,'_backtest_impl',interrupt)
    discovery.run(jid,discovery.demo_specs)
    assert core.get_job(jid)['status']=='PAUSADO'
    with core.connect() as db:
        original=[tuple(r) for r in db.execute('SELECT * FROM experiment_manifests')]
        before=[tuple(r) for r in db.execute('SELECT * FROM counter_ledger')]
    assert len(original)==1
    monkeypatch.setattr(engine,'_backtest_impl',real)
    discovery.run(jid,lambda *a:pytest.fail('proposal resent'))
    assert core.get_job(jid)['status']=='COMPLETADO'
    with core.connect() as db:
        after=[tuple(r) for r in db.execute('SELECT * FROM experiment_manifests')]
        ledger=[tuple(r) for r in db.execute('SELECT * FROM counter_ledger')]
    assert all(r in after for r in original) and all(r in ledger for r in before)
    discovery.run(jid,lambda *a:pytest.fail('proposal resent'))
    with core.connect() as db:assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==len(after)


@pytest.mark.parametrize('favorable',[True,False])
def test_frozen_forward_and_vault_without_holdout(tmp_path,monkeypatch,favorable):
    jid,frame=job(tmp_path)
    seen=[]
    def trained(train,specs,family,cfg,stop,**kw):
        seen.append(train.index[-1])
        return {'specs':specs,'approved_train':True,'reasons':[],'base':{},'stress':{},'windows':[],'score':1}
    monkeypatch.setattr(discovery,'optimize',trained)
    import engine
    def evaluate(data,specs,cfg,active_families):
        assert data.index[0]>seen[0]
        return {'summary':{'profit_factor':1.3 if favorable else 1.1,'trades':30,'total_pnl_usd':50,'max_drawdown_pct':-1,'status':'OK'}}
    monkeypatch.setattr(engine,'backtest',evaluate)
    discovery.run(jid,discovery.demo_specs)
    state='OOS_FAVORABLE_NO_CERTIFICADA' if favorable else 'OOS_RECHAZADA'
    verdict=discovery.memory('v4-forward:'+jid,'1')
    assert verdict['state']==state and len(verdict['windows'])==4
    from research_registry import get_candidates
    candidate=get_candidates()[0]
    assert candidate['status']==state
    assert not json.loads(candidate['holdout_json'] or '{}')
    assert 'OOS' not in json.dumps(discovery.memory('v4:'+jid,'1').get('reasons'))
    monkeypatch.setattr(engine,'backtest',lambda *a,**kw:pytest.fail('forward repeated'))
    discovery.run(jid,lambda *a:pytest.fail('generation repeated'))


def test_campaign_routes_real_v4_with_fake_gemini_and_monitor(tmp_path,monkeypatch):
    from google import genai
    from types import SimpleNamespace
    path,frame=dataset(tmp_path)
    cid=campaign.new_campaign(path,{**core.DEFAULTS,'v4_pipeline':True},'mock',max_cycles=2,batch_attempts=2,gemini_per_cycle=2)
    calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kw):
            calls.append(kw['contents'])
            if len(calls)==1:return SimpleNamespace(text='{}')
            specs=copy.deepcopy(discovery.BASE_SPECS)
            for family in specs:specs[family]=discovery.demo_specs(1,family,[])[family]
            return SimpleNamespace(text=json.dumps(specs))
    monkeypatch.setenv('GEMINI_API_KEY','mock-no-network')
    monkeypatch.setattr(genai,'Client',Client)
    monkeypatch.setattr(campaign,'inspect_completed',lambda *a:pytest.fail('legacy replay inspector used'))
    monkeypatch.setattr(campaign,'save_campaign_report',lambda *a:None)
    import sqlite3
    original=discovery.optimize;attempted=[]
    def temporary_lock(*a,**kw):
        attempted.append(1)
        if len(attempted)==1:raise sqlite3.OperationalError('database is locked')
        return original(*a,**kw)
    monkeypatch.setattr(discovery,'optimize',temporary_lock)
    campaign.run(cid)
    assert campaign.get(cid)['cycles']==2
    assert len(calls)==4 and campaign.get(cid)['api_requests']==4
    stats=lifecycle.monitor(cid)
    assert stats['unique_hypotheses'] and stats['rejected_formulas']==1
    assert stats['variants']==18
    assert not campaign.holdout_result(cid)
    campaign.run(cid)
    assert len(calls)==4 and lifecycle.monitor(cid)==stats


def test_pause_cancel_and_budget(tmp_path):
    jid,_=job(tmp_path,max_requests=0)
    discovery.run(jid)
    assert core.get_job(jid)['status']=='PAUSADO'
    core.update_job(jid,stop_requested=2,status='CANCELADO')
    discovery.run(jid,lambda *a:pytest.fail('cancelled generation'))
    assert core.get_job(jid)['status']=='CANCELADO'


def test_streamlit_monitor_renders_durable_counts(tmp_path):
    from streamlit.testing.v1 import AppTest
    path,_=dataset(tmp_path)
    cid=campaign.new_campaign(path,{**core.DEFAULTS,'v4_pipeline':True},'mock',max_cycles=1)
    jid=core.new_job(path,core.DEFAULTS,'mock',campaign_id=cid)
    lifecycle.transition(jid,1,'HIPOTESIS',{'formula_id':'synthetic'})
    lifecycle.transition(jid,1,'RECHAZADA_FORMULA',{'reasons':['Invalid field']})
    # Streamlit/Arrow cold imports can exceed 20s on Windows; this is a UI
    # startup deadline, not a statistical threshold or relaxed assertion.
    app=AppTest.from_string("from campaign_page import render_math_monitor\nrender_math_monitor("+repr(cid)+")").run(timeout=60)
    assert not app.exception
    assert [m.value for m in app.metric]==['1','1','0']
    assert 'Invalid field' in str(app.dataframe[0].value)


def test_changed_forward_data_refuses_resume(tmp_path):
    jid,frame=job(tmp_path)
    discovery.run(jid,discovery.demo_specs)
    path=core.get_job(jid)['data_path']
    frame.iloc[-500:]*=1.01
    frame.to_csv(path,index_label='datetime')
    with pytest.raises(ValueError,match='Research input changed'):
        discovery.run(jid,lambda *a:pytest.fail('regenerated'))


def test_killed_v4_process_recovers_saved_manifest(tmp_path):
    import subprocess,sys
    jid,_=job(tmp_path)
    script='''
import os
os.environ['QWR_OFFLINE']='1'
from pathlib import Path
import core
core.DB=Path(%r)
core.REPORTS=Path(%r)
import engine,discovery_v4
original=engine._backtest_impl
calls=[]
def crash(*a,**kw):
    calls.append(1)
    if len(calls)==2:os._exit(23)
    return original(*a,**kw)
engine._backtest_impl=crash
discovery_v4.run(%r,discovery_v4.demo_specs)
''' % (str(core.DB),str(core.REPORTS),jid)
    child=subprocess.run([sys.executable,'-c',script],timeout=45,capture_output=True)
    assert child.returncode==23,child.stderr.decode(errors='replace')
    with core.connect() as db:
        record=tuple(db.execute('SELECT * FROM experiment_manifests').fetchone())
        assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==1
    discovery.run(jid,lambda *a:pytest.fail('proposal after crash was resent'))
    assert core.get_job(jid)['status']=='COMPLETADO'
    with core.connect() as db:
        assert record in [tuple(r) for r in db.execute('SELECT * FROM experiment_manifests')]


def test_pause_during_train_and_resume(tmp_path,monkeypatch):
    import engine
    jid,_=job(tmp_path)
    original=engine._backtest_impl
    def pause(*a,**kw):
        answer=original(*a,**kw)
        core.update_job(jid,stop_requested=1)
        return answer
    monkeypatch.setattr(engine,'_backtest_impl',pause)
    discovery.run(jid,discovery.demo_specs)
    assert core.get_job(jid)['status']=='PAUSADO'
    monkeypatch.setattr(engine,'_backtest_impl',original)
    discovery.run(jid,lambda *a:pytest.fail('repeat generation'))
    assert core.get_job(jid)['status']=='COMPLETADO'


def test_v4_429_retry_is_bounded_and_counted(tmp_path,monkeypatch):
    from google import genai
    from types import SimpleNamespace
    import gemini_quota
    jid,_=job(tmp_path,max_requests=2)
    calls=[];noted=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kw):
            calls.append(1)
            if len(calls)==1:
                from google.genai.errors import ClientError
                raise ClientError(429,{'error':{'message':'requests per minute'}})
            return SimpleNamespace(text=json.dumps(discovery.demo_specs(1,'trend',[])))
    monkeypatch.setattr(genai,'Client',Client)
    monkeypatch.setenv('GEMINI_API_KEY','mock')
    monkeypatch.setattr(gemini_quota,'note_rate_limit',lambda exc:noted.append(str(exc)))
    discovery.run(jid)
    assert len(calls)==2 and len(noted)==1
    assert core.get_job(jid)['requests']==2 and core.get_job(jid)['status']=='COMPLETADO'
    with core.connect() as db:
        assert db.execute('SELECT count(*) FROM gemini_request_slots').fetchone()[0]==2


def test_training_memory_excludes_forward_outcomes():
    discovery.remember('v4-science','a',{'training_dataset_sha256':'data','family':'trend','reasons':['train_costs']})
    discovery.remember('v4-forward:job','1',{'training_dataset_sha256':'data','reasons':['OOS_secret']})
    discovery.remember('v4-rejections','b',{'training_dataset_sha256':'data','reasons':['invalid_formula']})
    memory=discovery.training_memory('data')
    assert len(memory)==2 and 'OOS_secret' not in json.dumps(memory)
    assert discovery.training_memory('different_data')==[]


def test_full_streamlit_campaign_monitor(tmp_path):
    from streamlit.testing.v1 import AppTest
    path,_=dataset(tmp_path)
    cid=campaign.new_campaign(path,{**core.DEFAULTS,'v4_pipeline':True},'mock',max_cycles=1)
    app=AppTest.from_string("from campaign_page import _render_campaign_monitor\n_render_campaign_monitor("+repr(cid)+")").run(timeout=60)
    assert not app.exception
    assert any(m.label=='Hipótesis únicas (fórmulas)' for m in app.metric)
    assert any('Reanudar campaña' in b.label for b in app.button)


def test_legacy_training_exposure_blocks_false_oos(tmp_path,monkeypatch):
    from research_registry import write_data_snapshot
    from temporal_split import split_by_sessions
    jid,frame=job(tmp_path)
    old=core.new_job(core.get_job(jid)['data_path'],core.DEFAULTS,'mock')
    end,meta=split_by_sessions(frame)
    write_data_snapshot(old,core.get_job(jid)['data_path'],frame,end,meta,15)
    def trained(train,specs,family,cfg,stop,**kw):
        return {'specs':specs,'approved_train':True,'reasons':[],'base':{},'stress':{},'score':1}
    monkeypatch.setattr(discovery,'optimize',trained)
    import engine
    monkeypatch.setattr(engine,'backtest',lambda *a,**kw:pytest.fail('contaminated OOS evaluated'))
    discovery.run(jid,discovery.demo_specs)
    verdict=discovery.memory('v4-forward:'+jid,'1')
    assert verdict['state']=='SIN_MUESTRA'
    assert verdict['reasons']==['forward_previously_used_for_training']
