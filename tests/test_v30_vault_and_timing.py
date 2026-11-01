"""Nuevas tablas: evidencia de dataset, tiempos físicos, Vault y comparaciones."""
import json
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

import core
from engine import BASE_SPECS
from research_registry import (write_data_snapshot,get_data_snapshot,begin_execution,
        finish_execution,get_test_executions,upsert_candidate,get_candidates,
        get_candidate,attach_oos_evidence,check_compatible_candidates,
        compare_portfolio,get_comparisons,export_test_timeline,record_test_backtest)
from temporal_split import split_by_sessions


@pytest.fixture
def local_env(tmp_path,monkeypatch):
    data=tmp_path/'data';data.mkdir()
    monkeypatch.setattr(core,'DB',tmp_path/'test_db.sqlite')
    monkeypatch.setattr(core,'DATA',data)
    monkeypatch.setattr(core,'REPORTS',tmp_path/'reports')
    (tmp_path/'reports').mkdir()
    core.initialize()
    dates=[]
    for day in pd.bdate_range('2025-05-01',periods=75):
        dates.extend(pd.date_range(day.strftime('%Y-%m-%d')+' 09:30',periods=35,freq='15min',tz='America/New_York'))
    dates=pd.DatetimeIndex(dates).tz_convert('UTC')
    rng=np.random.default_rng(13)
    c=21000+np.cumsum(rng.normal(0,4,len(dates)))
    o=np.r_[c[0],c[:-1]]
    frame=pd.DataFrame({'Open':o,'High':np.maximum(o,c)+3,'Low':np.minimum(o,c)-3,'Close':c},index=dates)
    src=data/'bars.csv'
    frame.to_csv(src,index_label='datetime')
    job=core.new_job(src,{**core.DEFAULTS,'funding_profile':'zero'},'test-model')
    cut,meta=split_by_sessions(frame)
    snapshot=write_data_snapshot(job,src,frame,cut,meta,15.)
    return job,src,frame,cut,snapshot,tmp_path


def test_lineage_saves_real_filename_hash_dates_and_sessions(local_env):
    job,src,frame,cut,snap,_=local_env
    assert snap['source_name']=='bars.csv'
    assert len(snap['file_sha256'])==64
    assert snap['bars']==len(frame)
    assert snap['dev_end_utc']==str(frame.index[cut-1])
    assert snap['holdout_start_utc']==str(frame.index[cut])
    assert snap['all_sessions']>=60
    assert get_data_snapshot(job)['file_sha256']==snap['file_sha256']


def test_physical_start_end_separated_from_historical_dates(local_env):
    job,src,frame,cut,snap,tmp=local_env
    execution,started=begin_execution(job,'MONTE_CARLO','validacion',('trend',),frame.iloc[:cut],1)
    finish_execution(execution,started,result={'runs':50})
    record_test_backtest(job,frame.iloc[:cut],('trend',),started,started+.2,
                         {'profit_factor':1.3,'total_pnl_usd':250,'trades':24,'status':'PERIODO_FINALIZADO'})
    rows=get_test_executions(job)
    assert len(rows)==2
    assert all(row['start_utc'].endswith('+00:00') for row in rows)
    assert all(row['end_utc'].endswith('+00:00') for row in rows)
    assert all('2025-' in row['historical_start_utc'] for row in rows)
    assert any(x['test_type']=='BACKTEST' and x['duration_seconds']>=.19 for x in rows)
    md=export_test_timeline(job,tmp).read_text()
    assert 'Inicio real' in md and '2025-' in md
    assert str(job) in md


def _assessment(good):
    b={'profit_factor':1.5 if good else .6,'total_pnl_usd':300 if good else -120,
       'max_drawdown_pct':-1.7,'trades':22,'status':'PERIODO_FINALIZADO'}
    return {'approved_train':good,'reasons':[] if good else ['pf_base_inferior_1_20'],
            'base':b,'stress':dict(b)}


def test_candidates_separate_train_from_oos_and_not_persist_as_certified(local_env):
    job,src,frame,cut,snap,_=local_env
    config={**core.DEFAULTS,'funding_profile':'zero'}
    cid=upsert_candidate(job,1,'trend',BASE_SPECS['trend'],_assessment(True),config)
    assert cid.startswith('QWR-')
    assert get_candidate(cid)['status']=='PROMETEDORA_TRAIN'
    # otro intento mismo spec+dataset no duplica el ID
    assert upsert_candidate(job,2,'trend',BASE_SPECS['trend'],_assessment(True),config)==cid
    assert len(get_candidates())==1
    attach_oos_evidence(job,1,'trend',BASE_SPECS['trend'],
                        {'trades':25,'profit_factor':1.28,'total_pnl_usd':350,'status':'PERIODO_FINALIZADO'},
                        {'verdict':'TEST_PRELIMINAR'})
    assert get_candidate(cid)['status']=='OOS_FAVORABLE_NO_CERTIFICADA'
    assert 'CERTIFICADA' in get_candidate(cid)['status']  # no se almacena VALIDADA real


def test_portfolio_rejects_incompatible_data_or_repeated_family(local_env):
    job,src,frame,cut,snap,_=local_env
    cfg={**core.DEFAULTS,'funding_profile':'zero'}
    a=upsert_candidate(job,1,'trend',BASE_SPECS['trend'],_assessment(True),cfg)
    b=upsert_candidate(job,1,'reversion',BASE_SPECS['reversion'],_assessment(True),cfg)
    assert check_compatible_candidates([get_candidate(a),get_candidate(b)])['initial_balance']==100000
    with pytest.raises(ValueError,match='misma candidata'):
        check_compatible_candidates([get_candidate(a),get_candidate(a)])


def test_portfolio_comparison_is_only_development_and_records_both_times(local_env,monkeypatch):
    job,src,frame,cut,snap,_=local_env
    cfg={**core.DEFAULTS,'funding_profile':'zero'}
    a=upsert_candidate(job,1,'trend',BASE_SPECS['trend'],_assessment(True),cfg)
    b=upsert_candidate(job,1,'reversion',BASE_SPECS['reversion'],_assessment(True),cfg)
    result=compare_portfolio([a,b])
    assert result['status']=='DIAGNOSTICO_TRAIN'
    assert result['duration_seconds']>=0
    assert result['start_history_utc'] == str(frame.index.min())
    assert result['end_history_utc'] == str(frame.index[cut-1])
    assert get_comparisons()[0]['comparison_id']==result['comparison_id']
