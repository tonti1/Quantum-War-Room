import json
import pytest
import core
from research_policy import plan,claim


def test_allocation_rounding_and_idempotent_persistent_claims():
    cfg={'scientific_max_hypotheses':20}
    assert plan(cfg)['counts']=={'documented':12,'adaptation':5,'original':3}
    first=claim(cfg,'dataset','job',1)
    assert claim(cfg,'dataset','job',1)==first
    assert claim(cfg,'dataset','new-job',1)['index']==1
    with pytest.raises(RuntimeError,match='plan changed'):
        claim({**cfg,'research_allocation':[0,0,100]},'dataset','third',1)
    for i in range(2,20):claim(cfg,'dataset',str(i),1)
    with pytest.raises(ValueError,match='exhausted'):claim(cfg,'dataset','excess',1)


def test_priority_is_explicit_preregistered_evidence_not_validation_results():
    low={'kind':'original','question':'Test lagged return persistence','ratings':{}}
    high={'kind':'original','question':'Test conditional return dependence','ratings':{
        'falsifiability':{'score':4,'evidence':'Predefined null: no positive net TRAIN expectation.'}}}
    tasks=plan({'scientific_max_hypotheses':2,'research_allocation':[0,0,100],
                'research_questions':[low,high]})['tasks']
    assert tasks[0]['question']==high['question'] and tasks[0]['priority_score']==4
    assert [t['laboratory'] for t in tasks]==['A','B']
    with pytest.raises(ValueError,match='Unknown priority'):
        plan({'research_questions':[{**high,'ratings':{'holdout_pnl':{'score':5,'evidence':'forbidden'}}}]})
    with pytest.raises(ValueError,match='Duplicate'):
        plan({'research_questions':[low,low]})
    with pytest.raises(ValueError,match='allocation'):
        plan({'research_allocation':[1e308,1e308,1e308]})


def test_policy_supervisor_pause_resume_backtest_replay(tmp_path):
    from demo_scientific_labs import demonstrate
    result=demonstrate(tmp_path/'policy-demo',scientific_contract=True,research_plan=[34,0,66])
    assert result['simulated_calls']==['A','C','B']
    assert result['cycles']==3 and result['paused_after_cycles']==1
    assert result['replay']['passed'] and result['holdout'] is None
    with core.connect() as db:
        claims=[json.loads(r[0]) for r in db.execute("SELECT result_json FROM durable_checkpoints WHERE scope LIKE 'v5-research-plan:%' AND operation LIKE 'claim:%'")]
    assert len(claims)==3 and len({r['index'] for r in claims})==3
    assert {r['laboratory'] for r in claims}=={'A','B','C'}


def test_previous_v5_plan_is_preserved_without_enabling_new_searches():
    import time
    cfg={'scientific_max_hypotheses':3};old=plan(cfg)
    for key in ('academic_searches','candidate_source_ids','source_scores'):old.pop(key)
    for task in old['tasks']:
        task.pop('source_ids');task.pop('academic_priority')
    payload=json.dumps(old,sort_keys=True)
    with core.connect() as db:db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',('v5-research-plan:old','plan',payload,time.time()))
    first=claim(cfg,'old','job',1)
    assert first==claim(cfg,'old','job',1) and first['source_ids']==[]
    with core.connect() as db:assert db.execute("SELECT result_json FROM durable_checkpoints WHERE scope='v5-research-plan:old' AND operation='plan'").fetchone()[0]==payload
    with pytest.raises(RuntimeError,match='plan changed'):
        claim({**cfg,'academic_searches':[{'provider':'arxiv','query':'new question','full_text':True}]},'old','job2',1)


@pytest.mark.parametrize('payload',['{','{}','[]'])
def test_corrupt_plan_is_not_a_scientific_rejection(payload):
    import time
    with core.connect() as db:db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',
        ('v5-research-plan:broken','plan',payload,time.time()))
    with pytest.raises(RuntimeError,match='integrity failure'):claim({},'broken','job',1)
