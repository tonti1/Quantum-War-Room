from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'worker.py').read_text(encoding='utf-8')
s=s.replace('from research_sources import research_context\n', 'from research_sources import research_context\nfrom walkforward import evaluate_walk_forward, WalkForwardStopped\n')
needle="""    standalone={}
    for ix,family in enumerate(FAMILIES):
        isolated=backtest(df.iloc[:start_row],specs,cfg,active_families=(family,))
        solo_mc=monte_carlo(isolated['daily'],cfg,repetitions=int(cfg['mc_runs']),seed=int(cfg['seed'])+101+ix)
        standalone[family]={'monte_carlo':solo_mc,'summary':isolated['summary'],
                            'scope':'Escenario contrafactual: familia sola en cuenta inicial de $100K; NO sumar probabilidades.'}
"""
replacement=needle+"""    # Walk-forward independiente: parámetros optimizados SOLO con la ventana train
    # de cada fold, NUNCA con el conjunto de desarrollo completo ni el holdout.
    update_job(job_id,stage='Validación walk-forward')
    event(job_id,'Validador walk-forward',
          'Comenzando validación cronológica independiente por familia (sin Gemini).')
    def wfa_progress(fold_no,total_folds):
        if interrupted(job_id):return False
        event(job_id,'Validador walk-forward',
              f'Ventana {fold_no}/{total_folds}: entrenar en pasado; probar bloque futuro una sola vez.')
        return True
    try:
        wfa=evaluate_walk_forward(df.iloc[:start_row],cfg,seed=int(cfg['seed']),
                                  candidates_per_family=int(cfg.get('wfa_candidates_per_family',3)),
                                  max_folds=int(cfg.get('wfa_max_folds',3)),
                                  progress_hook=wfa_progress)
    except WalkForwardStopped:
        return
    event(job_id,'Validador walk-forward',
          ('Resultado walk-forward: '+wfa.get('verdict','SIN RESULTADO')+
           '. No equivale a ventaja demostrada.'),
          'warning' if not wfa.get('available') else 'info')
"""
assert needle in s
s=s.replace(needle,replacement)
s=s.replace("'version':'V2.5 fuentes SSRN + nuevas lógicas acotadas', 'job_id':job_id,", "'version':'V2.6 walk-forward y selección temporal independiente', 'job_id':job_id,")
s=s.replace("'standalone':standalone,\n        'trials_count'", "'standalone':standalone,\n        'walk_forward':wfa,\n        'trials_count'")
s=s.replace("'validated_candidate':False, # Requiere datos largos + validaciones walk-forward y fuente CFD", "'validated_candidate':False, # WFA preliminar no reemplaza CFD real + pruebas externas")
s=s.replace("'No se utiliza MetaTrader 5 ni se ejecutan operaciones.',", "'No se utiliza MetaTrader 5 ni se ejecutan operaciones.',\n            'Walk-forward: folds con capital reiniciado; repetir misiones contamina los tests vistos.',")
needle2="""## 5. Evaluación de robustez

Se investigó un escenario de costos duplicados y se separó el segmento final fuera de muestra. **No hay validación walk-forward suficiente** ni un segundo histórico externo independiente. El filtro del mejor intento refleja selección por desarrollo, no validación científica.
"""
replacement2="""## 5. Evaluación de robustez y walk-forward

Se investigó un escenario de costos duplicados y se separó el holdout final. El walk-forward optimiza una pequeña parrilla de parámetros usando **solo el entrenamiento de cada ventana** y mide el test siguiente, con embargo temporal. Los folds se ejecutan con capital reiniciado y son evidencia preliminar, NO una réplica continua de cuenta. Repetir misiones sobre las mismas fechas genera sesgo de selección.

**Resultado:** {wfa.get('verdict', 'NO DISPONIBLE')}. **Ventanas:** {len(wfa.get('folds', []))}.\n
"""+"""| Familia | PnL WFA test (USD) | Costos ×2 (USD) | Folds rentables | Veredicto |
|:--|--:|--:|--:|:--|
"""+"""'''+''.join(f"| {family} | {row['test_net_pnl_usd']:,.2f} | {row['test_stressed_pnl_usd']:,.2f} | {row['profitable_folds']} | {row['evidence']} |\\n" for family,row in wfa.get('family_summary',{}).items())+f'''
**Cartera seleccionada solo en train:** PnL OOS sumado por fold = ${wfa.get('portfolio',{}).get('test_pnl_sum_usd',0):,.2f}. Esto NO significa que hubiera una sola cuenta continua.

{wfa.get('warning',wfa.get('reason',''))}
"""
assert needle2 in s
s=s.replace(needle2,replacement2)
needle3="""        file.write_text(strategy_markdown(job_id,family,record,cfg=cfg,data_info=metrics['data'],attempt=best['attempt']),encoding='utf-8')
"""
replacement3="""        note=strategy_markdown(job_id,family,record,cfg=cfg,data_info=metrics['data'],attempt=best['attempt'])
        family_wfa=wfa.get('family_summary',{}).get(family)
        if family_wfa:
            note += ('\\n\\n## Validación cronológica independiente (V2.6)\\n\\n'
                     f"- PnL agregado en ventanas test: ${family_wfa['test_net_pnl_usd']:,.2f}\\n"
                     f"- PnL test con costos ×2: ${family_wfa['test_stressed_pnl_usd']:,.2f}\\n"
                     f"- Ventanas rentables: {family_wfa['profitable_folds']} de {len(wfa.get('folds',[]))}\\n"
                     f"- Veredicto: **{family_wfa['evidence']}**\\n\\n"
                     'Los parámetros se seleccionaron solo con cada segmento train; '
                     'el resultado no demuestra rentabilidad futura.\\n')
        else:
            note += ('\\n\\n## Validación walk-forward\\n\\n'
                     '**No disponible:** '+wfa.get('reason','Muestra insuficiente.')+'\\n')
        file.write_text(note,encoding='utf-8')
"""
assert needle3 in s
s=s.replace(needle3,replacement3)
s=s.replace("'Informe general y 3 hipótesis guardados en reports/ para {job_id}.","'Informe general, walk-forward y 3 hipótesis guardados en reports/ para {job_id}.")
(p/'worker.py').write_text(s,encoding='utf-8')

s=(p/'app.py').read_text(encoding='utf-8')
needle="""    with st.expander('Riesgo y ejecución (SUPUESTOS)'):
"""
repl="""    with st.expander('Validación walk-forward (Python; sin consumo API)',expanded=False):
        wfa_folds=st.slider('Ventanas máximas',2,4,3,1)
        wfa_candidates=st.slider('Parámetros candidatos por familia y ventana',2,6,3,1)
        st.caption('Optimiza solo en el pasado de cada ventana y mide el test siguiente. '
                   'Si faltan sesiones, no inventa resultados; el holdout final queda separado.')
    with st.expander('Riesgo y ejecución (SUPUESTOS)'):
"""
assert needle in s
s=s.replace(needle,repl)
needle="""'max_runtime_minutes':max_runtime_minutes,'risk_per_trade_usd':risk_trade,"""
assert needle in s
s=s.replace(needle,"""'max_runtime_minutes':max_runtime_minutes,
         'wfa_max_folds':wfa_folds,'wfa_candidates_per_family':wfa_candidates,
         'risk_per_trade_usd':risk_trade,""")
s=s.replace("'Informe final':{'Relator','Monte Carlo','Validador robustez'},", "'Informe final':{'Relator','Monte Carlo','Validador robustez'},\n    'Validación walk-forward':{'Validador robustez','Optimizador Python'},")
s=s.replace("tabs=st.tabs(['Agentes','Resultados','Historial','Informe'])", "tabs=st.tabs(['Agentes','Resultados','Historial','Informe','Walk-forward'])")
marker="""if chosen:
    live(chosen)
"""
section="""    with tabs[4]:
        r=read_report(job_id)
        if not r:
            st.info('La validación walk-forward aparece al finalizar la misión.')
        else:
            wfa=r.get('walk_forward') or {}
            st.markdown('#### Validación cronológica fuera de muestra')
            st.caption('Parámetros de cada fold elegidos SOLO en train; test posterior separado. '
                       'No se utilizan los resultados del holdout final para elegir parámetros.')
            if not wfa.get('available'):
                st.warning(wfa.get('reason','Walk-forward no disponible.'))
            else:
                st.info('Veredicto científico preliminar: '+str(wfa.get('verdict','N/D')))
                rows=[]
                for family,s in wfa.get('family_summary',{}).items():
                    rows.append({'Laboratorio':{'trend':'A · Tendencia','reversion':'B · Reversión',
                                               'breakout':'C · Académico'}.get(family,family),
                                 'PnL OOS USD':s['test_net_pnl_usd'],
                                 'Costos x2 OOS USD':s['test_stressed_pnl_usd'],
                                 'Trades OOS':s['test_trades'],
                                 'Folds positivos':s['profitable_folds'],
                                 'Aprobados en train':s['training_admitted_folds'],
                                 'Conclusión':s['evidence']})
                st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
                p=wfa.get('portfolio',{})
                x,y,z=st.columns(3)
                x.metric('PnL OOS de cartera, suma de folds',f"${p.get('test_pnl_sum_usd',0):,.2f}")
                y.metric('Costos x2, suma de folds',f"${p.get('test_stress_pnl_sum_usd',0):,.2f}")
                z.metric('Folds con 3 estrategias admitidas',str(p.get('folds_with_all_three_admitted',0)))
                st.caption(wfa.get('warning',''))
                for fold in wfa.get('folds',[]):
                    with st.expander(f"Fold {fold['fold']}: {fold['window']['test_start']} a {fold['window']['test_end']}"):
                        st.write('Ventana:',fold['window'])
                        st.write('Selección en train:',fold['families'])
                        st.write('Cartera evaluada en test:',fold.get('portfolio'))
                st.warning('No es una certificación para usar fondos reales. '
                           'El remuestreo Monte Carlo sigue siendo una prueba distinta; '
                           'ninguno sustituye datos del CFD ni condiciones de retiro completas.')

"""
assert marker in s
s=s.replace(marker,section+marker)
s=s.replace("QUANTUM WAR ROOM V2.5 · SSRN, PDF opcional y búsqueda de lógicas acotadas", "QUANTUM WAR ROOM V2.6 · validación walk-forward y selección temporal")
(p/'app.py').write_text(s,encoding='utf-8')
