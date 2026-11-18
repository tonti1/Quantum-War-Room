"""Isolated synthetic supervisor demonstration; Gemini SDK is replaced locally."""
import os
os.environ['QWR_OFFLINE']='1'
import argparse
import copy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd
import core
import autonomous_campaign as campaign
import discovery_v4 as discovery


def demonstrate(destination,nested=False,scientific_contract=False,research_plan=None):
    destination=Path(destination).resolve();destination.mkdir(parents=True,exist_ok=False)
    core.DB=destination/'state.db';core.REPORTS=destination;core.DATA=destination
    core.initialize()
    from paper_evidence import demo_source
    source_id=demo_source()
    dates=pd.date_range('2025-01-01',periods=6000,freq='15min',tz='UTC')
    x=20000+np.random.default_rng(42).normal(0,3,len(dates)).cumsum()
    data=destination/'synthetic.csv'
    pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},index=dates).to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_v42':True,
         'scientific_labs':True,'scientific_source_ids':[source_id],'allow_synthetic_sources':True,
         'scientific_max_hypotheses':3,'max_drawdown_strategy_pct':4}
    if nested:cfg.update(nested_walkforward=True,scientific_cpu_seconds=360)
    if scientific_contract:cfg['proposal_contract_version']=5
    if research_plan is not None:
        if not scientific_contract:raise ValueError('Research plan requires V5 contract')
        cfg.update(research_policy='ROBUST_EDGE_FIRST',research_allocation=research_plan)
    cid=campaign.new_campaign(data,cfg,'mock-no-api',max_cycles=3,batch_attempts=1,gemini_per_cycle=1)
    calls=[]
    class Client:
        def __init__(self,**kwargs):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kwargs):
            prompt=kwargs['contents']
            lab=next(k for k in ('A','B','C') if 'RESEARCH_LAB='+k+':' in prompt)
            calls.append(lab)
            specs=copy.deepcopy(discovery.BASE_SPECS);hypotheses={}
            for family in specs:
                proposal=discovery.scientific_demo_specs(1,family,[])
                specs[family]=proposal[family]
                if lab=='B':
                    specs[family]['formula']['expression']={'op':'zscore','window':30,'args':[{'op':'return','window':2,'args':[{'op':'field','name':'Close'}]}]}
                if lab=='C':
                    specs[family]['formula']['expression']={'op':'cov','window':40,'args':[{'op':'return','window':1,'args':[{'op':'field','name':'Close'}]},{'op':'lag','window':2,'args':[{'op':'return','window':1,'args':[{'op':'field','name':'Close'}]}]}]}
                hypothesis=proposal['_scientific_hypotheses'][family]
                hypothesis.update(mathematical_family={'A':'conditional_serial_dependence','B':'standardized_return_surprise','C':'lag_covariance_extrapolation'}[lab])
                if lab=='B':hypothesis.update(hypothesis='A standardized two-bar return surprise predicts continuation at the next open.',rationale='Normalize a causal return by its trailing empirical distribution; test whether shocks persist after costs.')
                if lab=='B' and scientific_contract:
                    from research_fixtures import scientific_proposals
                    example=scientific_proposals()['B'][0]
                    specs[family]['formula']=example['formula']
                    hypothesis=example['hypothesis']
                if lab=='C':hypothesis.update(hypothesis='Trailing lag-two covariance predicts next-open direction.',rationale='Original extrapolation from the selected synthetic covariance passage, not replication of a real paper.')
                if lab=='C':hypothesis.update(origin='paper_extrapolation',sources=[source_id])
                hypotheses[family]=hypothesis
            if scientific_contract:
                from scientific_proposal import POLICY
                family={'A':'trend','B':'reversion','C':'breakout'}[lab]
                return SimpleNamespace(text=json.dumps({'version':5,'research_lab':lab,
                    'hypothesis':hypotheses[family],'formula':specs[family]['formula'],
                    'execution_policy_id':POLICY}))
            return SimpleNamespace(text=json.dumps({**specs,'scientific_hypotheses':hypotheses}))
    def pause_after_first(identifier):
        # Demo reports remain inside the new destination, not the user's vault.
        if campaign.get(identifier)['cycles']==1:campaign.request_stop(identifier)
    from google import genai
    with patch.object(genai,'Client',Client),patch.dict(os.environ,{'GEMINI_API_KEY':'mock-no-network'}),patch.object(campaign,'save_campaign_report',pause_after_first):
        campaign.run(cid)
        paused_cycles=campaign.get(cid)['cycles']
        campaign.run(cid)
        campaign.run(cid)  # completed replay must not request another hypothesis
    from v4_lifecycle import monitor
    from experiment_archive import export_bundle,replay
    from paper_audit import audit
    with core.connect() as db:
        experiment=db.execute('SELECT experiment_id FROM experiment_manifests LIMIT 1').fetchone()[0]
    replay_result=replay(export_bundle(core.DB,experiment,destination/'bundle'),destination/'replay.md')
    result={'campaign':cid,'cycles':campaign.get(cid)['cycles'],'status':campaign.get(cid)['status'],
            'paused_after_cycles':paused_cycles,'simulated_calls':calls,'real_api_calls':0,
            'monitor':monitor(cid),'replay':replay_result,
            'source_audit':audit(core.DB,destination/'sources.md'),'holdout':campaign.holdout_result(cid)}
    (destination/'demonstration.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--demo',required=True,type=Path)
    parser.add_argument('--nested',action='store_true')
    parser.add_argument('--scientific-contract',action='store_true')
    args=parser.parse_args();result=demonstrate(args.demo,args.nested,args.scientific_contract)
    print(json.dumps({k:v for k,v in result.items() if k!='monitor'}))
