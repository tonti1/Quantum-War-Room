"""Interfaz para el supervisor autónomo; evita recargar formularios en cada rerun."""
from __future__ import annotations
import json
import time
import subprocess
import sys
from pathlib import Path
from core import get_job
import streamlit as st
from core import BASE
from settings_page import current_setup
from autonomous_campaign import (new_campaign,all_campaigns,get,events,evidence,portfolios,
                                  preselected_candidates,holdout_result,change,request_stop)


from campaign_launch import launch_campaign


def render_campaign_page():
    st.title('Investigación autónoma persistente')
    st.caption('Una campaña encadena misiones con checkpoints. No opera dinero ni garantiza hallar rentabilidad.')
    setup=current_setup()
    path=setup['path']
    st.info('Gemini: hasta 7 reservas por 30 s y 14 por 60 s (ventanas móviles, compartidas). '
            'La cuota diaria local se calcula con la medianoche del Pacífico; la cuota efectiva del proveedor puede ser menor.')
    with st.expander('Crear campaña supervisada',expanded=not bool(all_campaigns())):
        mathematical=st.checkbox('Descubridor matemático V4 (DSL auditado)',value=False)
        scientific=st.checkbox('V4.1: contrato científico e incertidumbre',value=False,disabled=not mathematical)
        statistical=st.checkbox('Data Auditor + Statistical Validator antes del backtest',value=False,disabled=not mathematical or not scientific)
        statistical_settings=st.text_area('Protocolo estadístico JSON (campaña nueva)',value='{"data_audit":{"frequency":"1min"},"horizons":[1,5,15],"criteria":{}}',disabled=not statistical)
        verified_sources=st.checkbox('V4.2: fuentes revisadas y diversidad forward',value=False,disabled=not scientific or not mathematical)
        source_ids=[]
        laboratories=False
        nested=False
        if verified_sources and scientific and mathematical:
            from paper_evidence_page import render
            source_ids=render()
            laboratories=st.checkbox('Laboratorios A/B/C: memorias TRAIN separadas',value=False)
            nested=st.checkbox('V4.3: walk-forward anidado dentro de TRAIN',value=False)
        hypothesis_budget=st.number_input('Hipótesis máximas del protocolo V4.1',min_value=1,max_value=1000,value=20,disabled=not scientific)
        scientific_dd=st.number_input('Drawdown máximo por estrategia V4.1 (%)',min_value=0.1,max_value=20.,value=4.,disabled=not scientific)
        with st.form('campaign_create'):
            st.write('Dataset:',Path(path).name if path else 'Sin archivo local seleccionado')
            st.write('Modelo Gemini:',setup['model'])
            c1,c2=st.columns(2)
            with c1:
                max_cycles=st.number_input('Máximo de ciclos de investigación',min_value=1,max_value=50000,value=250,step=10)
                batch=st.number_input('Intentos totales por ciclo (Gemini + Python)',min_value=1,max_value=12,value=4,step=1)
            with c2:
                max_minutes=st.number_input('Duración máxima antes de checkpoint (min)',min_value=5,max_value=1440,value=240,step=30)
                daily=st.number_input('Reservas Gemini por día (techo local)',min_value=1,max_value=450,value=100,step=10)
            c3,c4=st.columns(2)
            with c3:
                gemini_per_cycle=st.number_input('Máximo Gemini por ciclo',min_value=1,max_value=12,
                    value=min(int(batch),max(1,int(setup['config'].get('max_requests',3)))),step=1)
            with c4:
                variants=st.number_input('Intentos Python por propuesta Gemini (motor clásico)',min_value=1,max_value=12,value=2,step=1,disabled=mathematical)
            st.caption('Son límites, no llamadas obligatorias. Para 6 propuestas Gemini se necesitan al menos 6 intentos en el ciclo y variantes/propuesta = 1.')
            seed=st.number_input('Semilla reproducible',value=42,step=1)
            st.caption('V4: seis variantes Python por hipótesis, TRAIN separado y dos ventanas forward con parámetros congelados. Holdout final sellado.')
            submit=st.form_submit_button('Crear e iniciar campaña',type='primary')
        if submit:
            if not path or not Path(path).is_file():
                st.error('Usa Configuración → Históricos → Biblioteca local y selecciona un CSV ya importado.')
            else:
                try:
                    campaign_cfg={**setup['config'],'v4_pipeline':mathematical,
                                  'mathematical_discovery_v4':mathematical}
                    if mathematical and scientific:
                        if statistical:
                            settings=json.loads(statistical_settings)
                            if set(settings)-{'data_audit','horizons','criteria'}:raise ValueError('Configuración estadística desconocida')
                            campaign_cfg.update(statistical_validation=True,data_audit=settings.get('data_audit',{}),
                                                statistical_horizons=settings.get('horizons',[1,5,15]),statistical_criteria=settings.get('criteria',{}))
                        campaign_cfg.update(scientific_v41=True,scientific_max_hypotheses=int(hypothesis_budget),
                                            max_drawdown_strategy_pct=float(scientific_dd))
                        if verified_sources:campaign_cfg.update(scientific_v42=True,scientific_source_ids=source_ids,independence_max_abs_correlation=.6)
                        if nested:campaign_cfg['nested_walkforward']=True
                        if laboratories:
                            if not source_ids:raise ValueError('El laboratorio C requiere una fuente revisada seleccionada')
                            campaign_cfg['scientific_labs']=True
                    cid=new_campaign(path,campaign_cfg,setup['model'],max_cycles=max_cycles,
                                     max_requests=daily,batch_attempts=batch,runtime_minutes=max_minutes,seed=seed,
                                     gemini_per_cycle=gemini_per_cycle,python_variants_per_idea=variants)
                    launch_campaign(cid)
                    st.session_state['active_campaign_id']=cid
                    st.rerun()
                except Exception as exc:st.error(str(exc))
    campaigns=all_campaigns()
    if not campaigns:
        st.caption('Todavía no hay campañas autónomas. Las misiones anteriores siguen en Centro de comando.')
        return
    ids=[c['id'] for c in campaigns]
    initial=st.session_state.get('active_campaign_id',ids[0])
    if initial not in ids:initial=ids[0]
    selected=st.selectbox('Campaña',ids,index=ids.index(initial),
                          format_func=lambda x:x+' · '+next(c['status'] for c in campaigns if c['id']==x))
    st.session_state['active_campaign_id']=selected
    _render_campaign_monitor(selected)


@st.fragment(run_every='5s')
def _render_campaign_monitor(selected):
    c=get(selected);config=json.loads(c['settings_json']);qualified=preselected_candidates(selected)
    mathematical=bool(json.loads(c['base_config']).get('v4_pipeline'))
    running=c['status'] in ('EN_COLA','INVESTIGANDO','EVALUANDO_CARTERA','ESPERANDO_CUOTA')
    from lab_runtime import is_running
    alive=is_running('campaign',selected)
    if c['status']=='EN_COLA' and (time.time()-float(c['updated']))>10:
        if c.get('pid'):
            try:
                import psutil
                alive=psutil.pid_exists(int(c['pid']))
            except ImportError:pass
        if alive is False:
            st.error('El supervisor terminó antes de iniciar. Revisa logs/'+selected+'.log y pulsa Reanudar.')
        else:
            st.warning('La campaña sigue EN_COLA. Revisa el registro del supervisor para detectar errores de arranque.')
    duration=time.time()-float(c['started_at'] or c['created'])
    h=int(duration//3600);m=int(duration%3600//60);sec=int(duration%60)
    active_job = get_job(c['current_job_id']) if c['current_job_id'] else None
    real_phase=(active_job.get('stage','') if active_job and active_job['status'] in ('EJECUTANDO','EN_COLA') else (c.get('phase') or 'Pendiente'))
    st.caption(f'Tiempo desde creación de campaña: {h:02}:{m:02}:{sec:02} · Fase: {real_phase} · PID: {c.get("pid") or "—"}')
    if active_job:
        job_elapsed=max(0,time.time()-float(active_job['created']))
        st.caption(f'Tiempo desde inicio de misión: {int(job_elapsed//3600):02}:{int(job_elapsed%3600//60):02}:{int(job_elapsed%60):02} (incluye esperas)')
        st.caption(f'Misión {active_job["id"]}: {active_job["status"]} · Gemini contabilizadas: {active_job["requests"]} · Intentos: {active_job["attempts"]}/{active_job["max_attempts"]}')
    st.caption('Límite configurado de Gemini por ciclo: '+str(config.get('gemini_per_cycle','—'))+
               ' · Variantes Python/propuesta: '+str(config.get('python_variants_per_idea','—')))
    st.caption('Actualización automática cada 5 s. Los límites son máximos; si no hace falta otra hipótesis no se generan solicitudes artificiales.')
    if mathematical:
        render_math_monitor(selected)
        if json.loads(c['base_config']).get('scientific_v42'):
            from strategy_independence import campaign_report
            st.write('V4.2: diversidad forward, sin autorización para abrir holdout')
            st.json(campaign_report(selected))
    a,b,d,e=st.columns(4)
    a.metric('Estado',c['status']);b.metric('Ciclos ejecutados',f"{c['cycles']}/{config['max_cycles']}")
    if mathematical:
        from v4_lifecycle import monitor
        d.metric('Hipótesis con forward favorable',sum(r['state']=='OOS_FAVORABLE_NO_CERTIFICADA' for r in monitor(selected)['events']))
    else:d.metric('Familias favorables en desarrollo',f'{len(qualified)}/3')
    e.metric('Carteras investigadas',c['portfolio_runs'])
    one_shot=holdout_result(selected)
    if one_shot:
        st.warning('Holdout final abierto UNA SOLA VEZ: '+one_shot['verdict']+'. Para confirmar nuevas candidatas necesitarás datos posteriores independientes.')
    else:
        st.caption('Holdout final: sellado. TRAIN no autoriza apertura ni combinación de cartera.')
    st.caption('V4 mantiene dos ventanas forward fuera de TRAIN; su uso repetido es exploratorio. No selecciona cartera automáticamente.' if mathematical else
               'La evaluación de campaña reutiliza datos de selección: es replay TRAIN, no WFA independiente. '
               'Las etiquetas WFA históricas también corresponden a desarrollo. El holdout se sella entre misiones y campañas.')
    b1,b2,b3=st.columns(3)
    with b1:
        if st.button('⏸ Pausar campaña',disabled=c['status'] not in ('EN_COLA','INVESTIGANDO','EVALUANDO_CARTERA','ESPERANDO_CUOTA')):
            request_stop(selected);st.rerun()
    with b2:
        if st.button('▶ Reanudar campaña',disabled=alive or c['status']=='CANCELADA' or int(c['stop_requested'])==2):
            launch_campaign(selected);st.rerun()
    with b3:
        if st.button('■ Cancelar campaña',disabled=c['status']=='CANCELADA'):
            request_stop(selected,cancel=True);st.rerun()
    st.write('Última misión:',c['current_job_id'] or '—')
    if c['error']:st.warning(c['error'])
    with st.expander('Diagnóstico de arranque / log del supervisor'):
        logfile=BASE/'logs'/f'{selected}.log'
        if logfile.is_file():
            st.code(logfile.read_text(encoding='utf-8',errors='replace')[-4500:],language='text')
        else:st.caption('Sin log todavía. Si EN_COLA continúa y no hay log, revisa los permisos de Windows.')
    if mathematical:
        st.caption('Strategy Vault conserva cada candidata y su veredicto; consulta los identificadores VAULT en el monitor. Tras reiniciar Windows, pulsa Reanudar.')
        with st.expander('Bitácora del supervisor'):
            for entry in events(selected,limit=120):st.caption(f"{entry['kind']} · {entry['detail']}")
        return
    qualified_rows=[{'Familia':family,'Versión':row['candidate_key'],
                     'Resultado':'Replay TRAIN favorable, no OOS',
                     'PnL OOS acumulado (exploratorio)':round(row['score'],2)}
                    for family,row in qualified.items()]
    tabs=st.tabs(['Candidatas','Carteras simuladas','Bitácora del supervisor'])
    with tabs[0]:
        if qualified_rows:st.dataframe(qualified_rows,hide_index=True,use_container_width=True)
        else:st.info('Aún no existen candidatas con WFA preliminar favorable.')
        with st.expander('Todas las hipótesis examinadas'):
            rows=evidence(selected)
            st.dataframe([{'Familia':x['family'],'Versión':x['candidate_key'],
                           'Estado':x['status'],'Score OOS (solo diagnóstico)':x['score']}
                          for x in rows],hide_index=True,use_container_width=True)
    with tabs[1]:
        rows=portfolios(selected)
        if rows:
            st.dataframe([{'Fecha UNIX':x['evaluated_at'],'Resultado':x['outcome'],
                           'Familias':x['candidate_ids_json']} for x in rows],
                         hide_index=True,use_container_width=True)
            st.json(json.loads(rows[0]['metrics_json']))
        else:st.info('El simulador de cartera se activa al reunir tres familias distintas con WFA preliminar favorable.')
    with tabs[2]:
        for entry in events(selected,limit=120):
            st.caption(f"{entry['kind']} · {entry['detail']}")
    st.caption('Se ejecuta en tu PC, solo mientras el proceso supervisor está activo. '
               'Al cerrar/reiniciar Windows, usa Reanudar; SQLite conserva los checkpoints.')


def render_math_monitor(cid):
    from v4_lifecycle import monitor
    summary=monitor(cid)
    st.subheader('Descubrimiento matemático V4')
    a,b,c=st.columns(3)
    a.metric('Hipótesis únicas (fórmulas)',summary['unique_hypotheses'])
    b.metric('Fórmulas rechazadas',summary['rejected_formulas'])
    c.metric('Variantes Python completadas',summary['variants'])
    with st.expander('Contratos científicos: hipótesis, fórmula y fuentes examinadas'):
        for record in summary.get('scientific',[]):
            st.write(record['mission']+' · '+record['hypothesis_id'])
            st.json(record)
    st.caption('Fase y tiempo de misión arriba; el tiempo transcurrido incluye pausas. Forward exploratorio no equivale a holdout final ni rentabilidad garantizada.')
    st.dataframe([{'Misión':r['mission'],'Hipótesis':r['attempt'],'Estado':r['state'],
                   'Motivo / evidencia':json.dumps(r['detail'],ensure_ascii=False)}
                  for r in summary['events']],hide_index=True,use_container_width=True)
