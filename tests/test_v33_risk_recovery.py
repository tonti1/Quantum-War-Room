"""Recuperar tamaño sin tocar datos OOS ni relajar límites de fondeo."""
from copy import deepcopy
from engine import BASE_SPECS, robustness
from core import DEFAULTS
from train_risk_recovery import recover_train_risk, confirm_isolated_full_train


def fake_robust(frame, specs, cfg, active_families=None, all_families_required=False):
    mult=specs['breakout'].get('risk_multiplier',1.0)
    funded=mult<=.4
    def summary(stress=False):
        return {'status':'PERIODO_FINALIZADO' if funded else 'BRECHA_RIESGO_ABIERTO',
                'total_pnl_usd':1000*mult*(.7 if stress else 1),
                'profit_factor':1.35 if stress else 1.5,
                'max_drawdown_pct':-3*mult,'trades':25}
    return {'base':{'summary':summary()},'adverse_summary':summary(True),
            'passes_screen':funded,'score':10*mult}


def test_risk_recovery_is_train_only_and_keeps_input_untouched():
    specs=deepcopy(BASE_SPECS)
    specs['breakout']['risk_multiplier']=1.0
    initial=fake_robust(None,specs,DEFAULTS)
    tested=[]
    def run(frame,proposed,cfg,**kw):
        assert frame=='TRAIN_ONLY'
        tested.append(proposed['breakout']['risk_multiplier'])
        return fake_robust(frame,proposed,cfg,**kw)
    out,res,meta=recover_train_risk('TRAIN_ONLY',specs,DEFAULTS,('breakout',),initial,run_robustness=run)
    assert specs['breakout']['risk_multiplier']==1.0
    assert meta['recovered'] and res['passes_screen']
    assert out['breakout']['risk_multiplier'] in (.4,.25)
    assert all(m<=1.0 for m in tested)
    assert meta['scope']=='TRAIN_EXCLUSIVAMENTE'


def test_no_recovery_when_no_risk_breach_or_disabled():
    specs=deepcopy(BASE_SPECS)
    initial=fake_robust(None,specs,DEFAULTS)
    initial['base']['summary']['status']='PERIODO_FINALIZADO'
    initial['adverse_summary']['status']='PERIODO_FINALIZADO'
    original,new,meta=recover_train_risk(None,specs,DEFAULTS,('breakout',),initial,
                                         run_robustness=lambda *a,**k: 1/0)
    assert not meta['attempted'] and original is specs and new is initial
    s,r,report=recover_train_risk(None,specs,{**DEFAULTS,'full_train_risk_recovery':False},
                                  ('breakout',),fake_robust(None,specs,DEFAULTS),
                                  run_robustness=lambda *a,**k: 1/0)
    assert not report['attempted']


def test_still_rejects_when_no_risk_size_passes():
    specs=deepcopy(BASE_SPECS)
    initial=fake_robust(None,specs,DEFAULTS)
    def no_pass(*args,**kwargs):
        r=fake_robust(*args,**kwargs)
        r['passes_screen']=False
        return r
    out,res,meta=recover_train_risk('TRAIN',specs,DEFAULTS,('breakout',),initial,run_robustness=no_pass)
    assert not meta['recovered'] and meta['attempted']
    assert out is specs and res is initial


def test_individual_confirmation_requires_both_cost_scenarios_and_funding_limits():
    spec=deepcopy(BASE_SPECS)
    cfg={**DEFAULTS,'min_trades_per_strategy':8,'min_profit_factor':1.2}
    def fake(*args,**kwargs):
        stress=kwargs['active_families'][0]=='breakout' and args[2]['spread_points']>DEFAULTS['spread_points']
        return {'summary':{'status':'BRECHA_TRAILING' if stress else 'PERIODO_FINALIZADO',
                'profit_factor':1.3,'total_pnl_usd':500,'trades':15,'max_drawdown_pct':-2}}
    ok,evidence=confirm_isolated_full_train(None,spec,cfg,('breakout',),run_backtest=fake)
    assert not ok and evidence['breakout']['reasons']==['brecha_fondeo']


def test_risk_optimizer_does_not_mutate_proposals():
    before=deepcopy(BASE_SPECS)
    initial=fake_robust(None,before,DEFAULTS)
    recover_train_risk('TRAIN',before,DEFAULTS,('breakout',),initial,run_robustness=fake_robust)
    assert before==BASE_SPECS


def test_skip_expensive_recovery_for_negative_edge():
    initial=fake_robust(None,BASE_SPECS,DEFAULTS)
    initial['adverse_summary']['total_pnl_usd']=-500
    specs,result,meta=recover_train_risk('TRAIN',BASE_SPECS,DEFAULTS,('breakout',),initial,
        run_robustness=lambda *a,**kw: 1/0)
    assert not meta['attempted']
    assert 'ventaja neta' in meta['reason']
