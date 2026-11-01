from funding_profiles import PROFILES, apply_profile
from core import DEFAULTS
from engine import monte_carlo


def test_funding_profiles_are_independent_configs():
    z=apply_profile('zero',100000)
    f=apply_profile('flex',100000,2)
    s=apply_profile('standard',100000,5)
    assert z['funding_profile']=='zero' and z['max_loss_pct']==5
    assert z['target_pct']==0 and z['daily_loss_pct']==3
    assert f['target_pct']==12 and f['max_loss_pct']==12
    assert s['target_pct']==8 and s['max_loss_pct']==10
    assert 'phase_2_target_pct' in PROFILES['standard']


def test_bad_daily_loss_rejected():
    import pytest
    with pytest.raises(ValueError):
        apply_profile('zero',100000,5)


def test_zero_mc_is_not_evaluation():
    obs=[{'pnl':100,'adverse':-50} for _ in range(32)]
    cfg={**DEFAULTS,**apply_profile('zero',100000),'mc_horizon_days':30}
    m=monte_carlo(obs,cfg,repetitions=20)
    assert 'survival_pct' in m and 'pass_pct' not in m


def test_standard_is_explicitly_phase_one_only():
    assert PROFILES['standard']['phase']=='evaluation_phase_1_only'
