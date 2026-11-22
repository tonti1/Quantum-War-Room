import json
import numpy as np
import pandas as pd
import pytest
from data_auditor import audit, load_raw, digest
from statistical_validator import default_contract, study, adjusted_pvalues, block_inference


def data(seed=42,edge=False,n=6000):
    rng=np.random.default_rng(seed)
    index=pd.date_range('2024-01-01',periods=n,freq='15min',tz='UTC')
    marker=rng.choice([-1.,1.],n)
    increments=rng.normal(0,.5,n)
    if edge:increments[2:]+=marker[:-2]*2
    opening=10000+np.cumsum(increments)
    close=opening+marker*.1
    return pd.DataFrame({'Open':opening,'High':np.maximum(opening,close)+.2,
                         'Low':np.minimum(opening,close)-.2,'Close':close},index=index)


def formula():
    return {'version':4,'expression':{'op':'sub','args':[{'op':'field','name':'Close'},{'op':'field','name':'Open'}]},'threshold':.05}


def specification(frame):
    return default_contract(formula(),frame,{'hypothesis':'Signed intrabar displacement predicts next open return','rationale':'Synthetic test only'},
        {'point_value_per_lot':1.,'commission_roundtrip_usd_per_lot':0.,'spread_points':0.,'slippage_points':0.,
         'statistical_horizons':[1],'scientific_max_hypotheses':1,'statistical_criteria':{
            'min_events':30,'min_sessions':10,'bootstrap':999,'block_sessions':3,'embargo_bars':1}})


def codes(result):return {a['code'] for a in result['anomalies']}


def test_audit_preserves_and_rejects_integrity():
    frame=data(n=100);before=digest(frame)
    assert audit(frame)['status']=='PASS_WITH_WARNINGS'
    assert digest(frame)==before
    broken=pd.concat([frame.iloc[:2],frame.iloc[:1],frame.iloc[2:]])
    broken.iloc[1,1]=0
    r=audit(broken)
    assert r['status']=='FAIL' and {'DUPLICATE_TIMESTAMP','UNSORTED_TIMESTAMPS','INVALID_OHLC'}<=codes(r)
    assert audit(frame.iloc[:0])['status']=='FAIL'
    frame.iloc[3,0]=np.nan
    assert 'INVALID_PRICE' in codes(audit(frame))


def test_calendar_closures_missing_frequency_dst():
    index=pd.date_range('2024-03-08 14:30', '2024-03-11 20:00',freq='30min',tz='UTC')
    local=index.tz_convert('America/New_York')
    keep=(local.weekday<5)&(local.hour*60+local.minute>=570)&(local.hour*60+local.minute<960)
    frame=data(n=int(keep.sum()));frame.index=index[keep]
    cfg={'frequency':'30min','calendar':{'timezone':'America/New_York','weekly':[[d,'09:30','16:00'] for d in range(5)]}}
    assert 'MISSING_TRADING_BARS' not in codes(audit(frame,cfg))
    assert 'MISSING_TRADING_BARS' in codes(audit(frame.drop(frame.index[4]),cfg))
    cfg['calendar']['holidays']=['2024-03-11']
    assert 'OUTSIDE_CALENDAR' in codes(audit(frame,cfg))


def test_mt5_timezone_volume_rollover(tmp_path):
    path=tmp_path/'mt5.csv'
    path.write_text('<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<SPREAD>\n2024.11.03\t01:30:00\t10\t11\t9\t10\t100\t2\n')
    assert 'TIMEZONE_UNKNOWN' in codes(audit(load_raw(path)))
    assert 'INVALID_TIMESTAMP' in codes(audit(load_raw(path,'America/New_York')))
    f=data(n=40);f['TickVolume']=100;f['Contract']=['NQH']*20+['NQM']*20
    r=audit(f,{'instrument':{'volume_kind':'tick'}},{'real_volume':True,'order_flow':True})
    assert {'CONTRACT_SWITCH_REVIEW','REAL_VOLUME_REQUIRED','ORDER_FLOW_UNAVAILABLE'}<=codes(r)


def test_anomalies_are_reviews_not_automatic_errors():
    f=data(n=100);f.iloc[50:]*=2
    r=audit(f)
    assert 'EXTREME_RETURN_REVIEW' in codes(r) and r['status']=='PASS_WITH_WARNINGS'
    f['Spread']=-1
    assert audit(f)['status']=='FAIL'


def test_optional_missing_volume_does_not_block_ohlc_hypothesis():
    f=data(n=100);f['Volume']=np.nan
    assert audit(f)['status']=='PASS_WITH_WARNINGS'
    assert audit(f,requirements={'volume':True})['status']=='FAIL'
    assert audit(f,requirements={'order_flow':True})['status']=='FAIL'


def test_metadata_cannot_substitute_missing_volume_or_costs():
    f=data(n=100)
    assert audit(f,requirements={'volume':True})['status']=='FAIL'
    assert audit(f,{'instrument':{'volume_kind':'real'}},{'real_volume':True})['status']=='FAIL'
    f['TickVolume']=100
    assert audit(f,{'instrument':{'volume_kind':'real'}},{'real_volume':True})['status']=='FAIL'
    with pytest.raises(ValueError,match='unknown is not zero'):default_contract(formula(),f,{}, {})


def test_train_memory_never_exposes_validation_statistics():
    from discovery_v4 import training_context
    record={'statistical_validation':{'scope':'VALIDATION','status':'PROMISING','tests':[{'reasons':['secret_validation']} ]}}
    assert 'statistical_train' not in training_context(record)
    record['statistical_validation']['scope']='TRAIN'
    assert training_context(record)['statistical_train']['reasons']==['secret_validation']


def test_overnight_calendar_and_cost_domains():
    f=data(n=24);f.index=pd.date_range('2024-01-07 18:00',periods=24,freq='h',tz='America/New_York')
    cfg={'frequency':'1h','calendar':{'timezone':'America/New_York','weekly':[[6,'18:00','17:00']]}}
    r=audit(f.iloc[:23],cfg)
    assert 'MISSING_TRADING_BARS' not in codes(r) and 'OUTSIDE_CALENDAR' not in codes(r)
    assert 'INVALID_COST_POINT_VALUE' in codes(audit(f,{'costs':{'point_value':0}}))


def test_concurrent_registration_and_engine_mismatch(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import science_service as service
    f=data(n=600);s=specification(f)
    with ThreadPoolExecutor(max_workers=2) as pool:keys=list(pool.map(lambda _:service.register(f,s),range(2)))
    assert keys[0]==keys[1] and len(service.history('statistical-input'))==1
    monkeypatch.setattr(service,'implementation',lambda:{'changed':'version'})
    with pytest.raises(RuntimeError,match='version differs'):service.resume(keys[0])


def test_known_edge_and_determinism():
    f=data(edge=True);spec=specification(f)
    r=study(f,spec)
    assert r['status']=='PROMISING',r['tests']
    assert r==study(f,spec)
    assert all(pd.Timestamp(e['entry_time'])>pd.Timestamp(e['signal_time']) for e in r['events'])
    assert max(pd.Timestamp(e['exit_time']) for e in r['events'])<=f.index[-1]
    json.dumps(r,allow_nan=False)


@pytest.mark.parametrize('seed',[2,3,4,5,6])
def test_null_does_not_promote(seed):
    f=data(seed=seed);assert study(f,specification(f))['status']!='PROMISING'


def test_dependency_multiple_tests_and_leakage():
    rng=np.random.default_rng(3);x=np.repeat(rng.normal(size=100),10)
    inferred=block_inference(x,20,999,4,.05)
    assert inferred['effective_n_approx']<len(x)/2
    assert adjusted_pvalues([.01,.02,.8],'BH')==pytest.approx([.03,.03,.8])
    assert adjusted_pvalues([.04]*50)==pytest.approx([.04*sum(1/i for i in range(1,51))]*50)
    f=data();s=specification(f);s['scope']='FINAL_HOLDOUT'
    with pytest.raises(ValueError,match='sealed'):study(f,s)
    s=specification(f);s['formula']['expression']={'op':'lag','args':[{'op':'field','name':'Close'}],'window':-1}
    with pytest.raises(ValueError):study(f,s)
    assert study(f.iloc[:5],{**specification(f.iloc[:5])})['status']=='INVALID'


def test_persistence_duplicate_resume_cancel(tmp_path):
    from science_service import register,resume,get,control,history,multiplicity
    f=data(edge=True);s=specification(f)
    key=register(f,s,{'frequency':'15min'})
    assert register(f,{**s,'id':'another-name'}, {'frequency':'15min'})==key
    control(key,'CANCELLED');assert resume(key) is None
    control(key,'QUEUED');r=resume(key)
    assert r['status']=='PROMISING' and resume(key)==r
    assert len(history('statistical-result'))==1
    assert get('statistical-state',key)['status']=='COMPLETED'
    assert multiplicity(digest(f))['hypotheses']==1


def test_pause_recovery_and_tamper():
    from science_service import register,resume,get,put
    f=data(edge=True);key=register(f,specification(f),{'frequency':'15min'})
    assert resume(key,lambda:True) is None
    assert get('statistical-state',key)['status']=='PAUSED'
    assert resume(key)['status']=='PROMISING'
    payload=get('statistical-input',key);payload['hash']='altered';put('statistical-input',key,payload)
    # Returning a completed result must still verify its archived inputs.
    with pytest.raises(RuntimeError,match='dataset changed'):resume(key)


@pytest.mark.parametrize('page',['Data Auditor','Statistical Validator'])
def test_streamlit_pages(page):
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string('from science_page import render\nrender('+repr(page)+')').run(timeout=30)
    assert not app.exception
    assert app.title[0].value==page


def test_validation_freeze_exposure_and_budget():
    from science_service import register,resume
    train=data(edge=True);spec=specification(train)
    key=register(train,spec);assert resume(key)['status']=='PROMISING'
    later=data(seed=12,edge=True);later.index+=pd.Timedelta(days=100)
    validation={**spec,'scope':'VALIDATION','frozen_train_experiment':key,'dataset_sha256':digest(later)}
    with pytest.raises(ValueError,match='changed'):register(later,{**validation,'parameters':{'new':1}})
    valkey=register(later,validation);assert resume(valkey)['scope']=='VALIDATION'
    with pytest.raises(ValueError,match='Contaminated'):register(later,specification(later))
    other={**spec,'formula':{**formula(),'threshold':.07}}
    with pytest.raises(ValueError,match='budget exhausted'):register(train,other)


def test_full_sdk_audit_validator_backtest_replay(tmp_path,monkeypatch):
    import core,discovery_v4
    from google import genai
    from types import SimpleNamespace
    from scientific_research import demo_hypothesis
    from scientific_proposal import POLICY
    from experiment_archive import export_bundle,replay
    f=data(edge=True,n=12000);path=tmp_path/'train.csv';f.to_csv(path,index_label='datetime')
    raw={'version':5,'research_lab':'A','hypothesis':demo_hypothesis(), 'formula':formula(),'execution_policy_id':POLICY}
    calls=[]
    class Client:
        def __init__(self,**kwargs):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kwargs):calls.append(1);return SimpleNamespace(text=json.dumps(raw))
    monkeypatch.setattr(genai,'Client',Client);monkeypatch.setenv('GEMINI_API_KEY','fixture')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_v42':True,'proposal_contract_version':5,
        'scientific_labs':True,'max_attempts':1,'max_requests':1,'statistical_validation':True,
        'scientific_max_hypotheses':1,'scientific_cpu_seconds':600,'statistical_horizons':[1],
        'data_audit':{'frequency':'15min'},'statistical_criteria':{'bootstrap':999,'block_sessions':3,'min_sessions':10},
        'point_value_per_lot':1.,'commission_roundtrip_usd_per_lot':.1,'spread_points':.02,'slippage_points':.01}
    job=core.new_job(path,cfg,'mock');result=discovery_v4.run(job)
    assert core.get_job(job)['status']=='COMPLETADO',core.get_job(job)
    assert result[0]['statistical_validation']['status']=='PROMISING'
    with core.connect() as db:
        ids=[r[0] for r in db.execute('SELECT experiment_id FROM experiment_manifests')]
    assert ids and len(calls)==1
    assert discovery_v4.run(job)==result and len(calls)==1
    assert replay(export_bundle(core.DB,ids[0],tmp_path/'bundle'),tmp_path/'replay.md')['passed']
    from streamlit.testing.v1 import AppTest
    ui=AppTest.from_string("from science_page import render\nrender('Statistical Validator')").run(timeout=30)
    assert not ui.exception and any(m.label=='Eventos / horizontes' for m in ui.metric)
    assert any('COMPLETED' in element.value for element in ui.json)


def test_raw_duplicate_blocks_campaign_before_generation(tmp_path):
    import core,discovery_v4
    from science_service import history
    f=data(n=6000);f=pd.concat([f.iloc[:10],f.iloc[9:]])
    path=tmp_path/'duplicate.csv';f.to_csv(path,index_label='datetime')
    job=core.new_job(path,{**core.DEFAULTS,'v4_pipeline':True,'statistical_validation':True,'max_attempts':1},'mock')
    assert discovery_v4.run(job,lambda *a:pytest.fail('Generator ran before data audit'))==[]
    assert core.get_job(job)['status']=='PAUSADO'
    assert any('DUPLICATE_TIMESTAMP' in codes(r) for r in history('data-audits'))


def test_populated_data_auditor_page():
    from science_service import audit_cached
    from streamlit.testing.v1 import AppTest
    audit_cached(data(n=100),{'frequency':'15min'})
    app=AppTest.from_string("from science_page import render\nrender('Data Auditor')").run(timeout=30)
    assert not app.exception
    assert any(m.label=='Anomalías' for m in app.metric)
