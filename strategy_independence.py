"""Conservative forward diversity diagnostics; not proof of independence."""
import itertools
import json
import numpy as np
import core


def structure(formula):
    from math_dsl import validate
    def strip(node):
        out={'op':node['op']}
        if 'name' in node:out['name']=node['name']
        if 'args' in node:
            out['args']=[strip(a) for a in node['args']]
            if node['op'] in ('add','mul','and','or'):out['args'].sort(key=lambda x:json.dumps(x,sort_keys=True))
        return out
    return json.dumps(strip(validate(formula)['expression']),sort_keys=True)


def assess(records,max_abs_correlation=.6,min_sessions=40):
    if not 0<=max_abs_correlation<1:raise ValueError('Invalid independence correlation threshold')
    reasons=[];pairs=[]
    if len(records)!=3:return {'eligible':False,'reasons':['need_three_individually_favorable_strategies'],'pairs':[]}
    for a,b in itertools.combinations(records,2):
        pair_reasons=[]
        if structure(a['formula'])==structure(b['formula']):pair_reasons.append('same_structure_parameter_copies')
        if a['mathematical_family'].strip().casefold()==b['mathematical_family'].strip().casefold():pair_reasons.append('same_mathematical_family')
        days=sorted(set(a['daily'])&set(b['daily']))
        correlation=None
        if len(days)<min_sessions:pair_reasons.append('insufficient_aligned_forward_sessions')
        else:
            x=np.array([a['daily'][d] for d in days],dtype=float);y=np.array([b['daily'][d] for d in days],dtype=float)
            if not np.isfinite(x).all() or not np.isfinite(y).all() or np.std(x)<=1e-12 or np.std(y)<=1e-12:
                pair_reasons.append('undefined_dependence')
            else:
                correlation=float(np.corrcoef(x,y)[0,1])
                if not np.isfinite(correlation):pair_reasons.append('undefined_dependence')
                elif abs(correlation)>max_abs_correlation:pair_reasons.append('forward_dependence_too_high')
        pairs.append({'a':a['id'],'b':b['id'],'sessions':len(days),'correlation':correlation,'reasons':pair_reasons})
        reasons.extend(pair_reasons)
    return {'eligible':not reasons,'reasons':sorted(set(reasons)),'pairs':pairs,
            'scope':'EXPLORATORY_DIVERSITY_NOT_PROOF_OF_INDEPENDENCE_NO_FINAL_HOLDOUT'}


def campaign_report(cid):
    from discovery_v4 import memory
    from autonomous_campaign import get
    cfg=json.loads(get(cid)['base_config'])
    with core.connect() as db:
        jobs=[json.loads(r[0])['job_id'] for r in db.execute("SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation LIKE 'created:%'",(cid,))]
    candidates=[]
    for job in jobs:
        with core.connect() as db:
            results=db.execute('SELECT operation,result_json FROM durable_checkpoints WHERE scope=?',('v4:'+job,)).fetchall()
        for row in results:
            if not row[0].isdigit():continue
            train=json.loads(row[1]);forward=memory('v4-forward:'+job,row[0])
            if not forward or forward['state']!='OOS_FAVORABLE_NO_CERTIFICADA' or not train.get('scientific_contract'):continue
            daily={};signals={};operations=[]
            for window in forward.get('windows',[]):
                if window['cost']==2:
                    summary=window['summary']
                    signals.update(summary.get('_signals',{}));operations.extend(summary.get('_operations',[]))
                    for day,pnl in zip(summary.get('_session_days',[]),summary.get('_session_pnl',[])):
                        if day in daily:raise ValueError('Overlapping forward sessions')
                        daily[day]=pnl
            contract=train['scientific_contract']
            candidates.append({'id':contract['hypothesis_id'],'formula':train['specs'][train['family']]['formula'],
                               'mathematical_family':contract['hypothesis']['mathematical_family'],'daily':daily,'signals':signals,'trades':operations})
    candidates=list({r['id']:r for r in candidates}.values())
    if len(candidates)>20:return {'eligible':False,'reasons':['diversity_search_budget_exceeded'],'candidates':len(candidates)}
    comparisons=[]
    for group in itertools.combinations(sorted(candidates,key=lambda r:r['id']),3):
        checked=assess(group,float(cfg.get('independence_max_abs_correlation',.6)))
        if checked['eligible'] and cfg.get('nested_walkforward'):
            from portfolio_research import prepare
            prepared=prepare(group,max_pnl_correlation=float(cfg.get('independence_max_abs_correlation',.6)))
            checked={**checked,'eligible':prepared['ready'],'portfolio_preparation':prepared,'reasons':prepared['reasons']}
        if checked['eligible']:return {**checked,'hypotheses':[r['id'] for r in group],'candidates':len(candidates)}
        comparisons.append(checked)
    return {'eligible':False,'candidates':len(candidates),'reasons':['no_diverse_roster_with_sufficient_evidence'],
            'comparisons':comparisons[:10]}


def record_campaign_report(cid):
    from autonomous_campaign import get
    from discovery_v4 import remember,memory
    result=campaign_report(cid)
    cycle=get(cid)['cycles'];operation='v42-diversity:'+str(cycle)
    previous=memory(cid,operation)
    if previous is not None and previous!=result:raise ValueError('Diversity checkpoint conflict')
    remember(cid,operation,result)
    path=core.REPORTS/f'{cid}_v42_diversity_{cycle}.md'
    text='# V4.2: diversidad forward exploratoria\n\nNo prueba independencia ni abre holdout.\n\n```json\n'+json.dumps(result,indent=2)+'\n```\n'
    if path.exists():
        if path.read_text(encoding='utf-8')!=text:raise ValueError('Existing diversity report differs')
    else:path.write_text(text,encoding='utf-8')
    return result
