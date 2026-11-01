import json
import numpy as np
import pandas as pd
import core,worker
from funding_profiles import apply_profile
from academic_protocol import academic_protocol
from engine import BASE_SPECS


def test_protocol_page_number_requires_attached_pdf_extract():
    paper={'title':'Ejemplo','id':'orb_stocks','url':'https://papers.ssrn.com/example',
           'source_scope':'Solo resumen','full_text_available':False,'text':'Resumen del paper.'}
    protocol=academic_protocol(BASE_SPECS,paper,{'cited_pages':[1,5],
                         'source_claim':'Supuesto por revisar'})
    assert protocol['audit_passed']
    assert protocol['reproduction_status']=='ADAPTACIÓN EXPERIMENTAL, NO RÉPLICA'
    assert protocol['cited_pages_available_in_extract']==[]
    paper['full_text_available']=True
    paper['text']='[PÁGINA 1] Texto extraído.'
    protocol=academic_protocol(BASE_SPECS,paper,{'cited_pages':[1,5]})
    assert protocol['cited_pages_available_in_extract']==[1]


def test_full_mission_generates_walkforward_report(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'db.sqlite')
    monkeypatch.setattr(worker,'REPORTS',tmp_path)
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**k:BASE_SPECS)
    monkeypatch.setattr(worker,'export_obsidian',lambda *a,**k:None)
    monkeypatch.setattr(worker,'save_figures',lambda *a,**k:[])
    index=[]
    for day in pd.bdate_range('2025-01-06',periods=155):
        index.extend(pd.date_range(day.strftime('%Y-%m-%d')+' 09:30',
                                   periods=26,freq='15min',tz='America/New_York'))
    idx=pd.DatetimeIndex(index).tz_convert('UTC')
    rng=np.random.default_rng(11)
    close=21800+np.cumsum(rng.normal(0,8,len(idx)))
    o=np.r_[close[0],close[:-1]]
    path=tmp_path/'hist.csv'
    pd.DataFrame({'datetime':idx,'Open':o,'High':np.maximum(o,close)+3,
        'Low':np.minimum(o,close)-3,'Close':close}).to_csv(path,index=False)
    cfg={**core.DEFAULTS,**apply_profile('zero'),
         'max_attempts':1,'research_mode':'fixed','max_requests':1,
         'mc_runs':20,'wfa_max_folds':2,'wfa_candidates_per_family':2,
         'diagnostic_walkforward':True}
    job=core.new_job(path,cfg,'gemini-mock')
    worker.run(job)
    assert core.get_job(job)['status']=='COMPLETADO'
    result=json.loads((tmp_path/f'{job}_resultado.json').read_text())
    assert result['walk_forward']['available']
    assert len(result['walk_forward']['folds'])==2
    assert 'paper_protocol_audit' in result
    assert not result['validated_candidate']
    report=(tmp_path/f'{job}_reporte.md').read_text(encoding='utf-8')
    assert 'walk-forward' in report
    assert 'Protocolo académico auditable' in report
    assert 'PnL WFA test' in report
    ind=(tmp_path/f'{job}_hipotesis_breakout.md').read_text(encoding='utf-8')
    assert 'Validación cronológica independiente' in ind
