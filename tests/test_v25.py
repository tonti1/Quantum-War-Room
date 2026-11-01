"""Cobertura nueva: fuentes bibliográficas, PDF, cancelación y señales de V2.5."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine import BASE_SPECS, validate_specs, backtest, indicators, intraday_momentum_signal
from research_sources import PAPERS, read_pdf, research_context, save_pdf


def make_session(days=7):
    dates=[]
    for d in pd.bdate_range('2026-05-04',periods=days):
        dates.extend(pd.date_range(d.strftime('%Y-%m-%d')+' 09:30',periods=26,freq='15min',tz='America/New_York'))
    idx=pd.DatetimeIndex(dates).tz_convert('UTC')
    n=len(idx)
    clos=20000+np.arange(n)*.4
    op=clos-.1
    return pd.DataFrame({'Open':op,'High':clos+.4,'Low':clos-.5,'Close':clos},index=idx)


def test_dynamic_signal_kinds_accept_and_reject():
    specs={f:dict(s) for f,s in BASE_SPECS.items()}
    specs['trend']['signal_kind']='intraday_momentum'
    specs['reversion']['signal_kind']='zscore'
    specs['breakout']['mode']='momentum_close'
    clean=validate_specs(specs)
    assert clean['trend']['signal_kind']=='intraday_momentum'
    assert clean['breakout']['mode']=='momentum_close'
    specs['trend']['signal_kind']='exec_shell'
    with pytest.raises(ValueError): validate_specs(specs)


def test_momentum_signal_has_no_preopen_lookahead():
    df=make_session()
    signal=intraday_momentum_signal(df)
    dt=df.index.tz_convert('America/New_York')
    assert not np.any(signal[(dt.hour<15)])
    assert np.any(signal==1)
    specs={f:dict(s) for f,s in BASE_SPECS.items()}
    specs['trend']['signal_kind']='intraday_momentum'
    specs['reversion']['signal_kind']='zscore'
    specs['breakout']['mode']='momentum_close'
    signals,atr=indicators(df,specs)
    assert set(signals)=={'trend','reversion','breakout'}
    assert np.isfinite(atr[-1])


def test_paper_abstract_scope_is_explicit():
    x=research_context('momentum_etfs')
    assert 'ssrn' in x['url']
    assert not x['full_text_available']
    assert x['source_scope'].startswith('Resumen')
    with pytest.raises(ValueError):research_context('paper_inventado')


def test_pdf_read_and_provenance(tmp_path):
    pytest.importorskip("reportlab.pdfgen")
    from reportlab.pdfgen import canvas
    from io import BytesIO
    memory=BytesIO()
    c=canvas.Canvas(memory)
    c.drawString(50,750,'Empirical research document: Opening Range Breakout hypothesis.' )
    c.drawString(50,700,'Methods and data: sample, results, independent replication required. '*4)
    c.save()
    path=save_pdf(memory.getvalue(),tmp_path)
    x=research_context('orb_stocks',str(path))
    assert x['full_text_available']
    assert x['pages_read']==1
    assert '[PÁGINA 1]' in x['text']
    with pytest.raises(ValueError): save_pdf(b'not pdf',tmp_path)


def test_cancel_saves_job_and_finishes(tmp_path,monkeypatch):
    import core,worker
    monkeypatch.setattr(core,'DB',tmp_path/'cancel.sqlite')
    cfg=dict(core.DEFAULTS)
    j=core.new_job('datos.csv',cfg,'gemini-mock')
    core.update_job(j,stop_requested=2)
    assert worker.interrupted(j)
    got=core.get_job(j)
    assert got['status']=='CANCELADO'
    assert got['finished_at'] is not None
    assert core.get_events(j)


def test_cancel_before_worker_starts(tmp_path,monkeypatch):
    import core,worker
    monkeypatch.setattr(core,'DB',tmp_path/'prelaunch.db')
    j=core.new_job('not_needed.csv',{**core.DEFAULTS,'paper_id':'momentum_etfs'},'mock')
    core.update_job(j,stop_requested=2)
    worker.run(j)
    assert core.get_job(j)['status']=='CANCELADO'


def test_research_notes_exported_with_selected_paper(tmp_path,monkeypatch):
    import core,worker
    monkeypatch.setattr(core,'DB',tmp_path/'mission.sqlite')
    monkeypatch.setattr(worker,'REPORTS',tmp_path)
    monkeypatch.setattr(worker,'export_obsidian',lambda *a,**k:None)
    monkeypatch.setattr(worker,'save_figures',lambda *a,**k:[])
    specs={k:dict(v) for k,v in BASE_SPECS.items()}
    specs['trend']['signal_kind']='intraday_momentum'
    specs['breakout']['mode']='momentum_close'
    specs['_research_notes']={'trend':{'mechanism':'Momentum primera media hora',
                                       'rejection':'PnL neto OOS negativo'}}
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**kw:specs)
    rng=np.random.default_rng(11)
    idx=pd.date_range('2026-05-01',periods=2100,freq='15min',tz='UTC')
    price=21500+np.cumsum(rng.normal(0,7,len(idx)))
    path=tmp_path/'bars.csv'
    op=np.r_[price[0],price[:-1]]
    pd.DataFrame({'datetime':idx,'Open':op,
                  'High':np.maximum(op,price)+8,'Low':np.minimum(op,price)-8,'Close':price}).to_csv(path,index=False)
    cfg={**core.DEFAULTS, 'max_attempts':1,'max_requests':1,'research_mode':'fixed',
         'mc_runs':20,'paper_id':'momentum_etfs'}
    j=core.new_job(path,cfg,'gemini-mock')
    worker.run(j)
    assert core.get_job(j)['status']=='COMPLETADO'
    data=json.loads((tmp_path/f'{j}_resultado.json').read_text())
    assert data['paper_source']['id']=='momentum_etfs'
    assert data['research_notes']['trend']['mechanism']=='Momentum primera media hora'
    assert data['hypotheses']['trend']['agent_hypothesis']=='Momentum primera media hora'
    md=(tmp_path/f'{j}_hipotesis_trend.md').read_text()
    assert 'Momentum primera media hora' in md
