import copy
import numpy as np
import pandas as pd
import pytest
from engine import BASE_SPECS,indicators,validate_specs
from math_dsl import signal


@pytest.mark.parametrize('family',['trend','reversion','breakout'])
def test_each_execution_adapter_executes_the_supplied_ast(family):
    x=100+np.sin(np.arange(400)*.19)*3+np.arange(400)*.003
    frame=pd.DataFrame({'Open':x,'High':x+1,'Low':x-1,'Close':x},
                       index=pd.date_range('2025-01-01',periods=len(x),freq='min',tz='UTC'))
    for expression in ({'op':'zscore','window':20,'args':[{'op':'field','name':'Close'}]},
                       {'op':'neg','args':[{'op':'zscore','window':20,'args':[{'op':'field','name':'Close'}]}]}):
        specs=copy.deepcopy(BASE_SPECS)
        formula={'version':4,'expression':expression,'threshold':.3}
        specs[family].update({'mode' if family=='breakout' else 'signal_kind':'formula','formula':formula})
        actual,_=indicators(frame,validate_specs(specs))
        expected=signal(frame,formula)
        assert np.count_nonzero(expected)>5
        np.testing.assert_array_equal(actual[family],expected)
