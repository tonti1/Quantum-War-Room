"""Optimizador local y controlado para las tres familias ya implementadas.
No utiliza Gemini, no descarga documentos y no prueba una ventaja comercializable.
"""
from __future__ import annotations
import json
import numpy as np
from engine import BASE_SPECS, RANGES, INT_KEYS, validate_specs


def apply_paper_slot(specs, opening_minutes=30):
    """La metodología del laboratorio C queda explícitamente fijada como ORB.

    SSRN inspira la hipótesis, NO se replican los filtros del estudio sobre acciones.
    """
    raw={k:dict(v) for k,v in specs.items()}
    raw['breakout']['mode']=raw['breakout'].get('mode','orb')
    raw['breakout']['opening_minutes']=int(opening_minutes)
    return validate_specs(raw)


def choose_anchor(trials):
    """Elige ancla por FAMILIA usando métricas solo del desarrollo.

    No deja que una estrategia negativa quede oculta por las otras dos.
    El rendimiento optimizado en el mismo conjunto NO es validación estadística.
    """
    anchor={k:dict(v) for k,v in BASE_SPECS.items()}
    for family in ('trend','reversion','breakout'):
        ranked=[]
        for trial in trials:
            try:
                specs=json.loads(trial['specs'])
                metrics=json.loads(trial['metrics'])
                base=metrics['base']['by_strategy'][family]
                stress=metrics['stress_costs_x2']['by_strategy'][family]
                count=int(base.get('trades',0))
                pnl=float(base.get('pnl_usd',0))
                stressed=float(stress.get('pnl_usd',0))
                # Contrastar cada candidato contra costos duplicados y tamaño mínimo.
                score=pnl*.6+stressed*.4-max(0,8-count)*250
                ranked.append((score,int(trial['attempt']),specs[family]))
            except (KeyError,TypeError,ValueError):
                continue
        if ranked:
            anchor[family]=max(ranked,key=lambda x:(x[0],-x[1]))[2]
    return apply_paper_slot(anchor)


def local_variant(anchor, attempt, seed=42):
    """Búsqueda local estocástica reproducible. No informa a Gemini ni usa API."""
    rng=np.random.default_rng(int(seed)+1009*int(attempt))
    out={k:dict(v) for k,v in anchor.items()}
    for f in ('trend','reversion','breakout'):
        for key,(lo,hi) in RANGES[f].items():
            start=float(out[f][key]); width=(hi-lo)*rng.choice([0.04,0.09,0.16])
            proposed=np.clip(start+rng.normal(0,width),lo,hi)
            out[f][key]=int(round(proposed)) if key in INT_KEYS else round(float(proposed),3)
    out['trend']['slow']=max(out['trend']['fast']+1,out['trend']['slow'])
    if out['trend']['slow']>RANGES['trend']['slow'][1]:
        out['trend']['fast']=out['trend']['slow']-1
    out['reversion']['exit_over']=max(out['reversion']['buy_under']+1,out['reversion']['exit_over'])
    out['breakout']['opening_minutes']=int(rng.choice([15,30,60]))
    # Cambiar la hipótesis de señal ocasionalmente sin usar API.
    if attempt%7==0:
        out['trend']['signal_kind']=str(rng.choice(['ema_cross','intraday_momentum','ema_pullback','volatility_expansion']))
    if attempt%9==0:
        out['reversion']['signal_kind']=str(rng.choice(['rsi','zscore','bollinger','session_mean']))
    if attempt%8==0:
        out['breakout']['mode']=str(rng.choice(['orb','orb_retest','rolling','momentum_close','volatility_breakout']))
    return validate_specs(out)


def diversify_failed_hypotheses(specs, attempt, streak):
    """Alterna familias de señal tras rechazos TRAIN consecutivos.

    No usa datos OOS, no inventa nuevos operadores; es exploración de un
    DSL auditado, no una afirmación de descubrimiento científico.
    """
    out={k:dict(v) for k,v in specs.items() if k in ('trend','reversion','breakout')}
    trend_modes=('intraday_momentum','ema_cross','ema_pullback','volatility_expansion')
    reversal_modes=('zscore','bollinger','session_mean','rsi')
    breakout_modes=('orb_retest','volatility_breakout','rolling','momentum_close','orb')
    turn=max(0,int(streak)-2)
    out['trend']['signal_kind']=trend_modes[turn%len(trend_modes)]
    out['reversion']['signal_kind']=reversal_modes[turn%len(reversal_modes)]
    out['breakout']['mode']=breakout_modes[turn%len(breakout_modes)]
    return validate_specs(out)
