"""Isolated control surface for the existing scientific supervisor. No dotenv."""
import os
os.environ['QWR_OFFLINE']='1'  # Never read credentials from a file, even in live mode.
import argparse
import json
import time
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
import core


def configure(workspace):
    workspace=Path(workspace).resolve()
    if not (workspace/'quality.json').is_file():raise ValueError('Prepare an isolated workspace first')
    import autonomous_campaign,worker,research_memory,research_reports
    for module in (core,autonomous_campaign,worker,research_memory,research_reports):
        if hasattr(module,'REPORTS'):module.REPORTS=workspace/'reports'
        if hasattr(module,'BASE'):module.BASE=workspace
    core.DB=workspace/'research.db';core.DATA=workspace
    core.REPORTS.mkdir(exist_ok=True)
    os.environ['OBSIDIAN_VAULT_PATH']=str(workspace/'obsidian')
    # All CLI workspaces share a separate quota ledger, not the production DB.
    quota=Path(__file__).resolve().parent/'audit'/'gemini-research-quota.db'
    quota.parent.mkdir(exist_ok=True)
    os.environ['QWR_QUOTA_DB']=str(quota)
    core.initialize()
    return workspace


def create(workspace,source=None,cycles=15,total_hypotheses=30,model='fixture',limits=None,source_ids=None,single_request=False,scientific_contract=False,research_plan=None,candidate_source_ids=None,statistical_config=None):
    if single_request and cycles!=1:raise ValueError('Single-request smoke requires --cycles 1')
    from experiment_nq_m1 import prepare
    workspace=Path(workspace).resolve()
    if not workspace.exists():
        if source is None:raise ValueError('A source is required for a new workspace')
        prepare(source,workspace)
    configure(workspace)
    from research_registry import file_sha256
    quality=json.loads((workspace/'quality.json').read_text())
    data=workspace/'training_prefix.csv'
    if file_sha256(data)!=quality['prefix_sha256']:raise ValueError('TRAIN archive altered')
    if not 1<=cycles<=total_hypotheses<=100:raise ValueError('Invalid hypothesis budget (maximum 100)')
    if model!='fixture':
        if not limits or limits.get('verified_free_tier') is not True:
            raise ValueError('Provide locally verified free-tier limits; historical quotas are not guarantees')
        if not (1<=limits['rpm']<=14 and 1<=limits['rpd']<=450 and limits['tpm']>0):
            raise ValueError('Invalid conservative model limits')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_v42':True,
         'scientific_labs':True,'scientific_source_ids':source_ids or [],
         'scientific_instrument':'NQ','scientific_frequency':'M1',
         'scientific_max_hypotheses':total_hypotheses,'reject_equivalent_hypotheses':True,
         'scientific_prefilter':True,'prefilter_bars':15000,'nested_walkforward':True,
         'scientific_cpu_seconds':600,'max_runtime_minutes':60,
         'scientific_bootstrap_max_replicates':400000,
         'max_drawdown_strategy_pct':4.,'min_profit_factor':1.20,'min_trades_per_strategy':30,
         'point_value_per_lot':20.,'lot_step':1.,'max_lots':1.,'risk_per_trade_usd':125.,
         'spread_points':.25,'slippage_points':.25,'commission_roundtrip_usd_per_lot':5.,
         'execution_mode':'legacy_cost','tick_size_points':.25,'max_loss_pct':4.,
         'respect_risk_headroom':True,'gemini_limits':{model:limits} if limits else {}}
    if single_request:cfg['gemini_max_attempts']=1
    if scientific_contract:cfg.update(proposal_contract_version=5,scientific_paper_period_guard=True)
    if statistical_config is not None:
        if not scientific_contract:raise ValueError('Statistical validation requires scientific contract')
        if set(statistical_config)-{'data_audit','horizons','criteria'}:raise ValueError('Invalid statistical configuration')
        cfg.update(statistical_validation=True,data_audit=statistical_config.get('data_audit',{}),
                   statistical_horizons=statistical_config.get('horizons',[1,5,15]),
                   statistical_criteria=statistical_config.get('criteria',{}))
    if candidate_source_ids:
        if not scientific_contract:raise ValueError('Model passage review requires V5')
        cfg['scientific_candidate_source_ids']=candidate_source_ids
    if research_plan is not None:
        if not scientific_contract:raise ValueError('Research policy requires --scientific-contract')
        if not isinstance(research_plan,dict) or set(research_plan)-{'allocation','questions','academic_searches'}:
            raise ValueError('Research plan accepts allocation, questions and academic_searches')
        cfg.update(research_policy='ROBUST_EDGE_FIRST',research_allocation=research_plan.get('allocation',[60,25,15]),
                   research_questions=research_plan.get('questions',[]),academic_searches=research_plan.get('academic_searches',[]))
        from research_policy import plan
        plan(cfg)
    # Freeze scientific policy across batches before any new job is created.
    policy=workspace/'research-policy.json'
    scientific_policy={k:v for k,v in cfg.items() if k not in ('gemini_limits','scientific_source_ids','gemini_max_attempts')}
    if policy.exists() and json.loads(policy.read_text())!=scientific_policy:
        raise ValueError('Workspace scientific policy is immutable; do not reset budget after results')
    policy.write_text(json.dumps(scientific_policy,indent=2),encoding='utf-8')
    import autonomous_campaign as campaign
    return campaign.new_campaign(data,cfg,model,max_cycles=cycles,batch_attempts=1,
        max_requests=int((limits or {}).get('rpd',450)),gemini_per_cycle=1 if model=='fixture' or single_request else 3,runtime_minutes=60)


@contextmanager
def fixture_transport(workspace):
    """A recorded JSON proposal is a fixture, never advertised as a real call."""
    import autonomous_campaign as campaign
    from google import genai
    fixtures=json.loads((workspace/'fixtures.json').read_text(encoding='utf-8-sig'))
    class Client:
        def __init__(self,**kwargs):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kwargs):
            job=core.get_job(os.environ['QWR_ACTIVE_JOB_ID'])
            cfg=json.loads(job['config'])
            from scientific_labs import selected
            lab=selected(cfg,int(os.environ['QWR_CURRENT_ATTEMPT']))
            number=int(cfg['campaign_iteration'])//3
            if cfg.get('research_policy')=='ROBUST_EDGE_FIRST':
                operation='claim:'+job['id']+':'+os.environ['QWR_CURRENT_ATTEMPT']
                with core.connect() as db:
                    row=db.execute('SELECT result_json,scope FROM durable_checkpoints WHERE operation=?',(operation,)).fetchone()
                    records=[json.loads(r[0]) for r in db.execute("SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation LIKE 'claim:%'",(row[1],))] if row else []
                if not row:raise RuntimeError('Missing preregistered research assignment')
                task=json.loads(row[0]);lab=task['laboratory']
                number=sum(r['laboratory']==lab and r['index']<task['index'] and r['plan_sha256']==task['plan_sha256'] for r in records)
            choices=fixtures.get(lab,[])
            if number>=len(choices):
                from campaign_checkpoints import InvalidProposal
                raise InvalidProposal('FIXTURE_EXHAUSTED: no invented fallback hypothesis')
            return SimpleNamespace(text=json.dumps(choices[number]))
    # Fixtures also exercise the quota code, but never debit the live ledger.
    with patch.dict(os.environ,{'GEMINI_API_KEY':'mock-no-network',
        'QWR_QUOTA_DB':str(workspace/'fixture-quota.db')}),patch.object(genai,'Client',Client):
        yield


def run(workspace,cid,allow_real_api=False,watch_hours=0):
    workspace=configure(workspace)
    import autonomous_campaign as campaign
    state=campaign.get(cid)
    if not state:raise ValueError('Unknown campaign')
    if state['model']=='fixture':
        with fixture_transport(workspace):campaign.run(cid)
    else:
        if not allow_real_api:raise ValueError('Live API is disabled; explicit --allow-real-api required')
        if not os.environ.get('GEMINI_API_KEY'):raise ValueError('GEMINI_API_KEY must be supplied by your process environment')
        if not 0<=watch_hours<=24:raise ValueError('Watch duration must be 0..24 hours')
        deadline=time.monotonic()+watch_hours*3600
        while True:
            campaign.run(cid)
            state=campaign.get(cid)
            job=core.get_job(state['current_job_id']) if state['current_job_id'] else None
            from campaign_checkpoints import proposal_state
            proposal=proposal_state(job['id'],1) if job else None
            if (not watch_hours or time.monotonic()>=deadline or state['stop_requested'] or
                not job or job['stop_requested'] or not proposal or proposal['state']!='retryable' or
                job['requests']>=json.loads(job['config'])['max_requests']):break
            import gemini_quota
            with gemini_quota._db() as db:
                retry_at=float(db.execute('SELECT not_before FROM gemini_quota_control WHERE id=1').fetchone()[0])
            # Local daily exhaustion is still enforced inside reserve on restart.
            retry_at=max(time.time()+5,retry_at)
            while time.time()<retry_at and time.monotonic()<deadline:
                if campaign.get(cid)['stop_requested']:return export(workspace,cid)
                time.sleep(max(.01,min(5,retry_at-time.time())))
            if time.monotonic()>=deadline:break
    return export(workspace,cid)


def export(workspace,cid):
    workspace=configure(workspace)
    import autonomous_campaign as campaign
    from v4_lifecycle import monitor
    state=campaign.get(cid)
    if not state:raise ValueError('Unknown campaign')
    with core.connect() as db:
        jobs=[json.loads(r[0])['job_id'] for r in db.execute("SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation LIKE 'created:%' ORDER BY created",(cid,))]
        rows=[];experiments=[]
        for job in jobs:
            rows.extend(json.loads(r[0]) for r in db.execute("SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation='1'",('v4:'+job,)))
            experiments.extend(r[0] for r in db.execute("SELECT experiment_id FROM experiment_manifests WHERE json_extract(manifest_json,'$.job_id')=?",(job,)))
    result={'campaign':state,'monitor':monitor(cid),'train_results':rows,'experiment_ids':experiments,
            'transport':'simulated SDK' if state['model']=='fixture' else 'real SDK authorized',
            'holdout':campaign.holdout_result(cid)}
    directory=workspace/'reports'/cid;directory.mkdir(exist_ok=True)
    (directory/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    lines=['# Investigación autónoma',f"Campaña: {cid}; ciclos: {state['cycles']}; estado: {state['status']}",
           'Transporte: '+result['transport'], 'Holdout final sin evaluar. No certifica rentabilidad.',
           '| Laboratorio | Mecanismo | PF TRAIN | Decisión / razones |', '|---|---|---|---|']
    for row in rows:
        lines.append('| '+str(row.get('laboratory'))+' | '+str(row.get('hypothesis',{}).get('mathematical_family','No admitida'))+
                     ' | '+str(row.get('base',{}).get('profit_factor'))+' | '+str(row.get('reasons',[])).replace('|','/')+' |')
    (directory/'REPORT_AUTONOMIA.md').write_text('\n'.join(lines),encoding='utf-8')
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['create','start','resume','status','pause','cancel','quota','export','paper'])
    p.add_argument('--workspace',type=Path,required=True);p.add_argument('--source',type=Path)
    p.add_argument('--campaign');p.add_argument('--cycles',type=int,default=15)
    p.add_argument('--total-hypotheses',type=int,default=30);p.add_argument('--model',default='fixture')
    p.add_argument('--limits',type=Path);p.add_argument('--source-id',action='append',default=[])
    p.add_argument('--allow-real-api',action='store_true')
    p.add_argument('--watch-hours',type=float,default=0)
    p.add_argument('--single-request',action='store_true',help='Persist a one-send smoke budget; no automatic retry')
    p.add_argument('--scientific-contract',action='store_true',help='Use the V5 scientific-only proposal contract for a new campaign')
    p.add_argument('--statistical-config',type=Path,help='Preregister Data Auditor and Statistical Validator configuration for a new campaign')
    p.add_argument('--research-plan',type=Path,help='Preregister ROBUST_EDGE_FIRST allocation/questions JSON')
    p.add_argument('--paper-request',type=Path,help='Bounded scholarly search/import/review/assessment JSON; no Gemini calls')
    p.add_argument('--candidate-source-id',action='append',default=[],help='Archived text for a quoted model review, not pre-verified methodology')
    a=p.parse_args(argv)
    if a.command=='create':
        print(create(a.workspace,a.source,a.cycles,a.total_hypotheses,a.model,
                     json.loads(a.limits.read_text(encoding='utf-8-sig')) if a.limits else None,a.source_id,a.single_request,a.scientific_contract,
                     json.loads(a.research_plan.read_text(encoding='utf-8-sig')) if a.research_plan else None,a.candidate_source_id,
                     json.loads(a.statistical_config.read_text(encoding='utf-8-sig')) if a.statistical_config else None));return
    workspace=configure(a.workspace)
    if a.command=='paper':
        if not a.paper_request:p.error('--paper-request is required')
        from academic_retrieval import paper_request
        print(json.dumps(paper_request(json.loads(a.paper_request.read_text(encoding='utf-8-sig')))));return
    import autonomous_campaign as campaign
    if a.command=='quota':
        import gemini_quota
        gemini_quota.initialize()
        with gemini_quota._db() as db:
            print(json.dumps({'ledger':os.environ['QWR_QUOTA_DB'],'reserved_requests':db.execute('SELECT count(*) FROM gemini_request_slots').fetchone()[0],
                              'not_before':db.execute('SELECT not_before FROM gemini_quota_control').fetchone()[0]}));return
    if not a.campaign:p.error('--campaign is required')
    if a.command in ('start','resume'):
        result=run(workspace,a.campaign,a.allow_real_api,a.watch_hours)
        print(json.dumps({'status':result['campaign']['status'],'cycles':result['campaign']['cycles'],'backtests':len(result['experiment_ids'])}))
    elif a.command=='status':print(json.dumps(campaign.get(a.campaign),indent=2))
    elif a.command in ('pause','cancel'):campaign.request_stop(a.campaign,cancel=a.command=='cancel')
    elif a.command=='export':export(workspace,a.campaign)


if __name__=='__main__':main()
