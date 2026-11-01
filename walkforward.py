"""Validación walk-forward cronológica PRELIMINAR (sin llamadas API).

Los candidatos son una parrilla determinista fijada antes de observar resultados.
En cada ventana se seleccionan SOLO con la ventana de entrenamiento; se prueban
UNA SOLA VEZ sobre el siguiente bloque. Las ventanas de test no se reutilizan
para ajustar la selección dentro de esta corrida.

Importante: repetir misiones mirando los resultados convierte esas ventanas en
información de desarrollo. La evaluación final independiente se mantiene aparte.
"""
from __future__ import annotations
import numpy as np
from engine import BASE_SPECS, FAMILIES, backtest, validate_specs
from optimizer import local_variant
from temporal_split import futures_session_dates


class WalkForwardStopped(Exception):
    """La misión pidió pausar o cancelar durante una etapa costosa."""


def chronological_folds(df, min_train_sessions=50, test_sessions=20,
                        embargo_sessions=1, max_folds=3):
    """Devuelve pares (train,test) como índices sin traslapes ni filtración temporal."""
    if df.index.tz is None:
        raise ValueError('Walk-forward necesita barras con zona horaria UTC.')
    if not df.index.is_monotonic_increasing or not df.index.is_unique:
        raise ValueError('Datos no ordenados o con timestamps duplicados.')
    dates=futures_session_dates(df.index)
    days=np.unique(dates)
    folds=[]
    train_end=int(min_train_sessions)
    for _ in range(int(max_folds)):
        test_start=train_end+int(embargo_sessions)
        test_end=test_start+int(test_sessions)
        if test_end>len(days):
            break
        train_idx=np.flatnonzero(np.isin(dates,days[:train_end]))
        test_idx=np.flatnonzero(np.isin(dates,days[test_start:test_end]))
        if len(train_idx)>=200 and len(test_idx)>=200:
            folds.append((train_idx,test_idx,{
                'training_start':str(days[0]),'training_end':str(days[train_end-1]),
                'test_start':str(days[test_start]),'test_end':str(days[test_end-1]),
                'train_sessions':train_end,'test_sessions':int(test_sessions),
                'embargo_sessions':int(embargo_sessions),
            }))
        train_end=test_end  # entrenar en el pasado acumulado, NUNCA en el futuro.
    return folds


def annual_folds(df, train_start_year=2021, train_end_year=2022,
                 test_start_year=2023, max_folds=3, window='expanding',
                 embargo_sessions=1, min_sessions_per_year=150):
    """Ejemplo: 2021-22 train -> 2023 test; (2021-23 o 2022-23) -> 2024.

    Selecciona períodos exclusivamente por fecha; no mira retornos del año test.
    El holdout final es responsabilidad del worker y NO debe incluirse en df.
    """
    a,b,t=map(int,(train_start_year,train_end_year,test_start_year))
    if not (a<=b<t and t==b+1):
        raise ValueError('Años: train inicial debe terminar exactamente antes del primer test.')
    if window not in ('expanding','rolling'):
        raise ValueError('Ventana anual debe ser expanding o rolling.')
    dt=df.index.tz_convert('America/New_York')
    dates=futures_session_dates(df.index)
    years=np.asarray([d.year for d in dates])
    folds=[]
    duration=b-a+1
    for n in range(int(max_folds)):
        test_year=t+n
        train_first=a if window=='expanding' else a+n
        train_last=test_year-1
        train_idx=np.flatnonzero((years>=train_first)&(years<=train_last))
        test_idx=np.flatnonzero(years==test_year)
        if not len(train_idx) or not len(test_idx):
            break
        # Una sesión M1 puede tener 390 velas; NO confundir 200 barras con un año.
        annual_coverage_ok=all(
            len(np.unique(dates[(years==year)]))>=int(min_sessions_per_year)
            for year in range(train_first,test_year+1))
        if not annual_coverage_ok:break
        # Embargo de X días de mercado antes del test, sin usar datos del futuro.
        if embargo_sessions:
            distinct=np.unique(dates[train_idx])
            if len(distinct)<=embargo_sessions:break
            train_idx=train_idx[dates[train_idx]<=distinct[-embargo_sessions-1]]
        if len(train_idx)<200 or len(test_idx)<200:
            break
        if df.index[train_idx].max()>=df.index[test_idx].min():
            raise AssertionError('Fuga temporal: entrenamiento se solapa con test.')
        folds.append((train_idx,test_idx,{
            'training_start':str(min(dates[train_idx])),
            'training_end':str(max(dates[train_idx])),
            'test_start':str(min(dates[test_idx])),
            'test_end':str(max(dates[test_idx])),
            'train_years':f'{train_first}-{train_last}',
            'test_year':test_year,
            'window':window,
            'train_sessions':len(np.unique(dates[train_idx])),
            'test_sessions':len(np.unique(dates[test_idx])),
            'embargo_sessions':int(embargo_sessions),
        }))
    return folds


def _stress_cfg(cfg):
    return {**cfg, 'spread_points':float(cfg['spread_points'])*2,
            'slippage_points':float(cfg['slippage_points'])*2}


def _train_score(base, stress, min_trades, min_profit_factor=1.20, max_dd_pct=5.0):
    b=base['summary'];s=stress['summary']
    pnl=float(b['total_pnl_usd']);stressed=float(s['total_pnl_usd'])
    n=int(b['trades'])
    pf=b.get('profit_factor')
    spf=s.get('profit_factor')
    pf=float(pf) if pf is not None else 0.0
    spf=float(spf) if spf is not None else 0.0
    dd=abs(float(b['max_drawdown_pct']))
    dd_stress=abs(float(s['max_drawdown_pct']))
    # Beneficio USD por unidad de DD en porcentaje, con mayor peso a costos adversos.
    risk_adjusted=(.4*pnl+.6*stressed)/max(0.5,dd,dd_stress)
    penalty=max(0,min_trades-n)*200
    if str(b['status']).startswith('BRECHA') or str(s['status']).startswith('BRECHA'):
        penalty+=10000
    if min(pf,spf)<min_profit_factor:
        penalty+=2000*(min_profit_factor-min(pf,spf)+1)
    if max(dd,dd_stress)>max_dd_pct:
        penalty+=300*(max(dd,dd_stress)-max_dd_pct)
    score=risk_adjusted-penalty
    eligible=(n>=min_trades and pnl>0 and stressed>0 and
              pf>=min_profit_factor and spf>=min_profit_factor and
              max(dd,dd_stress)<=max_dd_pct and
              not str(b['status']).startswith('BRECHA') and
              not str(s['status']).startswith('BRECHA'))
    return score,eligible


def evaluate_walk_forward(dev, cfg, *, seed=42, candidates_per_family=4,
                          min_train_sessions=50,test_sessions=20,
                          embargo_sessions=1,max_folds=3,progress_hook=None):
    """Independiente de los parámetros elegidos en desarrollo completo.

    En cada fold optimiza cada familia con train y evalúa en el test posterior.
    La cartera OOS solo activa familias aprobadas EN TRAIN, no seleccionadas
    según test. Las pruebas se reinician con capital inicial en cada fold;
    sumar PnL de folds no constituye curva continua de una cuenta real.
    """
    scheme=cfg.get('wfa_scheme','sessions')
    if scheme=='annual':
        folds=annual_folds(dev,
            cfg.get('wfa_train_start_year',2021),cfg.get('wfa_train_end_year',2022),
            cfg.get('wfa_test_start_year',2023),max_folds,
            cfg.get('wfa_year_window','expanding'),embargo_sessions,
            cfg.get('wfa_min_sessions_per_year',150))
    else:
        folds=chronological_folds(dev,min_train_sessions,test_sessions,
                                  embargo_sessions,max_folds)
    sessions=len(np.unique(np.asarray(dev.index.tz_convert('America/New_York').date)))
    if len(folds)<(1 if scheme=='annual' else 2):
        return {'available':False,'verdict':'EVIDENCIA INSUFICIENTE',
                'reason':(f'Histórico de desarrollo con {sessions} sesiones. Se necesitan ventanas de prueba válidas; '+
                          ('para anual, incluye los años train y al menos 2 años test antes del holdout reservado.' if scheme=='annual' else 'para sesiones, aumenta cobertura o reduce los tamaños de ventanas.')),
                'configuration':{'min_train_sessions':min_train_sessions,'test_sessions':test_sessions,
                                 'embargo_sessions':embargo_sessions,'max_folds':max_folds},
                'warning':'No se sustituyen ventanas ausentes con datos inventados.'}
    candidates_per_family=max(2,min(8,int(candidates_per_family)))
    # Pool propuesto por una semilla fija, INDEPENDIENTE del histórico y los
    # intentos Gemini del resto del experimento; evita fuga de folds futuros.
    candidates=[validate_specs(BASE_SPECS)]
    for i in range(1,candidates_per_family):
        candidates.append(local_variant(BASE_SPECS,i,int(seed)+991))
    stressed_cfg=_stress_cfg(cfg)
    min_trades=max(5,int(cfg.get('min_trades_per_strategy',8)))
    fold_results=[]
    cumulative={f:{'test_net_pnl_usd':0.,'test_trades':0,'profitable_folds':0,'test_gross_profit':0.,'test_gross_loss':0.,'test_stress_gross_profit':0.,
                   'test_stress_gross_loss':0.,'max_test_drawdown_pct':0.,'folds_pf_pass':0,
                   'training_admitted_folds':0,'test_stressed_pnl_usd':0.} for f in FAMILIES}
    portfolio_pnl=0.; portfolio_trades=0; portfolio_stress_pnl=0.; portfolio_days=[]
    for fold_num,(train_idx,test_idx,info) in enumerate(folds,1):
        if progress_hook and progress_hook(fold_num,len(folds)) is False:
            raise WalkForwardStopped()
        train=dev.iloc[train_idx];test=dev.iloc[test_idx]
        chosen={};families={};active=[]
        for family in FAMILIES:
            rankings=[]
            for candidate_no,specs in enumerate(candidates):
                base=backtest(train,specs,cfg,active_families=(family,))
                stressed=backtest(train,specs,stressed_cfg,active_families=(family,))
                score,ok=_train_score(base,stressed,min_trades,
                    float(cfg.get('min_profit_factor',1.20)),float(cfg.get('max_drawdown_strategy_pct',5.)))
                rankings.append((score,-candidate_no,ok,specs,base,stressed))
            eligible=[row for row in rankings if row[2]]
            # Si train no justifica esta estrategia, NO la incluimos en cartera OOS.
            winner=max(eligible if eligible else rankings,key=lambda x:(x[0],x[1]))
            score,_,admitted,chosen_spec,train_result,train_stress=winner
            chosen[family]=dict(chosen_spec[family])
            if admitted:active.append(family)
            # Se muestra resultado OOS aun si no se admitió a la cartera,
            # exclusivamente para auditoría (no sirve para selección retroactiva).
            oos=backtest(test,chosen_spec,cfg,active_families=(family,))
            oos_stress=backtest(test,chosen_spec,stressed_cfg,active_families=(family,))
            bs=oos['summary'];ss=oos_stress['summary']
            cumulative[family]['test_net_pnl_usd']+=float(bs['total_pnl_usd'])
            cumulative[family]['test_trades']+=int(bs['trades'])
            cumulative[family]['test_stressed_pnl_usd']+=float(ss['total_pnl_usd'])
            cumulative[family]['profitable_folds']+=int(float(bs['total_pnl_usd'])>0)
            cumulative[family]['test_gross_profit']+=float(bs.get('gross_profit_usd',0))
            cumulative[family]['test_gross_loss']+=abs(float(bs.get('gross_loss_usd',0)))
            cumulative[family]['test_stress_gross_profit']+=float(ss.get('gross_profit_usd',0))
            cumulative[family]['test_stress_gross_loss']+=abs(float(ss.get('gross_loss_usd',0)))
            cumulative[family]['max_test_drawdown_pct']=min(
                cumulative[family]['max_test_drawdown_pct'],float(bs['max_drawdown_pct']))
            pf_test=bs.get('profit_factor')
            cumulative[family]['folds_pf_pass']+=int(pf_test is not None and float(pf_test)>=float(cfg.get('min_profit_factor',1.20)))
            cumulative[family]['training_admitted_folds']+=int(admitted)
            families[family]={
                'admitted_from_training':bool(admitted),
                'train_pnl_usd':train_result['summary']['total_pnl_usd'],
                'train_stress_pnl_usd':train_stress['summary']['total_pnl_usd'],
                'train_trades':train_result['summary']['trades'],
                'test_pnl_usd':bs['total_pnl_usd'],
                'test_stress_pnl_usd':ss['total_pnl_usd'],
                'test_trades':bs['trades'],
                'train_profit_factor':train_result['summary'].get('profit_factor'),
                'test_profit_factor':bs.get('profit_factor'),
                'test_stress_profit_factor':ss.get('profit_factor'),
                'test_max_drawdown_pct':bs['max_drawdown_pct'],
                'params':chosen_spec[family],
            }
        # Unión exclusivamente de parámetros elegidos usando TRAIN de este fold.
        combined=validate_specs(chosen)
        combined_result=None
        if active:
            p=backtest(test,combined,cfg,active_families=tuple(active))
            ps=backtest(test,combined,stressed_cfg,active_families=tuple(active))
            combined_result={'pnl_usd':p['summary']['total_pnl_usd'],
                             'stressed_pnl_usd':ps['summary']['total_pnl_usd'],
                             'trades':p['summary']['trades'],
                             'max_drawdown_pct':p['summary']['max_drawdown_pct'],
                             'status':p['summary']['status'],
                             'families':active}
            portfolio_pnl+=float(p['summary']['total_pnl_usd'])
            portfolio_stress_pnl+=float(ps['summary']['total_pnl_usd'])
            portfolio_trades+=int(p['summary']['trades'])
            portfolio_days.extend(p['daily'])
        fold_results.append({'fold':fold_num,'window':info,'families':families,
                             'portfolio':combined_result})
    for f in FAMILIES:
        c=cumulative[f]
        c['test_net_pnl_usd']=round(c['test_net_pnl_usd'],2)
        c['test_stressed_pnl_usd']=round(c['test_stressed_pnl_usd'],2)
        c['profitable_folds_pct']=round(c['profitable_folds']/len(folds)*100,1)
        c['test_profit_factor']=(round(c['test_gross_profit']/c['test_gross_loss'],3)
                                 if c['test_gross_loss']>0 else None)
        c['test_stress_profit_factor']=(round(c['test_stress_gross_profit']/c['test_stress_gross_loss'],3)
                                        if c['test_stress_gross_loss']>0 else None)
        c['pnl_per_drawdown_point']=(round(c['test_net_pnl_usd']/max(.5,abs(c['max_test_drawdown_pct'])),2))
        # El test no se usa para incluir retrospectivamente a la familia.
        c['evidence']='PROMETEDORA, NO VALIDADA' if (
            c['profitable_folds']>=max(2,len(folds)-1)
            and c['test_net_pnl_usd']>0 and c['test_stressed_pnl_usd']>0
            and c['test_profit_factor'] is not None
            and c['test_profit_factor']>=float(cfg.get('min_profit_factor',1.20))
            and c['test_stress_profit_factor'] is not None
            and c['test_stress_profit_factor']>=float(cfg.get('min_profit_factor',1.20))
            and abs(c['max_test_drawdown_pct'])<=float(cfg.get('max_drawdown_strategy_pct',5.0))
            and c['folds_pf_pass']>=max(2,len(folds)-1)
            and c['test_trades']>=min_trades*len(folds)) else 'NO CONFIRMADA'
    admitted_all_folds=sum(len(fr['portfolio']['families'])==3 for fr in fold_results if fr['portfolio'])
    promising_all=all(cumulative[f]['evidence']=='PROMETEDORA, NO VALIDADA' for f in FAMILIES)
    promising_portfolio=(portfolio_pnl>0 and portfolio_stress_pnl>0
                         and portfolio_trades>=min_trades*len(folds))
    return {'available':True,'verdict':('PROMETEDOR, NO VALIDADO' if promising_all and
                        promising_portfolio and admitted_all_folds>=2 else 'NO CONFIRMADO'),
            'folds':fold_results,'family_summary':cumulative,
            'portfolio':{'test_pnl_sum_usd':round(portfolio_pnl,2),
                         'test_stress_pnl_sum_usd':round(portfolio_stress_pnl,2),
                         'test_trades_sum':portfolio_trades,
                         'folds_with_all_three_admitted':admitted_all_folds,
                         'daily_oos':portfolio_days},
            'configuration':{'min_train_sessions':min_train_sessions,
                             'test_sessions':test_sessions,'embargo_sessions':embargo_sessions,
                             'max_folds':max_folds,'candidates_per_family':candidates_per_family,
                             'seed':int(seed),'scheme':scheme,
                             'minimum_profit_factor':float(cfg.get('min_profit_factor',1.20)),
                             'maximum_drawdown_pct':float(cfg.get('max_drawdown_strategy_pct',5.0))},
            'warning':('Este walk-forward es PRELIMINAR. Los folds usan capital reiniciado; '
                       'no reproducen una sola cuenta continua. Repetir misiones sobre el '
                       'mismo histórico contamina las pruebas. El holdout final no fue usado.')}
