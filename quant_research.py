"""V3.2: ventanas de TRAIN prefijadas, clasificación descriptiva y evaluación multiobjetivo.

No lee OOS ni holdout. No emplea datos futuros para generar señales. El nombre
'del régimen' se calcula retrospectivamente en TRAIN para auditar diversidad;
no se utiliza para decidir entradas ni para elegir ventanas ganadoras.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from temporal_split import futures_session_dates


REGIME_DESCRIPTIONS = {
    'alcista': 'avance neto de precio sobre la ventana',
    'bajista': 'descenso neto de precio sobre la ventana',
    'lateral': 'cambio neto reducido comparado con su variación',
    'alta_volatilidad': 'rango realizado alto en TRAIN',
}


def preset_windows(frame, number=4, sessions_per_window=18, min_sessions=72):
    """Ventanas cronológicas disjuntas, espaciadas ANTES de observar ganancias."""
    if frame.empty:
        return []
    dates = np.asarray(futures_session_dates(frame.index))
    sessions = np.unique(dates)
    n = len(sessions)
    if n < int(min_sessions):
        return []
    size = max(8, min(int(sessions_per_window), n // int(number)))
    starts = np.linspace(0, n-size, int(number), dtype=int)
    windows=[]
    for idx,start in enumerate(starts):
        # Comparación por sesiones (cierre de NY); sin observar resultados de trading.
        left=int(np.searchsorted(dates,sessions[start],side='left'))
        right=int(np.searchsorted(dates,sessions[start+size-1],side='right'))
        sub=frame.iloc[left:right]
        if len(sub)<200:
            continue
        change=float(sub['Close'].iloc[-1]/sub['Close'].iloc[0]-1)
        tr=((sub['High']-sub['Low'])/sub['Close']).to_numpy(dtype=float)
        realized=float(np.nanmedian(tr)) if len(tr) else 0.
        windows.append({'number':idx+1,'frame':sub,'change_pct':round(100*change,4),
                        'median_bar_range_pct':round(100*realized,4),
                        'sessions':size,'start_utc':str(sub.index[0]),'end_utc':str(sub.index[-1])})
    if windows:
        vol=[w['median_bar_range_pct'] for w in windows]
        vol_cut=float(np.quantile(vol,.75))
        for w in windows:
            # Taxonomía DESCRIPTIVA; no se usa para seleccionar las ventanas.
            trend_threshold=max(.4, w['median_bar_range_pct']*10)
            if w['median_bar_range_pct'] >= vol_cut and w['median_bar_range_pct']>0:
                w['regime']='alta_volatilidad'
            elif w['change_pct']>trend_threshold:
                w['regime']='alcista'
            elif w['change_pct']< -trend_threshold:
                w['regime']='bajista'
            else:
                w['regime']='lateral'
    return windows


def _pooled_stats(items):
    """PF de beneficios/pérdidas brutos agregados; no promedia cocientes."""
    gain=sum(max(0,float(s.get('gross_profit_usd') or 0)) for s in items)
    loss=sum(abs(min(0,float(s.get('gross_loss_usd') or 0))) for s in items)
    trades=sum(int(s.get('trades',0) or 0) for s in items)
    pnl=sum(float(s.get('total_pnl_usd',0) or 0) for s in items)
    pf=round(gain/loss,3) if loss>0 else None
    # Es el peor DD ENTRE ventanas reiniciadas, NO el DD de una cuenta continua.
    dd=min((float(s.get('max_drawdown_pct',0) or 0) for s in items),default=0)
    status='BRECHA_EN_VENTANA' if any(str(s.get('status','')).startswith('BRECHA') for s in items) else 'DIAGNOSTICO_MULTI_REGIMEN'
    return {'total_pnl_usd':round(pnl,2),'trades':trades,'profit_factor':pf,
            'gross_profit_usd':round(gain,2),'gross_loss_usd':round(-loss,2),
            'max_drawdown_pct':round(dd,3),'status':status,
            'positive_windows':sum(float(s.get('total_pnl_usd',0) or 0)>0 for s in items)}


def evaluate_candidate(windows,specs,cfg,family,runner,multiplier=1.0):
    proposal={f:dict(s) for f,s in specs.items() if f in ('trend','reversion','breakout')}
    proposal[family]['risk_multiplier']=float(multiplier)
    base=[];stress=[];details=[]
    stressed_cfg={**cfg,'spread_points':float(cfg['spread_points'])*2,
                  'slippage_points':float(cfg['slippage_points'])*2}
    for w in windows:
        b=runner(w['frame'],proposal,cfg,active_families=(family,))['summary']
        s=runner(w['frame'],proposal,stressed_cfg,active_families=(family,))['summary']
        base.append(b);stress.append(s)
        details.append({k:v for k,v in w.items() if k!='frame'} | {
            'pnl_usd':b.get('total_pnl_usd'),'pf':b.get('profit_factor'),
            'stressed_pnl_usd':s.get('total_pnl_usd'),
            'stressed_pf':s.get('profit_factor'),
            'trades':b.get('trades'),'status':b.get('status')})
    return {'base':_pooled_stats(base),'stress':_pooled_stats(stress),
            'windows':details,'risk_multiplier':round(float(multiplier),3)}


def quality_gate(result,cfg):
    b=result['base'];s=result['stress']
    pf=float(cfg.get('min_profit_factor',1.2))
    dd=float(cfg.get('max_drawdown_strategy_pct',5))
    min_trades=int(cfg.get('min_trades_per_strategy',8))
    min_positive=min(2,len(result['windows']))
    reasons=[]
    if b['trades']<min_trades:reasons.append('operaciones_insuficientes')
    if b['profit_factor'] is None or b['profit_factor']<pf:reasons.append('pf_base_inferior_1_20')
    if s['profit_factor'] is None or s['profit_factor']<pf:reasons.append('pf_costos_x2_inferior_1_20')
    if b['total_pnl_usd']<=0 or s['total_pnl_usd']<=0:reasons.append('rentabilidad_neta_no_positiva')
    if max(abs(b['max_drawdown_pct']),abs(s['max_drawdown_pct']))>dd:reasons.append('drawdown_excede_limite')
    if b['status'].startswith('BRECHA') or s['status'].startswith('BRECHA'):reasons.append('brecha_reglas_fondeo')
    if b['positive_windows']<min_positive:reasons.append('pocos_regimenes_positivos')
    return reasons


def quality_score(result):
    b=result['base'];s=result['stress']
    dd=max(.5,abs(min(b['max_drawdown_pct'],s['max_drawdown_pct'])))
    # Puntuar con la prueba adversa y robustez temporal, sin premio al DD extremo.
    return (float(s['total_pnl_usd'])/dd +
            0.15*float(b['total_pnl_usd'])/dd +
            100.0*int(b['positive_windows']))


def multiregime_screen(frame,specs,cfg,run_backtest):
    windows=preset_windows(frame,number=int(cfg.get('regime_windows',4)),
                            sessions_per_window=int(cfg.get('regime_sessions',18)),
                            min_sessions=int(cfg.get('regime_min_sessions',72)))
    if not windows:
        return None
    findings={};approved=[]
    for family in ('trend','reversion','breakout'):
        initial=evaluate_candidate(windows,specs,cfg,family,run_backtest,1.0)
        candidates=[initial]
        # Buscar dimensionamiento adicional SOLO si hay ventaja preliminar posible.
        b=initial['base'];s=initial['stress']
        pf_baseline=max(float(b['profit_factor'] or 0),float(s['profit_factor'] or 0))
        if bool(cfg.get('risk_opt_enabled',True)) and (pf_baseline>=float(cfg.get('risk_opt_pf_gate',0.9)) or str(b['status']).startswith('BRECHA')):
            for mult in (0.4,0.65):
                candidates.append(evaluate_candidate(windows,specs,cfg,family,run_backtest,mult))
        valid=[x for x in candidates if not quality_gate(x,cfg)]
        # Objetivo multiobjetivo: beneficio neto bajo stress / DD en TRAIN.
        best=max(valid or candidates,key=quality_score)
        reasons=quality_gate(best,cfg)
        best['approved_train']=not reasons
        best['reasons']=reasons
        if not reasons:
            best['failure_class']='CANDIDATA_SOLO_TRAIN'
        elif 'operaciones_insuficientes' in reasons:
            best['failure_class']='MUESTRA_INSUFICIENTE'
        elif (b['profit_factor'] is None or float(b['profit_factor'])<float(cfg.get('min_profit_factor',1.2)) or
              s['profit_factor'] is None or float(s['profit_factor'])<float(cfg.get('min_profit_factor',1.2))):
            best['failure_class']='VENTAJA_NO_DEMOSTRADA_TRAIN'
        elif 'brecha_reglas_fondeo' in reasons or 'drawdown_excede_limite' in reasons:
            best['failure_class']='RIESGO_NO_ADMISIBLE'
        else:
            best['failure_class']='ROBUSTEZ_INSUFICIENTE'

        best['risk_candidates']=[{'risk_multiplier':v['risk_multiplier'],
                                  'pnl_usd':v['base']['total_pnl_usd'],
                                  'pf':v['base']['profit_factor'],
                                  'pnl_costs_x2_usd':v['stress']['total_pnl_usd'],
                                  'drawdown_pct':v['base']['max_drawdown_pct'],
                                  'approved':not quality_gate(v,cfg)} for v in candidates]
        best['note']='Prefiltro multirrégimen solo TRAIN: ventanas predeterminadas, capital reiniciado; requiere WFA y ejecución realista.'
        findings[family]=best
        if best['approved_train']:approved.append(family)
    return {'approved':approved,'families':findings,'mode':'multi_regime_train',
            'regime_windows':[{k:v for k,v in w.items() if k!='frame'} for w in windows],
            'prefilter_start':min(w['start_utc'] for w in windows),
            'prefilter_end':max(w['end_utc'] for w in windows),
            'prefilter_bars':sum(len(w['frame']) for w in windows),
            'none_approved':not bool(approved),
            'criterion':f"PF >= {cfg.get('min_profit_factor',1.2)}, 2 ventanas positivas, DD <= {cfg.get('max_drawdown_strategy_pct',5)}%, costos x2",
            'warning':'Régimen etiquetado retrospectivamente SOLO en TRAIN. Ventanas cronológicas fijadas por tiempo, no por resultados. PnL agregado con capital reiniciado: NO representa una cartera continua.'}
