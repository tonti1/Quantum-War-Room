import copy
import numpy as np
import pandas as pd
import pytest
import engine
from core import DEFAULTS


@pytest.mark.parametrize('direction', [1, -1])
@pytest.mark.parametrize('gap', [False, True])
def test_stop_limits_adverse_equity_but_not_gap(monkeypatch, direction, gap):
    index = pd.date_range('2025-01-06 10:00', periods=210, freq='min', tz='UTC')
    frame = pd.DataFrame({'Open':100., 'High':100., 'Low':100., 'Close':100.}, index=index)
    # Enter at 105, then adverse excursion at 106. A resting stop is 98/102.
    frame.iloc[106, frame.columns.get_loc('Low' if direction == 1 else 'High')] = 50 if direction == 1 else 150
    if gap:
        frame.iloc[106, frame.columns.get_loc('Open')] = 90 if direction == 1 else 110
    signals = {family:np.zeros(len(frame)) for family in engine.FAMILIES}
    signals['trend'][104] = direction
    monkeypatch.setattr(engine, 'indicators', lambda *args:(signals, np.ones(len(frame))))
    specs = copy.deepcopy(engine.BASE_SPECS)
    specs['trend'].update(sl_atr=2., tp_atr=3.)
    cfg = {**DEFAULTS, 'initial_balance':100000., 'point_value_per_lot':20.,
           'lot_step':1., 'max_lots':1., 'risk_per_trade_usd':125.,
           'spread_points':.25, 'slippage_points':.25,
           'commission_roundtrip_usd_per_lot':5., 'max_loss_pct':.5,
           'daily_loss_pct':.5, 'hold_bars':8}
    result = engine._backtest_impl(frame, specs, cfg, active_families=('trend',))
    assert not result['summary']['status'].startswith('BRECHA')
    assert len(result['trades']) == 1
    # $20 RT costs once; a gap loses 10 points, ordinary stop loses 2.
    expected = -220. if gap else -60.
    assert result['trades'][0]['pnl'] == expected
    assert result['summary']['total_pnl_usd'] == expected
    assert result['daily'][0]['adverse'] == expected


@pytest.mark.parametrize('atr,expected_trades,expected_loss', [(3.,0,0.), (1.13,1,-70.)])
def test_integer_contract_risk_includes_costs_and_tick(monkeypatch, atr, expected_trades, expected_loss):
    index=pd.date_range('2025-01-06 10:00',periods=210,freq='min',tz='UTC')
    frame=pd.DataFrame({'Open':100.,'High':100.,'Low':100.,'Close':100.},index=index)
    frame.iloc[106,frame.columns.get_loc('Low')]=90.
    signals={family:np.zeros(len(frame)) for family in engine.FAMILIES}
    signals['trend'][104]=1
    monkeypatch.setattr(engine,'indicators',lambda *args:(signals,np.full(len(frame),atr)))
    specs=copy.deepcopy(engine.BASE_SPECS);specs['trend'].update(sl_atr=2.,tp_atr=3.)
    cfg={**DEFAULTS,'point_value_per_lot':20.,'lot_step':1.,'max_lots':1.,
         'risk_per_trade_usd':125.,'spread_points':.25,'slippage_points':.25,
         'commission_roundtrip_usd_per_lot':5.,'tick_size_points':.25}
    result=engine._backtest_impl(frame,specs,cfg,active_families=('trend',))
    assert len(result['trades'])==expected_trades
    assert result['summary']['total_pnl_usd']==expected_loss
    for trade in result['trades']:
        assert trade['entry_time']==str(index[105])
        assert trade['lots']==1
        assert trade['entry']/.25==round(trade['entry']/.25)
        assert trade['exit']/.25==round(trade['exit']/.25)
