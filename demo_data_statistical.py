"""Deterministic software demonstration, not evidence of a market edge."""
import os
os.environ['QWR_OFFLINE']='1'
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd


def main(destination):
    destination=Path(destination).resolve();destination.mkdir(parents=True,exist_ok=False)
    import core,worker,discovery_v4
    from google import genai
    from scientific_research import demo_hypothesis
    from scientific_proposal import POLICY
    from science_service import history
    from experiment_archive import export_bundle,replay
    core.DB=destination/'science.db';core.REPORTS=destination/'reports';core.REPORTS.mkdir()
    worker.REPORTS=core.REPORTS;core.initialize()
    rng=np.random.default_rng(42);n=12000;marker=rng.choice([-1.,1.],n)
    moves=rng.normal(0,.5,n);moves[2:]+=marker[:-2]*2
    opening=10000+np.cumsum(moves);closing=opening+marker*.1
    frame=pd.DataFrame({'Open':opening,'High':np.maximum(opening,closing)+.2,'Low':np.minimum(opening,closing)-.2,'Close':closing},
                       index=pd.date_range('2024-01-01',periods=n,freq='15min',tz='UTC'))
    path=destination/'synthetic_train.csv';frame.to_csv(path,index_label='datetime')
    formula={'version':4,'expression':{'op':'sub','args':[{'op':'field','name':'Close'},{'op':'field','name':'Open'}]},'threshold':.05}
    proposal={'version':5,'research_lab':'A','hypothesis':demo_hypothesis(),'formula':formula,'execution_policy_id':POLICY}
    calls=[]
    class Client:
        def __init__(self,**kwargs):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kwargs):calls.append(1);return SimpleNamespace(text=json.dumps(proposal))
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_v42':True,'proposal_contract_version':5,
         'scientific_labs':True,'max_attempts':1,'max_requests':1,'statistical_validation':True,'scientific_max_hypotheses':1,
         'scientific_cpu_seconds':600,'statistical_horizons':[1],'data_audit':{'frequency':'15min'},
         'statistical_criteria':{'bootstrap':999,'block_sessions':3,'min_sessions':10},
         'point_value_per_lot':1.,'commission_roundtrip_usd_per_lot':.1,'spread_points':.02,'slippage_points':.01}
    job=core.new_job(path,cfg,'mock')
    with patch.object(genai,'Client',Client),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
        result=discovery_v4.run(job)
        assert core.get_job(job)['status']=='COMPLETADO',core.get_job(job)
        assert discovery_v4.run(job)==result and len(calls)==1
    with core.connect() as db:
        experiments=[r[0] for r in db.execute('SELECT experiment_id FROM experiment_manifests')]
    assert experiments
    reproduced=replay(export_bundle(core.DB,experiments[0],destination/'bundle'),destination/'REPLAY.md')
    assert reproduced['passed']
    summary={'job':job,'mocked_api_calls':len(calls),'real_api_calls':0,'backtests':len(experiments),
             'statistical_decision':result[0]['statistical_validation']['status'],
             'strategy_approved_train':result[0]['approved_train'],'strategy_reasons':result[0]['reasons'],
             'audits':len(history('data-audits')),'replay_exact':True,'recovery_no_duplicates':True,
             'final_holdout_opened':False,'source':'synthetic injected edge; software test only'}
    (destination/'SUMMARY.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path)
    main(p.parse_args().output)
