"""V3.3: rescate prudente del dimensionamiento solo en TRAIN.

NO crea señales, NO cambia los stops o el modelo de costos y NO toca WFA/holdout.
Las variantes se prueban sobre el mismo desarrollo y, por tanto, TODA mejora es
in-sample hasta validar cronológicamente después.
"""
from __future__ import annotations
from copy import deepcopy
from engine import robustness


def _snapshot(multiplier, result):
    b=result['base']['summary']; s=result['adverse_summary']
    return {
        'risk_multiplier':round(multiplier,3),
        'passes_train':bool(result.get('passes_screen')),
        'pnl_usd':b.get('total_pnl_usd'),
        'pnl_costs_x2_usd':s.get('total_pnl_usd'),
        'profit_factor':b.get('profit_factor'),
        'pf_costs_x2':s.get('profit_factor'),
        'max_drawdown_pct':b.get('max_drawdown_pct'),
        'status':b.get('status'),
        'stress_status':s.get('status'),
        'trades':b.get('trades'),
        'score_train':result.get('score'),
    }


def _is_funding_breach(result):
    b=result['base']['summary']; s=result['adverse_summary']
    return str(b.get('status','')).startswith('BRECHA') or str(s.get('status','')).startswith('BRECHA')


def recover_train_risk(frame, specs, cfg, families, initial_result, *, run_robustness=robustness):
    """Ensaya tamaños menores SOLO tras rechazo por brecha en TRAIN.

    Devuelve (specs, resultado, informe). No promueve una estrategia si los filtros
    siguen fallando. Los multiplicadores alteran ejecución discreta (lot_step).
    """
    families=tuple(families)
    info={
        'scope':'TRAIN_EXCLUSIVAMENTE',
        'attempted':False,
        'recovered':False,
        'chosen_multiplier':None,
        'variants':[],
        'note':'Nunca utiliza WFA, holdout ni datos posteriores; una mejora en TRAIN no acredita ventaja.',
    }
    if not cfg.get('full_train_risk_recovery',True) or initial_result.get('passes_screen') or not families or not _is_funding_breach(initial_result):
        info['reason']='Sin brecha de fondeo en TRAIN, o ya supera el filtro, o rescate desactivado.'
        return specs,initial_result,info
    b=initial_result['base']['summary'];stress=initial_result['adverse_summary']
    # No gastar tres backtests completos si tampoco hay una señal mínima de
    # ventaja neta bajo los costos. Esta puerta es TRAIN, no OOS.
    floor_pf=max(.9,float(cfg.get('min_profit_factor',1.2))*.75)
    if (float(b.get('total_pnl_usd') or 0)<=0 or float(stress.get('total_pnl_usd') or 0)<=0 or
        float(b.get('profit_factor') or 0)<floor_pf or float(stress.get('profit_factor') or 0)<floor_pf):
        info['reason']='Sin evidencia mínima de ventaja neta en TRAIN y costos x2: no conviene gastar CPU reduciendo riesgo.'
        return specs,initial_result,info
    # Predefinido sin observar resultado y únicamente disminuye exposición.
    baseline=max(float(specs[f].get('risk_multiplier',1.0)) for f in families)
    info['attempted']=True
    info['original_multiplier']=baseline
    info['variants'].append({'stage':'original', **_snapshot(baseline,initial_result)})
    seen={tuple(float(specs[f].get('risk_multiplier',1.0)) for f in families)}
    successes=[]
    for fraction in (0.65,0.4,0.25):
        proposed=deepcopy(specs)
        for f in families:
            proposed[f]['risk_multiplier']=max(0.25,round(float(specs[f].get('risk_multiplier',1.0))*fraction,4))
        signature=tuple(proposed[f]['risk_multiplier'] for f in families)
        if signature in seen:continue
        seen.add(signature)
        outcome=run_robustness(frame,proposed,cfg,active_families=families,all_families_required=False)
        entry={'stage':'risk_reduction','multipliers_by_family':dict(zip(families,signature)),
               **_snapshot(max(signature),outcome)}
        info['variants'].append(entry)
        if outcome.get('passes_screen'):
            successes.append((proposed,outcome,entry))
    if not successes:
        info['reason']='Ningún tamaño de riesgo menor superó TRAIN completo y costos x2.'
        return specs,initial_result,info
    # Criterio fijado antes del experimento: mejor PnL stress/DD, desempate
    # por menor riesgo. El WFA sigue siendo la prueba independiente.
    def key(item):
        _,out,e=item
        pnl=float(out['adverse_summary'].get('total_pnl_usd') or 0)
        dd=max(0.5,abs(float(out['base']['summary'].get('max_drawdown_pct') or 0)),
               abs(float(out['adverse_summary'].get('max_drawdown_pct') or 0)))
        return (pnl/dd,-e['risk_multiplier'])
    chosen_specs,chosen_result,entry=max(successes,key=key)
    info.update(recovered=True,chosen_multiplier=entry['risk_multiplier'],
                chosen_multipliers_by_family=entry['multipliers_by_family'],
                reason='Tamaño de riesgo viable solo en TRAIN; falta validación independiente.')
    return chosen_specs,chosen_result,info


def confirm_isolated_full_train(frame, specs, cfg, families, *, run_backtest=None):
    """Confirmar de nuevo por familia en cuenta AISLADA y costos x2.

    No reutiliza el PnL atribuido a la cartera; usar esa atribución podría
    ocultar incumplimientos de la estrategia en solitario.
    """
    if run_backtest is None:
        from engine import backtest
        run_backtest_fn=backtest
    else:
        run_backtest_fn=run_backtest
    stressed={**cfg, 'spread_points':float(cfg['spread_points'])*2,
              'slippage_points':float(cfg['slippage_points'])*2}
    out={};all_pass=True
    for family in families:
        base=run_backtest_fn(frame,specs,cfg,active_families=(family,))['summary']
        stress=run_backtest_fn(frame,specs,stressed,active_families=(family,))['summary']
        minimum=float(cfg.get('min_profit_factor',1.2));dd=float(cfg.get('max_drawdown_strategy_pct',5))
        reasons=[]
        if base.get('profit_factor') is None or float(base['profit_factor'])<minimum:reasons.append('PF_base')
        if stress.get('profit_factor') is None or float(stress['profit_factor'])<minimum:reasons.append('PF_costos_x2')
        if float(base.get('total_pnl_usd') or 0)<=0 or float(stress.get('total_pnl_usd') or 0)<=0:reasons.append('PnL_no_positivo')
        if int(base.get('trades') or 0)<int(cfg.get('min_trades_per_strategy',8)):reasons.append('muestra_insuficiente')
        if max(abs(float(base.get('max_drawdown_pct') or 0)),abs(float(stress.get('max_drawdown_pct') or 0)))>dd:reasons.append('DD_excesivo')
        if any(str(x.get('status','')).startswith('BRECHA') for x in (base,stress)):reasons.append('brecha_fondeo')
        out[family]={'base':base,'stress':stress,'reasons':reasons,'approved_train':not reasons}
        if reasons:all_pass=False
    return all_pass,out
