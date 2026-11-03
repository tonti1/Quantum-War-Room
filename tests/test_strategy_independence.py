import copy
import numpy as np
from strategy_independence import assess,structure


def candidates():
    rng=np.random.default_rng(7)
    ops=['return','diff','mean'];records=[]
    for i,op in enumerate(ops):
        formula={'version':4,'threshold':.5,'expression':{'op':op,'window':10,'args':[{'op':'field','name':'Close'}]}}
        records.append({'id':str(i),'formula':formula,'mathematical_family':'family'+str(i),
                        'daily':{str(d):float(x) for d,x in enumerate(rng.normal(size=100))}})
    return records


def test_parameter_copies_and_dependence_rejected():
    rows=candidates();assert assess(rows)['eligible']
    rows[1]['formula']=copy.deepcopy(rows[0]['formula'])
    rows[1]['formula']['threshold']=1.7;rows[1]['formula']['expression']['window']=30
    assert structure(rows[0]['formula'])==structure(rows[1]['formula'])
    assert 'same_structure_parameter_copies' in assess(rows)['reasons']
    rows=candidates();rows[1]['daily']=rows[0]['daily']
    assert 'forward_dependence_too_high' in assess(rows)['reasons']


def test_insufficient_or_undefined_evidence_is_not_independence():
    rows=candidates();rows[0]['daily']={str(i):1 for i in range(100)}
    assert not assess(rows)['eligible']
    rows=candidates();rows[0]['daily']={'onlyone':1}
    assert 'insufficient_aligned_forward_sessions' in assess(rows)['reasons']
    assert not assess(rows[:2])['eligible']
