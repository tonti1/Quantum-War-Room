"""Preselección de familias por separado. Nunca usar los resultados OOS para seleccionar."""
from __future__ import annotations
from engine import FAMILIES, backtest
import numpy as np
from temporal_split import futures_session_dates
from quant_research import multiregime_screen

def _stress_cfg(cfg):
    return {**cfg,'spread_points':float(cfg['spread_points'])*2,
            'slippage_points':float(cfg['slippage_points'])*2}

def recent_training_sessions(frame, max_sessions=45):
    """Filtro de entrenamiento en ventana reciente, SOLO preliminar.

    El WFA independiente permanece obligatorio para confirmar cualquier candidata.
    """
    dates=futures_session_dates(frame.index)
    distinct=np.unique(dates)
    if len(distinct)<=max_sessions:return frame
    start=int(np.searchsorted(dates,distinct[-max_sessions]))
    return frame.iloc[start:].copy()

def screen_independent(frame,specs,cfg, *, run_backtest=backtest):
    if cfg.get('multiregime_enabled',False):
        result=multiregime_screen(frame,specs,cfg,run_backtest)
        if result is not None:
            return result
    minimum=float(cfg.get('min_profit_factor',1.20))
    min_trades=int(cfg.get('min_trades_per_strategy',8))
    dd_max=float(cfg.get('max_drawdown_strategy_pct',5.0))
    frame=recent_training_sessions(frame,int(cfg.get('prefilter_sessions',45)))
    findings={};qualified=[]
    for family in FAMILIES:
        base=run_backtest(frame,specs,cfg,active_families=(family,))
        stress=run_backtest(frame,specs,_stress_cfg(cfg),active_families=(family,))
        b=base['summary'];s=stress['summary']
        reasons=[]
        if int(b['trades'])<min_trades:reasons.append('operaciones_insuficientes')
        if b.get('profit_factor') is None or float(b['profit_factor'])<minimum:reasons.append('pf_base_inferior_1_20')
        if s.get('profit_factor') is None or float(s['profit_factor'])<minimum:reasons.append('pf_costos_x2_inferior_1_20')
        if float(b['total_pnl_usd'])<=0 or float(s['total_pnl_usd'])<=0:reasons.append('rentabilidad_neta_no_positiva')
        if max(abs(float(b['max_drawdown_pct'])),abs(float(s['max_drawdown_pct'])))>dd_max:reasons.append('drawdown_excede_limite')
        if str(b['status']).startswith('BRECHA') or str(s['status']).startswith('BRECHA'):reasons.append('brecha_reglas_fondeo')
        findings[family]={'approved_train':not reasons, 'reasons':reasons,
                          'base':b,'stress':s,
                          'diagnosis':b.get('breach_evidence'),
                          'note':'Resultado solo desarrollo; aprobación preliminar, no validación independiente.'}
        if not reasons:qualified.append(family)
    return {'families':findings,'approved':qualified,
            'prefilter_bars':len(frame),'prefilter_start':str(frame.index.min()),
            'prefilter_end':str(frame.index.max()),
            'warning':'Prefiltro sobre tramo reciente de TRAIN; NO sustituye walk-forward ni datos verdaderamente fuera de muestra.',
            'none_approved':not bool(qualified),
            'criterion':f'PF >= {minimum:g}, PF x2 >= {minimum:g}, PnL > 0, sin brecha, DD <= {dd_max:g}%'}
