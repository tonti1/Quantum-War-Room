import copy
import numpy as np
import pandas as pd
import pytest
import core
from engine import BASE_SPECS,_backtest_impl,validate_specs,indicators
from scientific_proposal import ScientificProposal,POLICY
from scientific_research import demo_hypothesis


def frame():
    x=20000+np.random.default_rng(17).normal(0,4,1600).cumsum()
    return pd.DataFrame({'Open':x,'High':x+5,'Low':x-5,'Close':x},
        index=pd.date_range('2025-01-01',periods=len(x),freq='15min',tz='UTC'))


def generic(expression,label='test'):
    raw={'version':5,'research_lab':'A','hypothesis':{**demo_hypothesis(),'mathematical_family':label},
         'formula':{'version':4,'expression':expression,'threshold':.5},'execution_policy_id':POLICY}
    specs=ScientificProposal.parse(raw,'A').to_generic_execution()
    return specs['_strategy_id'],validate_specs(specs)


def test_legacy_ema_and_generic_equation_have_identical_financial_execution():
    close={'op':'field','name':'Close'}
    fast={'op':'ema','window':12,'args':[close]};slow={'op':'ema','window':38,'args':[close]}
    # A normalized numeric difference yields +/-1 without coercing booleans.
    difference={'op':'sub','args':[fast,slow]}
    expr={'op':'div','args':[difference,{'op':'abs','args':[difference]}]}
    identifier,specs=generic(expr)
    data=frame()
    legacy=_backtest_impl(data,BASE_SPECS,core.DEFAULTS,active_families=('trend',))
    result=_backtest_impl(data,specs,core.DEFAULTS)
    assert result['trades']  # Compare actual fills, not empty results.
    normalized=[{**t,'strategy':'trend'} for t in result['trades']]
    assert normalized==legacy['trades']
    assert result['curve']==legacy['curve']
    for metric in ('total_pnl_usd','profit_factor','max_drawdown_pct','trades'):
        assert result['summary'][metric]==legacy['summary'][metric]
    assert set(result['summary']['by_strategy'])=={identifier}


def test_multiple_dynamic_ids_share_one_financial_executor():
    close={'op':'field','name':'Close'}
    a,first=generic({'op':'zscore','window':20,'args':[close]},'level surprise')
    b,second=generic({'op':'neg','args':[{'op':'zscore','window':30,'args':[close]}]},'reversal surprise')
    specs={**first,**second};data=frame()
    result=_backtest_impl(data,specs,core.DEFAULTS)
    assert set(result['summary']['by_strategy'])=={a,b}
    assert {t['strategy'] for t in result['trades']}=={a,b}
    assert result==_backtest_impl(data,dict(reversed(list(specs.items()))),core.DEFAULTS)
    for day in result['daily']:
        assert day[a]+day[b]==pytest.approx(day['pnl'],abs=.03)
    assert all(t['lots']>0 for t in result['trades'])


def test_generic_signals_are_prefix_causal_and_invalid_ids_rejected():
    identifier,specs=generic({'op':'zscore','window':20,'args':[{'op':'field','name':'Close'}]})
    data=frame()
    a,_=indicators(data.iloc[:700],specs);b,_=indicators(data,specs)
    np.testing.assert_array_equal(a[identifier],b[identifier][:700])
    bad=copy.deepcopy(specs);bad['STR-__import__']=bad.pop(identifier)
    with pytest.raises(ValueError,match='identifier'):validate_specs(bad)
    with pytest.raises(ValueError):validate_specs({**BASE_SPECS,**specs})
