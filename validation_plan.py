"""Planificador temporal: no crea años/días ausentes ni usa resultados del test.

Se llama sobre DEVELOPMENT solamente; HOLDOUT siempre queda fuera.
"""
from __future__ import annotations
from collections import Counter
import pandas as pd
from temporal_split import futures_session_dates


def describe_coverage(frame):
    if frame.empty:
        return {'sessions': 0, 'years': {}, 'start': None, 'end': None, 'bars': 0}
    days=sorted(set(futures_session_dates(frame.index)))
    counts=Counter(x.year for x in days)
    return {'sessions':len(days),'years':dict(sorted(counts.items())),
            'start':str(days[0]),'end':str(days[-1]),'bars':len(frame)}


def recommend_walkforward(frame, cfg):
    """Selecciona un protocolo por COBERTURA, nunca por PnL/PF (sin fuga de resultados)."""
    coverage=describe_coverage(frame)
    d=coverage['sessions']
    years=coverage['years']
    minimum=int(cfg.get('wfa_min_sessions_per_year',150))
    complete=[y for y,n in sorted(years.items()) if n>=minimum]
    consecutive=[]
    for y in complete:
        if not consecutive or y==consecutive[-1]+1:
            consecutive.append(y)
        else:
            consecutive=[y]
        if len(consecutive)>=3:
            break
    if len(consecutive)>=3:
        start=consecutive[0];test=start+2
        last=max(complete)
        folds=min(int(cfg.get('wfa_max_folds',3)),last-test+1)
        return {'available':True,'type':'annual','config':{
            **cfg,'wfa_scheme':'annual','wfa_train_start_year':start,
            'wfa_train_end_year':test-1,'wfa_test_start_year':test,
            'wfa_year_window':cfg.get('wfa_year_window','expanding')},
            'min_train_sessions':None,'test_sessions':None,'max_folds':max(1,folds),
            'coverage':coverage,'reason':f'Cobertura suficiente: entrenamiento {start}-{test-1}; OOS desde {test}.',
            'evidence_level':'VALIDACIÓN TEMPORAL EXPLORATORIA'}
    # Dos folds cronológicos con embargo, sin fingir una validación anual.
    if d>=120:
        train=max(55,int(d*.50));test=max(18,int((d-train-3)//2))
    elif d>=70:
        train=max(35,int(d*.5));test=max(10,int((d-train-3)//2))
    else:
        return {'available':False,'type':'insufficient','config':dict(cfg),
                'coverage':coverage,'reason':f'Solo {d} sesiones de desarrollo: menos de 70 para dos ventanas diagnósticas.',
                'evidence_level':'INSUFICIENTE'}
    return {'available':True,'type':'sessions','config':{**cfg,'wfa_scheme':'sessions'},
            'min_train_sessions':train,'test_sessions':test,'max_folds':2,
            'coverage':coverage,'reason':f'{d} sesiones disponibles: 2 ventanas diagnósticas de {test} sesiones, train inicial {train}; no es validación anual.',
            'evidence_level':'DIAGNÓSTICO CORTO - NO CONFIRMADO'}
