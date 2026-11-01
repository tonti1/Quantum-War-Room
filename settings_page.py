"""Página independiente de ajustes. Guardado EXPLÍCITO, sin sobrescritura en cada rerun.

No requiere MT5 ni IA local.
"""
from __future__ import annotations
from pathlib import Path
import streamlit as st
from core import (DATA, DEFAULTS, BASE, COMMUNITY_SOURCE, get_preferences, save_preferences,
                  get_datasets, merge_saved_datasets, save_uploaded_csv,save_uploaded_many,
                  yahoo_auto_source)
from funding_profiles import PROFILES, apply_profile
from research_sources import PAPERS, save_pdf

SOURCE_MODES=['Biblioteca local (persistente)','Yahoo NQ=F — automático','Histórico NQ comunitario 2024–2026']
TF={'Original (no agregar)':0,'M1 — 1 minuto':1,'M5 — 5 minutos':5,
    'M15 — 15 minutos':15,'M30 — 30 minutos':30}
TIMEZONES=['UTC','Etc/GMT-2','Etc/GMT-3','Europe/Athens','Etc/GMT-5',
           'America/New_York','America/Cancun','America/Mexico_City','Europe/London']
MODELS=['gemini-3.5-flash-lite','gemini-3.8-flash','gemini-3.6-flash']


def choose(saved,choices,default=None):
    value=saved if saved in choices else (default if default in choices else choices[0])
    return choices.index(value)


def update(changes):
    save_preferences({**get_preferences(),**changes})
    st.success('Ajustes guardados en ui_preferences.json. Se aplicarán a la próxima misión.')


def current_setup():
    """Prepara la misión desde configuración guardada, nunca desde campos en edición."""
    p=get_preferences();mode=p.get('data_mode',SOURCE_MODES[1]);mode=mode if mode in SOURCE_MODES else SOURCE_MODES[1]
    datasets=get_datasets();selected=p.get('chosen_dataset','')
    if mode==SOURCE_MODES[0]:path=str(DATA/selected) if selected in datasets else None
    elif mode==SOURCE_MODES[2]:path=COMMUNITY_SOURCE
    else:path=yahoo_auto_source(p.get('yahoo_interval','15m'),p.get('yahoo_period','60d'))
    profile=p.get('profile_id','zero');profile=profile if profile in PROFILES else 'zero'
    selected_daily=float(p.get('daily',PROFILES[profile]['daily_loss_pct']))
    if selected_daily not in PROFILES[profile]['daily_loss_choices']:
        selected_daily=PROFILES[profile]['daily_loss_pct']
    pc=apply_profile(profile,balance=float(p.get('balance',100000)),daily_loss_pct=selected_daily)
    c={**DEFAULTS,**pc,'max_attempts':int(p.get('attempts',15)),
       'max_requests':int(p.get('max_requests',3)),
       'python_candidates_per_idea':int(p.get('batch_size',6)),
       'diversify_after_rejections':int(p.get('diversify_after_rejections',2)),
       'multiregime_enabled':bool(p.get('multiregime_enabled',True)),
       'regime_windows':int(p.get('regime_windows',4)),
       'regime_sessions':int(p.get('regime_sessions',18)),
       'risk_opt_enabled':bool(p.get('risk_opt_enabled',True)),
       'full_train_risk_recovery':bool(p.get('full_train_risk_recovery',True)),
       'gemini_min_interval_seconds':float(p.get('gemini_min_interval_seconds',10)),
       'mc_runs':int(p.get('mc_runs',600)),
       'paper_id':p.get('paper_id',list(PAPERS)[0]),
       'paper_pdf_path':p.get('paper_pdf_path',''),
       'research_mode':'fixed' if int(p.get('research_fixed',0)) else 'until_preliminary',
       'max_runtime_minutes':int(p.get('max_runtime_minutes',90)),
       'wfa_max_folds':int(p.get('wfa_folds',3)),
       'wfa_candidates_per_family':int(p.get('wfa_candidates',3)),
       'wfa_scheme':p.get('wfa_scheme','auto'),
       'wfa_train_start_year':int(p.get('wfa_train_start_year',2021)),
       'wfa_train_end_year':int(p.get('wfa_train_end_year',2022)),
       'wfa_test_start_year':int(p.get('wfa_test_start_year',2023)),
       'wfa_year_window':p.get('wfa_year_window','expanding'),
       'wfa_min_sessions_per_year':int(p.get('wfa_min_days',150)),
       'min_profit_factor':float(p.get('min_pf',1.2)),
       'max_drawdown_strategy_pct':float(p.get('max_dd',5.)),
       'data_timeframe_minutes':int(p.get('data_timeframe_minutes',0)),
       'hold_minutes':int(p.get('hold_minutes',40)),
       'risk_per_trade_usd':float(p.get('risk_trade',125)),
       'max_open_risk_usd':float(p.get('shared_risk',400)),
       'execution_mode':p.get('execution_mode','synthetic_bid_ask'),
       'synthetic_reference':p.get('synthetic_reference','last_proxy'),
       'spread_volatility_sensitivity':float(p.get('spread_volatility_sensitivity',.25)),
       'spread_open_multiplier':float(p.get('spread_open_multiplier',1.5)),
       'commission_roundtrip_usd_per_lot':float(p.get('commission_roundtrip_usd_per_lot',0.)),
       'spread_points':float(p.get('spread',2)),
       'slippage_points':float(p.get('slip',.5)),
       'point_value_per_lot':float(p.get('point_value',1.))}
    return {'config':c,'model':p.get('model',MODELS[0]),'path':path,
            'data_mode':mode,'dataset':selected,'profile_label':PROFILES[profile]['label']}


def render_settings():
    st.title('Configuración del laboratorio')
    st.caption('Organiza históricos, Gemini, políticas y validación desde aquí. Los números se confirman con Guardar: no se pisan al escribir.')
    tabs=st.tabs(['Históricos','Investigación','Fondeo y riesgo','Walk-forward','Publicaciones'])
    p=get_preferences()
    with tabs[0]:
        all_ds=get_datasets();keys=list(all_ds)
        st.subheader('Biblioteca de datos')
        if keys:
            st.dataframe([{'Archivo':k,'Nombre':v.get('label'),'Velas':v.get('rows'),
                           'Primero UTC':v.get('first_utc'),'Último UTC':v.get('last_utc'),
                           'Minutos/barra':v.get('median_minutes')}
                           for k,v in all_ds.items()],use_container_width=True,hide_index=True)
        with st.form('dataset_settings'):
            mode=st.radio('Origen',SOURCE_MODES,index=choose(p.get('data_mode'),SOURCE_MODES,SOURCE_MODES[1]))
            dataset=st.selectbox('Dataset',keys,index=choose(p.get('chosen_dataset'),keys) if keys else None,
                                 format_func=lambda x:all_ds[x].get('label',x)) if keys else ''
            ti=st.selectbox('Yahoo intervalo',['5m','15m','30m'],index=choose(p.get('yahoo_interval'),['5m','15m','30m'],'15m'))
            per=st.selectbox('Yahoo histórico',['5d','30d','60d'],index=choose(p.get('yahoo_period'),['5d','30d','60d'],'60d'))
            tf=st.selectbox('Temporalidad',list(TF),index=list(TF.values()).index(int(p.get('data_timeframe_minutes',0)))
                            if int(p.get('data_timeframe_minutes',0)) in TF.values() else 0)
            if st.form_submit_button('Guardar fuente de datos',type='primary'):
                update({'data_mode':mode,'chosen_dataset':dataset,'yahoo_interval':ti,
                        'yahoo_period':per,'data_timeframe_minutes':TF[tf]})
        st.divider()
        if keys:
            if st.button('Analizar cobertura real del dataset elegido'):
                from core import load_data
                from validation_plan import describe_coverage
                name=p.get('chosen_dataset','')
                if name not in keys:name=keys[-1]
                try:
                    stats=describe_coverage(load_data(DATA/name))
                    st.metric('Sesiones operativas detectadas',stats['sessions'])
                    st.json({'Años y sesiones':stats['years'],'Desde':stats['start'],'Hasta':stats['end']})
                    st.caption('La planificación utiliza solo el segmento de desarrollo, después de reservar 20% para holdout. Por eso el número usado por walk-forward puede ser menor.')
                except Exception as exc:st.error(f'No se pudo analizar: {exc}')
        st.subheader('Importar / combinar')
        st.caption('CSV/TSV MT5, Open-High-Low-Close, incluyendo M1. Selecciona la zona horaria real del broker.')
        tz=st.selectbox('Zona horaria original',TIMEZONES,index=choose(p.get('source_timezone'),TIMEZONES,'UTC'))
        files=st.file_uploader('Archivos históricos',type=['csv','txt','tsv'],accept_multiple_files=True)
        if st.button('Importar a biblioteca',disabled=not files):
            try:
                if len(files)==1:path,data=save_uploaded_csv(files[0].getvalue(),tz,files[0].name)
                else:path,data=save_uploaded_many([(f.name,f.getvalue()) for f in files],tz)
                update({'data_mode':SOURCE_MODES[0],'chosen_dataset':path.name,'source_timezone':tz})
                st.success(f'Importadas {len(data):,} barras.');st.rerun()
            except Exception as e:st.error(str(e))
        to_merge=st.multiselect('Combinar archivos existentes',keys,format_func=lambda k:all_ds[k].get('label',k))
        if st.button('Consolidar seleccionados',disabled=len(to_merge)<2):
            try:
                path,data=merge_saved_datasets(to_merge)
                update({'data_mode':SOURCE_MODES[0],'chosen_dataset':path.name});st.rerun()
            except Exception as e:st.error(str(e))
        st.caption('No mezcles contratos sin comprobar rollovers, precios ni husos horarios. Una gran cantidad de barras no equivale a años de sesiones.')
    with tabs[1]:
        with st.form('research_settings'):
            model=st.selectbox('Modelo Gemini',MODELS,index=choose(p.get('model'),MODELS))
            fixed=st.radio('Finalización', ['Hasta candidato preliminar','Número fijo de intentos'],
                            index=int(p.get('research_fixed',0)))
            l,r=st.columns(2)
            with l:
                attempts=st.number_input('Máximo intentos',1,500,int(p.get('attempts',15)),step=1)
                requests=st.number_input('Máximo llamadas Gemini',1,500,int(p.get('max_requests',3)),step=1)
                batch=st.number_input('Variantes Python/propuesta',2,20,int(p.get('batch_size',6)),step=1)
                diversify=st.number_input('Rechazos TRAIN para variar la hipótesis',2,20,int(p.get('diversify_after_rejections',2)),step=1)
            with r:
                runtime=st.number_input('Duración máxima (min)',5,480,int(p.get('max_runtime_minutes',90)),step=5)
                mc=st.number_input('Simulaciones Monte Carlo',100,10000,int(p.get('mc_runs',600)),step=100)
                gem_interval=st.number_input('Segundos mínimos entre Gemini',1,120,int(p.get('gemini_min_interval_seconds',10)),step=1)
            st.markdown('#### V3.2 · Investigación multirrégimen')
            multiregime=st.checkbox('Ventanas predeterminadas de varios regímenes (solo TRAIN)',value=bool(p.get('multiregime_enabled',True)))
            risk_opt=st.checkbox('Optimizar riesgo por laboratorio en Python (sin Gemini)',value=bool(p.get('risk_opt_enabled',True)))
            risk_full=st.checkbox('Rescatar riesgo tras brecha en TRAIN completo (solo si hay ventaja preliminar)',value=bool(p.get('full_train_risk_recovery',True)))
            cc1,cc2=st.columns(2)
            with cc1:
                regime_windows=st.number_input('Número de ventanas TRAIN',3,6,int(p.get('regime_windows',4)),step=1)
            with cc2:
                regime_sessions=st.number_input('Sesiones por ventana',10,35,int(p.get('regime_sessions',18)),step=1)
            st.caption('Las llamadas no se emiten si no se necesitan. API sin modelo local. El modo automático nunca promete hallar rentabilidad.')
            if st.form_submit_button('Guardar investigación',type='primary'):
                update({'model':model,'research_fixed':int(fixed=='Número fijo de intentos'),
                        'attempts':attempts,'max_requests':requests,'batch_size':batch,
                        'diversify_after_rejections':diversify,
                        'max_runtime_minutes':runtime,'mc_runs':mc,
                        'gemini_min_interval_seconds':gem_interval,
                        'multiregime_enabled':multiregime,'risk_opt_enabled':risk_opt,
                        'full_train_risk_recovery':risk_full,
                        'regime_windows':regime_windows,'regime_sessions':regime_sessions})
    with tabs[2]:
        with st.form('risk_settings'):
            prof=st.selectbox('Programa de fondeo',list(PROFILES),format_func=lambda k:PROFILES[k]['label'],
                              index=choose(p.get('profile_id'),list(PROFILES),'zero'))
            balance=st.number_input('Capital simulado',1000.,10000000.,float(p.get('balance',100000.)),10000.)
            dailyopts=list(PROFILES[prof]['daily_loss_choices'])
            day=st.selectbox('Límite diario según contrato',dailyopts,index=choose(float(p.get('daily',dailyopts[0])),dailyopts))
            l,r=st.columns(2)
            with l:
                risk=st.number_input('Riesgo USD/operación',10.,2000.,float(p.get('risk_trade',125.)),25.)
                shared=st.number_input('Máx. riesgo simultáneo USD',20.,5000.,float(p.get('shared_risk',400.)),50.)
                spread=st.number_input('Spread supuesto puntos',0.,200.,float(p.get('spread',2.)),.5)
            with r:
                slip=st.number_input('Slippage puntos por lado',0.,100.,float(p.get('slip',.5)),.25)
                point=st.number_input('USD/punto/lote supuesto',.01,1000.,float(p.get('point_value',1.)),.5)
                hold=st.number_input('Duración máxima trade (min)',1,480,int(p.get('hold_minutes',40)),5)
            st.markdown('#### Ejecución sintética Bid/Ask (V3.5)')
            exec_mode=st.selectbox('Modelo de ejecución', ['synthetic_bid_ask','legacy_cost'],
                index=choose(p.get('execution_mode','synthetic_bid_ask'),['synthetic_bid_ask','legacy_cost']),
                format_func=lambda x:'Bid/Ask sintético (nuevo)' if x=='synthetic_bid_ask' else 'Costos legacy (comparar anteriores)')
            price_ref=st.selectbox('Interpretación de OHLC históricos',['last_proxy','mid'],
                index=choose(p.get('synthetic_reference','last_proxy'),['last_proxy','mid']),
                format_func=lambda x:'Última transacción/proxy conservador' if x=='last_proxy' else 'Punto medio hipotético')
            left,right=st.columns(2)
            with left:
                vol_spread=st.number_input('Sensibilidad del spread a volatilidad',0.,3.,float(p.get('spread_volatility_sensitivity',.25)),.05)
                open_spread=st.number_input('Multiplicador de spread cerca de 09:30 NY',1.,5.,float(p.get('spread_open_multiplier',1.5)),.25)
            with right:
                commission=st.number_input('Comisión vuelta completa USD/lote',0.,100.,float(p.get('commission_roundtrip_usd_per_lot',0.)),.5)
            st.caption('Bid/Ask y slippage estimados, no ticks ni spreads del broker. Mismo modelo en TRAIN/OOS. Spread integrado a precio ejecutable: NO se resta otra vez.')
            st.caption('Los costos, símbolos y reglas de fondeo son supuestos hasta contrastarlos con la cuenta contratada.')
            if st.form_submit_button('Guardar riesgo y programa',type='primary'):
                update({'profile_id':prof,'balance':balance,'daily':day,'risk_trade':risk,
                        'shared_risk':shared,'spread':spread,'slip':slip,'point_value':point,'hold_minutes':hold,
                        'execution_mode':exec_mode,'synthetic_reference':price_ref,
                        'spread_volatility_sensitivity':vol_spread,'spread_open_multiplier':open_spread,
                        'commission_roundtrip_usd_per_lot':commission})
        st.link_button('Reglas oficiales',PROFILES[prof]['source'])
    with tabs[3]:
        with st.form('walkforward_settings'):
            mode=st.radio('Ventanas temporales',['auto','sessions','annual'],index=choose(p.get('wfa_scheme'),['auto','sessions','annual'],'auto'),
                          format_func=lambda x:{'auto':'Automático por cobertura','sessions':'Por sesiones (manual)','annual':'Por años (manual)'}[x])
            st.caption('Automático revisa SOLO fechas y sesiones de desarrollo; nunca optimiza usando holdout.')
            l,r=st.columns(2)
            with l:
                train_start=st.number_input('Primer año train',2000,2100,int(p.get('wfa_train_start_year',2021)),1)
                train_end=st.number_input('Último año inicial train',2000,2100,int(p.get('wfa_train_end_year',2022)),1)
                test_start=st.number_input('Primer año test',2000,2100,int(p.get('wfa_test_start_year',2023)),1)
                window=st.selectbox('Ventana anual',['expanding','rolling'],index=choose(p.get('wfa_year_window'),['expanding','rolling']))
            with r:
                minimum=st.number_input('Mínimo sesiones/año',100,240,int(p.get('wfa_min_days',150)),10)
                folds=st.number_input('Máximo ventanas',1,6,int(p.get('wfa_folds',3)),1)
                cand=st.number_input('Candidatos/familia/ventana',2,8,int(p.get('wfa_candidates',3)),1)
                pf=st.number_input('Profit factor neto mínimo',1.,5.,float(p.get('min_pf',1.2)),.05,format='%.2f')
                dd=st.number_input('Drawdown máximo por estrategia (%)',.5,30.,float(p.get('max_dd',5.)),.5)
            if st.form_submit_button('Guardar validación',type='primary'):
                if mode=='annual' and (train_end+1!=test_start or train_start>train_end):
                    st.error('Primer test anual debe seguir inmediatamente al entrenamiento.')
                else:
                    update({'wfa_scheme':mode,'wfa_train_start_year':train_start,
                      'wfa_train_end_year':train_end,'wfa_test_start_year':test_start,
                      'wfa_year_window':window,'wfa_min_days':minimum,'wfa_folds':folds,
                      'wfa_candidates':cand,'min_pf':pf,'max_dd':dd})
    with tabs[4]:
        st.subheader('Laboratorio académico')
        with st.form('paper_settings'):
            paper=st.selectbox('Referencia SSRN',list(PAPERS),format_func=lambda k:PAPERS[k]['title'],
                               index=choose(p.get('paper_id'),list(PAPERS)))
            if st.form_submit_button('Guardar referencia',type='primary'):update({'paper_id':paper})
        st.markdown(PAPERS[paper]['abstract']);st.link_button('Consultar referencia',PAPERS[paper]['url'])
        upload=st.file_uploader('PDF completo (opcional)',type=['pdf'])
        if st.button('Guardar PDF de investigación',disabled=upload is None):
            try:
                path=save_pdf(upload.getvalue(),BASE/'data')
                update({'paper_pdf_path':str(path)})
            except Exception as exc:st.error(str(exc))
        st.caption('Un resumen SSRN no es un PDF completo. Se informa el alcance real de la extracción.')
