"""Exploración simbólica acotada, SIN eval, exec ni código libre de IA.

Cada fórmula es una combinación lineal de 2–3 características causales ya
implementadas. No equivale a invención ilimitada ni a descubrimiento validado.
"""
from __future__ import annotations
import math
import numpy as np
import pandas as pd

FEATURES=('momentum','ema_spread','range_break','zscore','vol_ratio')


def validate_formula(formula):
    if isinstance(formula,dict) and formula.get('version')==4:
        from math_dsl import validate
        return validate(formula)
    if not isinstance(formula,dict):raise ValueError('formula debe ser diccionario')
    features=formula.get('features');weights=formula.get('weights')
    if not isinstance(features,list) or len(features) not in (2,3) or len(set(features))!=len(features):
        raise ValueError('Se requieren dos o tres factores únicos')
    if any(x not in FEATURES for x in features):raise ValueError('Factor simbólico no auditado')
    if not isinstance(weights,list) or len(weights)!=len(features) or any(type(w) not in (int,float) or not math.isfinite(w) or abs(w)>2 for w in weights):
        raise ValueError('Pesos inválidos')
    if sum(abs(w) for w in weights)<.3:raise ValueError('Fórmula trivial')
    window=formula.get('window',20);threshold=formula.get('threshold',.8)
    if type(window) is not int or not 8<=window<=80:raise ValueError('Ventana inválida')
    if type(threshold) not in (int,float) or not math.isfinite(threshold) or not .2<=threshold<=3:
        raise ValueError('Umbral inválido')
    return {'features':features[:],'weights':[round(float(x),3) for x in weights],
            'window':int(window),'threshold':round(float(threshold),3)}


def generate(seed,iteration,family):
    import hashlib
    token=int.from_bytes(hashlib.sha256(f'{seed}/{iteration}/{family}'.encode()).digest()[:8],'little')
    rng=np.random.default_rng(token)
    features=[str(x) for x in rng.choice(FEATURES,size=int(rng.integers(2,4)),replace=False)]
    # Reversión prefiere dirección contraria: coeficientes negativos frecuentes.
    weights=rng.uniform(-1.4,1.4,size=len(features))
    if family=='reversion':weights=-weights
    return validate_formula({'features':features,'weights':[float(x) for x in np.round(weights,3)],
                            'window':int(rng.integers(12,55)), 'threshold':round(float(rng.uniform(.45,1.7)),3)})


def signal(frame,formula):
    """Señal al CIERRE de la barra; motor existente ejecuta en apertura siguiente.
    Los factores emplean información de barras previas (shift) o cierre actual conocido.
    """
    if isinstance(formula,dict) and formula.get('version')==4:
        from math_dsl import signal as ast_signal
        return ast_signal(frame,formula)
    f=validate_formula(formula)
    close=frame['Close'].astype(float)
    n=f['window']
    previous_mean=close.rolling(n,min_periods=n).mean().shift(1)
    previous_std=close.rolling(n,min_periods=n).std().shift(1)
    hi=frame['High'].rolling(n,min_periods=n).max().shift(1)
    lo=frame['Low'].rolling(n,min_periods=n).min().shift(1)
    ranges=(frame['High']-frame['Low']).astype(float)
    basis={
        'momentum':(close/close.shift(n)-1)*100,
        'ema_spread':((close.ewm(span=max(3,n//2),adjust=False).mean()-close.ewm(span=n,adjust=False).mean())/close)*100,
        'range_break':((close-hi)/(hi-lo).replace(0,np.nan)).clip(-3,3),
        'zscore':((close-previous_mean)/previous_std.replace(0,np.nan)).clip(-3,3),
        'vol_ratio':(ranges.rolling(5,min_periods=5).mean().shift(1)/ranges.rolling(n,min_periods=n).mean().shift(1).replace(0,np.nan)-1).clip(-3,3),
    }
    # Estandarización causal: escala previa de cada feature sin usar observaciones futuras.
    score=pd.Series(0.,index=frame.index)
    for name,w in zip(f['features'],f['weights']):
        x=basis[name].replace([np.inf,-np.inf],np.nan)
        causal_scale=x.abs().rolling(max(25,n),min_periods=max(25,n)).median().shift(1).clip(lower=.05)
        score=score+(x/causal_scale).clip(-3,3).fillna(0.)*w
    score=score/sum(abs(w) for w in f['weights'])
    out=np.zeros(len(frame),dtype=np.int8)
    long=(score>=f['threshold'])&(score.shift(1)<f['threshold'])
    short=(score<=-f['threshold'])&(score.shift(1)>-f['threshold'])
    out[long.fillna(False).to_numpy()]=1
    out[short.fillna(False).to_numpy()]=-1
    return out


def inject(specs,seed,attempt,force=False):
    """Propone fórmulas nuevas de manera determinista, sin acceder a resultados OOS."""
    from engine import validate_specs
    raw={k:dict(v) for k,v in specs.items() if k in ('trend','reversion','breakout')}
    family=('trend','reversion','breakout')[(int(attempt)-1)%3]
    raw[family]['formula']=generate(seed,attempt,family)
    if family=='breakout':raw[family]['mode']='formula'
    else:raw[family]['signal_kind']='formula'
    return validate_specs(raw)
