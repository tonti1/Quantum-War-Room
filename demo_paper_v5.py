"""Offline supplied-paper adaptation demo; never a replication or live API call."""
import os
os.environ['QWR_OFFLINE']='1'
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd
import core

DOI='10.1016/j.jfineco.2011.11.003'
PASSAGE='with a 1-month holding period'


def demonstrate(destination,metadata,pdf,identity_attested=False):
    if identity_attested is not True:raise ValueError('Confirm supplied PDF identity; demo does not verify it over the network')
    destination=Path(destination).resolve();destination.mkdir(parents=True,exist_ok=False)
    core.DB=destination/'state.db';core.DATA=destination;core.REPORTS=destination
    core.initialize()
    import paper_evidence as papers
    from paper_assessment import assess
    body=Path(metadata).read_bytes()
    source=papers.import_identifier('doi',DOI,lambda url:body)
    attached=papers.attach_pdf(source,pdf,identity_attested=True,max_chars=180000)
    reviewed=papers.examine(attached,PASSAGE,
        'Selected section 4 describes monthly holding; the proposed intraday experiment is a different hypothesis.',
        'Different horizon, instrument coverage, sizing and ATR exits. Not replication or verified intraday profitability.',
        'supplied-paper-demo-review')
    citation={'source_id':reviewed,'passage':PASSAGE}
    assessed=assess(reviewed,{'relation':'derived_hypothesis',
        'differences':'Intraday NQ return/RMS signal, threshold entry and fixed ATR exits replace the documented monthly methodology.',
        'reviewer':'supplied-paper-demo-review','criteria':{},'data_periods':[],
        'limitations':'Only a selected passage is examined; no statistical or economic score is inferred.',
        'findings':{'methodology':{'interpretation':'Monthly holding horizon appears in the selected passage.','citation':citation}}})
    from scientific_research import demo_hypothesis
    from scientific_proposal import POLICY
    r={'op':'return','window':1,'args':[{'op':'field','name':'Close'}]}
    formula={'version':4,'threshold':.3,'expression':{'op':'div','args':[
        {'op':'return','window':24,'args':[{'op':'field','name':'Close'}]},
        {'op':'sqrt','args':[{'op':'mean','window':48,'args':[{'op':'mul','args':[r,r]}]}]}]}}
    hypothesis=demo_hypothesis()
    hypothesis.update(origin='paper_extrapolation',sources=[assessed],mathematical_family='intraday_return_rms_derived',
        hypothesis='A positive trailing return normalized by past RMS predicts sufficient next-open continuation after costs.',
        rationale='Derived hypothesis only: test shorter-horizon persistence; the cited paper does not establish this intraday rule.',
        failure_modes='Reject when net PF, drawdown, costs, sample size or stability fail preregistered gates.',
        assumptions='Past OHLC is observable at close; no claim of monthly model replication.',frequency='15min synthetic demo')
    proposal={'version':5,'research_lab':'C','hypothesis':hypothesis,'formula':formula,'execution_policy_id':POLICY}
    dates=pd.date_range('2025-01-01',periods=6000,freq='15min',tz='UTC')
    x=20000+np.random.default_rng(85).normal(0,3,len(dates)).cumsum()
    data=destination/'synthetic.csv'
    pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},index=dates).to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_v42':True,
         'scientific_labs':True,'proposal_contract_version':5,'scientific_source_ids':[assessed],
         'research_policy':'ROBUST_EDGE_FIRST','research_allocation':[100,0,0],
         'scientific_max_hypotheses':1,'max_attempts':1,'max_requests':1,'max_drawdown_strategy_pct':4,
         'scientific_paper_period_guard':True}
    job=core.new_job(data,cfg,'fixture');calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kw):calls.append(1);return SimpleNamespace(text=json.dumps(proposal))
    import discovery_v4
    from google import genai
    with patch.object(genai,'Client',Client),patch.dict(os.environ,{'GEMINI_API_KEY':'mock-no-network','QWR_QUOTA_DB':str(destination/'fixture-quota.db')}):
        results=discovery_v4.run(job)
        assert discovery_v4.run(job)==results
    from experiment_archive import export_bundle,replay
    with core.connect() as db:ids=[r[0] for r in db.execute('SELECT experiment_id FROM experiment_manifests')]
    if not ids or len(calls)!=1:raise RuntimeError('Paper hypothesis did not reach deterministic backtesting')
    report={'job':job,'source_id':assessed,'source_scope':'selected_passage_only',
            'metadata_scope':'supplied_metadata_replay_not_live_verification','replication':False,
            'simulated_calls':len(calls),'real_calls':0,'backtests':len(ids),'results':results,
            'replay':replay(export_bundle(core.DB,ids[0],destination/'bundle'),destination/'replay.md'),
            'final_holdout_evaluated':False}
    (destination/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (destination/'REPORT.md').write_text('# Paper-derived synthetic experiment\n\nNot a replication, profitability claim or full-paper review.\n\n```json\n'+json.dumps(report,indent=2)+'\n```\n',encoding='utf-8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',required=True,type=Path);p.add_argument('--metadata',required=True,type=Path)
    p.add_argument('--pdf',required=True,type=Path);p.add_argument('--attest-source-identity',action='store_true')
    a=p.parse_args();result=demonstrate(a.demo,a.metadata,a.pdf,a.attest_source_identity)
    print(json.dumps({k:result[k] for k in ('job','source_id','simulated_calls','real_calls','backtests','replay','final_holdout_evaluated')}))
