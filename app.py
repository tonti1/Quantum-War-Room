"""Dashboard Streamlit para Quantum War Room (sin MT5, sin modelos locales)."""
from __future__ import annotations
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from funding_profiles import PROFILES, apply_profile
from settings_page import render_settings, current_setup
from research_memory import memory_brief
from core import get_backtest_counters
from worker import choose_final_attempt
from research_registry import get_data_snapshot, get_test_executions, get_candidates, get_comparisons
from research_sources import PAPERS, save_pdf
from core import (BASE, REPORTS, ROLES, DEFAULTS, get_events, get_job,
                  get_jobs, get_trials, get_stage_history, initialize, new_job, update_job,
                  save_uploaded_csv, save_uploaded_many, yahoo_auto_source, COMMUNITY_SOURCE,
                  get_preferences, save_preferences, get_datasets, merge_saved_datasets, DATA)

initialize()
PREFS=get_preferences()

def saved(name,default):
    return PREFS.get(name,default)

st.set_page_config(page_title='Quantum War Room | Research Lab',layout='wide',page_icon='◈')
st.markdown('''<style>
.stApp { background: radial-gradient(ellipse at 10% 0%, #281846 0%, #100b20 53%, #0c0818 100%);color:#f4efff;}
[data-testid="stSidebar"] {background:#161028;border-right:1px solid #392b54;}
[data-testid="stHeader"] {background:rgba(16,11,32,.4);}
div[data-testid="stMetric"] {background: #201534; border:1px solid #47345f; border-radius:12px;padding:16px;}
[data-testid="stMetricLabel"] {color:#a9a0c8;}
[data-testid="stMetricValue"] {color:#f6f2ff;}
.stButton button[kind="primary"] {background:linear-gradient(90deg,#f22b92,#8c52df);border:0;color:#fff;}
div[data-testid="stVerticalBlockBorderWrapper"] {border-color:#423257 !important;border-radius:12px;}
.stTabs [data-baseweb="tab"] {color:#bdb4d8;}
.small-muted {color:#a79bc7;font-size:12px;}
.title-label{letter-spacing:2.5px;color:#ff4aaf;font-weight:700;font-size:11px;}
.hero-title{font-weight:800;font-size:30px;letter-spacing:-.8px;color:#f5eeff;margin:5px 0 0;}
.hero-sub{color:#a99cbf;margin:0 0 18px;}
.stPlotlyChart { max-width: 940px; margin-left: auto; margin-right: auto; }
[data-testid='stAppDeployButton'] {display:none;}
</style>''',unsafe_allow_html=True)


def launch(job_id):
    update_job(job_id,status='EN_COLA',stop_requested=0,error='')
    logdir=BASE/'logs'
    logdir.mkdir(exist_ok=True)
    f=open(logdir/f'{job_id}.log','ab',buffering=0)
    try:
        flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
        p=subprocess.Popen([sys.executable,str(BASE/'worker.py'),job_id],
                           cwd=str(BASE),stdout=f,stderr=subprocess.STDOUT,
                           creationflags=flags)
    finally:
        f.close()
    # The child owns status after Popen; never overwrite EJECUTANDO/COMPLETADO.
    update_job(job_id,pid=p.pid)


def fmt_duration(seconds):
    s=max(0,int(seconds))
    return f'{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}'


def read_report(job_id):
    path=REPORTS/f'{job_id}_resultado.json'
    try:
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None
    except (OSError,ValueError):
        return None

# Navegación independiente: evita reconstruir ~40 inputs en cada refresco del monitor.
with st.sidebar:
    st.markdown('### ◈ QUANTUM CONTROL')
    page=st.radio('Navegación',['Centro de comando','Configuración','Memoria y bitácoras','Strategy Vault','Investigación autónoma','Data Auditor','Statistical Validator'],
                  label_visibility='collapsed',key='qwr_page')
    if page=='Centro de comando':
        saved_setup=current_setup()
        st.caption('Fuente: '+saved_setup['data_mode'])
        st.caption('Perfil: '+saved_setup['profile_label'])
        st.caption('Modelo: '+saved_setup['model'])
        st.info('Los cambios de parámetros se hacen en Configuración y se aplican a nuevas misiones.')
    st.caption('Investigación cuantitativa · No ejecuta operaciones reales')

if page in ('Data Auditor','Statistical Validator'):
    from science_page import render
    render(page)
    st.stop()
if page=='Investigación autónoma':
    from campaign_page import render_campaign_page
    render_campaign_page()
    st.stop()
if page=='Configuración':
    render_settings()
    st.stop()
if page=='Strategy Vault':
    from vault_page import render_vault
    render_vault()
    st.stop()
if page=='Memoria y bitácoras':
    st.title('Memoria e historial de investigación')
    st.caption('SQLite conserva intentos y eventos; Gemini recibe resúmenes de DESARROLLO anteriores, no resultados del holdout como objetivos para optimizar.')
    counters=get_backtest_counters()
    st.metric('Backtests ejecutados desde V2.8', f"{counters['total']:,}")
    st.markdown('### Memoria compartida para próximas misiones')
    st.json(memory_brief('',max_jobs=12))
    st.markdown('### Misiones guardadas')
    st.dataframe(pd.DataFrame([{'Misión':x['id'],'Estado':x['status'],'Intentos':x['attempts'],
                               'Solicitudes API':x['requests']} for x in get_jobs(limit=60)]),
                 use_container_width=True,hide_index=True)
    st.caption('La bitácora Markdown de una misión se exporta a Obsidian al cerrar el reporte. Las respuestas originales de Gemini no están registradas como conversaciones textuales.')
    st.stop()

setup=current_setup()
model=setup['model'];cfg=setup['config'];selected_data_path=setup['path']
data_mode=setup['data_mode']

st.markdown('<div class="title-label">QUANTUM WAR ROOM // 2026</div>', unsafe_allow_html=True)
st.markdown('<div class="hero-title">Centro de investigación cuantitativa</div>',unsafe_allow_html=True)
st.markdown('<div class="hero-sub">Gemini API · 3 laboratorios · 1 cuenta compartida · validación walk-forward</div>',unsafe_allow_html=True)
st.info('MODO INVESTIGACIÓN · No ejecuta órdenes ni usa MT5. Las probabilidades y backtests son exploratorios.')

counts=get_backtest_counters()
st.markdown('<div class="small-muted">TELEMETRÍA ACUMULADA · DESDE V2.8</div>',unsafe_allow_html=True)
cc1,cc2,cc3,cc4=st.columns(4)
cc1.metric('Backtests ejecutados', f"{counts['total']:,}")
cc2.metric('Misiones registradas (hasta 60)', str(len(get_jobs(limit=60))))
cc3.metric('Históricos guardados',str(len(get_datasets())))
cc4.metric('Modo de validación',cfg.get('wfa_scheme','auto').upper())
controls, selection = st.columns([1.1,1],gap='large')
with controls:
    if st.button('▶ INICIAR NUEVA MISIÓN',type='primary',use_container_width=True):
        path=selected_data_path
        if not path or (data_mode=='Biblioteca local (persistente)' and not Path(path).is_file()):
            st.error('Selecciona un histórico en Configuración → Históricos.')
        elif cfg.get('wfa_scheme')=='annual' and (cfg['wfa_test_start_year']!=cfg['wfa_train_end_year']+1 or cfg['wfa_train_start_year']>cfg['wfa_train_end_year']):
            st.error('Corrige la ventana anual en Configuración → Walk-forward.')
        elif not (BASE/'.env').exists():
            st.error('Primero crea .env desde .env.example con una clave NUEVA de Gemini.')
        else:
            job_id=new_job(path,cfg,model)
            try:
                launch(job_id)
                st.session_state['selected_job']=job_id
                st.rerun()
            except Exception as exc:
                update_job(job_id,status='ERROR',error=str(exc))
                st.error(f'No se pudo lanzar worker: {exc}')
with selection:
    jobs=get_jobs()
    if jobs:
        identifiers=[x['id'] for x in jobs]
        default=st.session_state.get('selected_job',identifiers[0])
        if default not in identifiers:default=identifiers[0]
        chosen=st.selectbox('Misión para monitorear',identifiers,index=identifiers.index(default),
                           format_func=lambda v: f'{v} · '+next(j['status'] for j in jobs if j['id']==v))
        st.session_state['selected_job']=chosen
    else:
        chosen=None
        st.caption('No hay misiones. Carga un dataset y comienza.')

STAGES={
    'Esperando cuota Gemini':{'Director'},
    'Hipótesis Gemini':{'Investigador','Estratega Tendencial','Estratega Reversión','Investigador SSRN'},
    'Optimización Python':{'Optimizador Python','Investigador SSRN'},
    'Auditoría y backtest':{'Auditor lógico','Backtester'},
    'Validación de cartera':{'Backtester','Validador robustez','Monte Carlo','Gestor de cartera','Auditor FundingPips'},
    'Guardando aprendizaje':{'Director'},
    'Informe final':{'Relator','Monte Carlo','Validador robustez'},
    'Validación walk-forward':{'Validador walk-forward','Optimizador Python'},
    'Validando datos':{'Curador de datos'},
    'Descargando Yahoo':{'Curador de datos'},
}

def render_monte_carlo(mc, cfg):
    if not mc or not mc.get('available'):
        st.info('Monte Carlo no disponible: '+str((mc or {}).get('reason','Sin serie diaria suficiente. Si se alcanzó brecha de fondeo pronto, el backtest pudo terminar antes de reunir 12 sesiones.')))
        return
    zero=mc.get('profile')=='zero' or cfg.get('funding_profile','flex')=='zero'
    if zero:
        a,b,c,d=st.columns(4)
        a.metric('Supervivencia proxy / horizonte',f"{mc.get('survival_pct',0):.1f}%")
        b.metric('Brecha estimada / horizonte',f"{mc.get('breach_pct',0):.1f}%")
        c.metric('Filtros parciales de retiro',f"{mc.get('partial_eligibility_pct',0):.1f}%")
        d.metric('Primer retiro real', 'No calculable')
        st.caption('Zero no tiene evaluación: supervivencia + incumplimiento = 100% en el horizonte simulado. Filtros parciales no equivalen a posibilidad de cobro.')
    else:
        m=mc.get('master_proxy',{})
        a,b,c,d=st.columns(4)
        a.metric('Pase fase 1 (proxy)' if cfg.get('funding_profile')=='standard' else 'Pase evaluación (proxy)',f"{mc.get('pass_pct',0):.1f}%")
        b.metric('Incumplimiento',f"{mc.get('breach_pct',0):.1f}%")
        conditional=m.get('conditional_master_1pct_after_10_sessions_pct')
        if cfg.get('funding_profile')=='standard':
            c.metric('Fase 2','No simulada')
            d.metric('Probabilidad total','No calculada')
        else:
            c.metric('Master parcial',f'{conditional:.1f}%' if conditional is not None else 'Sin muestra')
            d.metric('Evaluación + proxy Master',f"{m.get('joint_evaluation_and_master_proxy_pct',0):.1f}%")
    st.caption(f"{mc.get('runs',0):,} remuestreos · {mc.get('horizon_days',0)} sesiones simuladas · "
               f"bloques de {mc.get('block_days',0)} · IC muestreo 95% {mc.get('mc_sampling_interval_95_pct','N/D')}")
    outer_left, chart_area, outer_right = st.columns([1, 5, 1])
    with chart_area:
        left,right=st.columns([1,1],gap='small')
    paths=mc.get('sample_paths') or []
    with left:
        if paths:
            fig=go.Figure()
            sequences=[]
            for path in paths[:40]:
                vals=path.get('capital',[])
                if not vals: continue
                sequences.append(vals)
                fig.add_trace(go.Scatter(x=list(range(len(vals))),y=vals,mode='lines',
                    line=dict(color='rgba(40,220,255,.21)',width=1),showlegend=False,
                    hovertemplate='Sesión %{x}<br>Capital $%{y:,.0f}<extra></extra>'))
            if sequences:
                median=pd.DataFrame(sequences).median(axis=0,skipna=True)
                fig.add_trace(go.Scatter(x=list(median.index),y=median.to_list(),mode='lines',
                    line=dict(color='#00F0FF',width=3),name='Mediana',
                    hovertemplate='Sesión %{x}<br>Mediana $%{y:,.0f}<extra></extra>'))
            initial=float(cfg['initial_balance'])
            if zero:
                fig.add_hline(y=initial*.95,line_dash='dot',line_color='#f05e87',
                    annotation_text='Suelo inicial (se mueve)')
                fig.add_hline(y=initial*1.05,line_dash='dot',line_color='#41d4a2',
                    annotation_text='Bloqueo del trailing')
            else:
                fig.add_hline(y=initial*(1+float(cfg['target_pct'])/100),line_dash='dot',
                    line_color='#41d4a2',annotation_text='Objetivo')
                fig.add_hline(y=initial*(1-float(cfg['max_loss_pct'])/100),line_dash='dot',
                    line_color='#f05e87',annotation_text='Límite')
            fig.update_layout(title=dict(text='Trayectorias simuladas',font=dict(size=14)),
                template='plotly_dark',height=220,xaxis_title='Sesiones',yaxis_title='USD',
                paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                margin=dict(l=8,r=8,b=24,t=38),font=dict(size=10),
                showlegend=False)
            st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
    with right:
        final=mc.get('final_capital_sample') or []
        if final:
            hist=go.Figure(go.Histogram(x=final,nbinsx=28,marker_color='#FFAF4A'))
            hist.update_layout(title=dict(text='Distribución de capital final',font=dict(size=14)),
                template='plotly_dark',height=220,xaxis_title='USD',yaxis_title='Simulaciones',
                paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                margin=dict(l=8,r=8,b=24,t=38),font=dict(size=10))
            st.plotly_chart(hist,use_container_width=True,config={'displayModeBar':False})
    if zero:
        st.warning('Zero: riesgo de supervivencia aproximado con PnL diario. NO modela el límite flotante en Monte Carlo, picos intrabar, noticias, 10 minutos por idea, consistencia exacta ni elegibilidad real para retiro. El suelo trailing se representa sólo por su valor inicial en la gráfica.')
    else:
        st.warning('Simulación exploratoria OHLC; Standard solo cubre fase 1 y Flex no modela por completo Master ni retiros.')


@st.fragment(run_every='3s')
def live(job_id):
    j=get_job(job_id)
    if not j:
        st.warning('La misión ya no existe.')
        return
    st.markdown('### TELEMETRÍA DE LA MISIÓN')
    snap=get_data_snapshot(job_id)
    if snap:
        with st.expander('Histórico que realmente utilizó ESTA misión',expanded=False):
            st.caption('Fuente comprobada al ejecutar la misión; independiente de los ajustes actuales. No recarga CSV grandes.')
            d1,d2,d3=st.columns(3)
            d1.metric('Velas',f"{snap['bars']:,}")
            d2.metric('Sesiones',snap['all_sessions'])
            d3.metric('Desarrollo / holdout',f"{snap['dev_sessions']} / {snap['holdout_sessions']}")
            st.markdown(f"**Archivo:** `{snap['source_name']}` · **SHA256:** `{snap['file_sha256'][:20]}…`")
            st.write('**Histórico completo UTC:**',snap['start_utc'],'→',snap['end_utc'])
            st.write('**Desarrollo UTC:**',snap['dev_start_utc'],'→',snap['dev_end_utc'])
            st.write('**Holdout reservado UTC:**',snap['holdout_start_utc'],'→',snap['holdout_end_utc'])
            st.caption('Sesiones por año: '+snap['year_sessions_json'])
    elif j['status'] not in ('EN_COLA','EJECUTANDO'):
        st.caption('No hay snapshot de linaje para esta misión anterior a V3.0.')
    cols=st.columns(6)
    counters=get_backtest_counters(job_id)
    cols[0].metric('Estado',j['status'])
    cols[1].metric('Intentos',f"{j['attempts']} / {j['max_attempts']}")
    end=j.get('finished_at') or (j['updated'] if j['status'] in ('COMPLETADO','ERROR','CANCELADO') else time.time())
    cols[2].metric('Tiempo',fmt_duration(end-j['created']))
    cols[3].metric('Peticiones Gemini',j['requests'])
    cols[4].metric('Fase',j['stage'][:25])
    cols[5].metric('Tiempo de etapa', fmt_duration(time.time()-j['stage_started']) if j['status'] in ('EN_COLA','EJECUTANDO') else '—')
    st.progress(int(j['progress'])/100,text=f"Progreso de intentos: {j['progress']}% · Backtests de esta misión: {counters['job']:,} · no mide cercanía a rentabilidad")
    if j['error']:
        st.error(j['error'])
    a,b,c=st.columns([1,1,1])
    with a:
        if st.button('⏸ Pausar',key='pause_'+job_id,disabled=j['status'] not in ('EN_COLA','EJECUTANDO')):
            update_job(job_id,stop_requested=1)
            st.toast('Pausa solicitada: se aplica entre etapas.')
    with b:
        if st.button('▶ Reanudar',key='resume_'+job_id,disabled=j['status'] not in ('PAUSADO','ERROR')):
            try:
                launch(job_id)
                st.toast('Trabajador reiniciado.')
            except Exception as exc:
                st.error(str(exc))
    with c:
        if st.button('■ Cancelar misión',key='cancel_'+job_id,type='secondary',
                     disabled=j['status'] not in ('EN_COLA','EJECUTANDO','PAUSADO','ERROR','CANCELANDO')):
            if j['status'] in ('PAUSADO','ERROR','EN_COLA') and (j['status']!='EN_COLA' or not j.get('pid')):
                update_job(job_id,status='CANCELADO',stop_requested=2,stage='Cancelada por el usuario')
            else:
                update_job(job_id,stop_requested=2,status='CANCELANDO',stage='Cancelación solicitada')
            st.warning('Cancelación solicitada. El trabajador finalizará al siguiente punto seguro y conservará los resultados.')
            st.rerun()
    tabs=st.tabs(['Agentes','Resultados','Historial','Informe','Walk-forward','Cronología de pruebas'])
    with tabs[0]:
        active=STAGES.get(j['stage'],set()) if j['status']=='EJECUTANDO' else set()
        ev=get_events(job_id,limit=250)
        last_by_agent={}
        for item in ev:
            if item['agent'] not in last_by_agent:
                last_by_agent[item['agent']]=item
        agent_cols=st.columns(4)
        for idx,(name,mode) in enumerate(ROLES):
            with agent_cols[idx%4]:
                with st.container(border=True):
                    st.markdown(f'**{name}**')
                    st.caption(mode)
                    if name in active: st.markdown('🟣 **Procesando**')
                    else: st.caption('En espera / completado')
                    latest=last_by_agent.get(name)
                    if latest:
                        st.caption('Último evento: '+datetime.fromtimestamp(latest['at']).strftime('%H:%M:%S'))
                        st.caption(latest['message'][:105])
        st.caption('Cada estado usa la etapa persistida; tareas de pocos segundos pueden no aparecer activas entre refrescos. Se conserva el historial de acciones.')
        history=get_stage_history(job_id)
        if history:
            st.markdown('**Cronología de etapas ya ejecutadas**')
            st.dataframe(pd.DataFrame([{'Etapa':h['stage'], 'Segundos':round(h['duration_seconds'],2)}
                                       for h in reversed(history)]),use_container_width=True,hide_index=True)
    with tabs[1]:
        trials=get_trials(job_id)
        if trials:
            rows=[]
            stored_cfg=json.loads(j['config'])
            zero_job=stored_cfg.get('funding_profile','flex')=='zero'
            for t in trials:
                m=json.loads(t['metrics'])
                b=m['base']
                rows.append({'Intento':t['attempt'],
                             'Etapa alcanzada':m.get('stage_gate','Versión anterior'),
                             'Admitidas TRAIN':', '.join(m.get('independent_screen',{}).get('approved',[])) or 'Ninguna',
                             'Alcance':'Solo diagnóstico corto' if m.get('diagnostic_only') else 'TRAIN completo',
                             'Resultado dev USD':b['total_pnl_usd'],
                             'Finalizó':b.get('status','N/D'),
                             'Trades':b['trades'],'Max DD %':b['max_drawdown_pct'],
                             ('Monte Carlo supervivencia proxy %' if zero_job else 'Monte Carlo pase fase 1 %' if stored_cfg.get('funding_profile')=='standard' else 'Monte Carlo pase %'): (m['mc'].get('survival_pct') if zero_job else m['mc'].get('pass_pct')), 
                             'Costos x2 USD':m['stress_costs_x2']['total_pnl_usd'],
                             'Score exploratorio':t['score']})
            sorted_rows=pd.DataFrame(rows).sort_values('Score exploratorio',ascending=False)
            st.caption('ETAPAS: prefiltro barato → TRAIN completo solo si hay admisibles → WFA para candidatas → holdout exclusivamente tras WFA favorable. No se hacen pruebas finales a descartadas.')
            phases=[json.loads(t['metrics']).get('stage_gate','Versión anterior') for t in trials]
            funnel=st.columns(4)
            funnel[0].metric('Variantes probadas',str(len(trials)))
            funnel[1].metric('Descartadas en prefiltro',str(phases.count('RECHAZADO_PREFILTRO')))
            funnel[2].metric('Descartadas en TRAIN completo',str(phases.count('RECHAZADO_DESARROLLO_COMPLETO')))
            funnel[3].metric('Candidatas para WFA',str(phases.count('CANDIDATO_SOLO_TRAIN')))
            st.caption('Intentos ordenados por puntuación de desarrollo; no significa estrategia validada.')
            st.dataframe(sorted_rows.fillna('—'),use_container_width=True,hide_index=True)
            best=choose_final_attempt(trials)
            data=json.loads(best['metrics'])
            st.markdown(f"**{'Mejor candidata de TRAIN' if data.get('stage_gate')=='CANDIDATO_SOLO_TRAIN' else 'Menos desfavorable en desarrollo (diagnóstico)'}: #{best['attempt']}**")
            curve=data.get('equity_curve',[])
            if curve:
                fig=go.Figure()
                fig.add_trace(go.Scatter(x=[x['time'] for x in curve],y=[x['equity'] for x in curve],
                                         name='Equity simulada',line=dict(color='#13d4b4',width=2)))
                fig.update_layout(template='plotly_dark',height=195,
                   paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                   margin=dict(t=12,l=12,r=12,b=22),font=dict(size=11),
                   yaxis_title='USD',xaxis_title='Tiempo')
                st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
            with st.expander('Ver parámetros exactos del intento'):
                st.json(json.loads(best['specs']))
            st.warning('El score no demuestra ventaja. '+('Gráfico de VENTANA CORTA de prefiltro, no equivale al rendimiento de todo el histórico.' if data.get('diagnostic_only') else 'Gráfico de TRAIN, sin resultados independientes.'))
            screening=data.get('independent_screen') or {}
            if screening:
                st.markdown('#### Filtro de cada estrategia ANTES de construir la cartera')
                st.caption(f"Prefiltro entrenado: {screening.get('prefilter_start','')} a {screening.get('prefilter_end','')}; no es OOS.")
                prefilter=[]
                for family,assessment in screening.get('families',{}).items():
                    r=assessment['base'];stress=assessment['stress']
                    prefilter.append({'Laboratorio':family,'PF aislado':r.get('profit_factor'),
                        'PF costos ×2':stress.get('profit_factor'),
                        'PnL aislado USD':r.get('total_pnl_usd'),
                        'Drawdown %':r.get('max_drawdown_pct'),
                        'Admitida':assessment['approved_train'],
                        'Motivos':', '.join(assessment.get('reasons',[]))})
                st.dataframe(pd.DataFrame(prefilter),use_container_width=True,hide_index=True)
                if screening.get('mode')=='multi_regime_train':
                    st.caption('Prefiltro V3.2: ventanas espaciadas por tiempo, sin elegir ganadores; las etiquetas de régimen son descriptivas SOLO en TRAIN.')
                    st.dataframe(pd.DataFrame(screening.get('regime_windows',[])),use_container_width=True,hide_index=True)
                    with st.expander('Detalle de riesgo optimizado por laboratorio'):
                        for fam,ass in screening.get('families',{}).items():
                            st.write('**'+fam+'** · multiplicador de riesgo',ass.get('risk_multiplier'))
                            st.dataframe(pd.DataFrame(ass.get('risk_candidates',[])),use_container_width=True,hide_index=True)
                st.caption('Cartera formada solo con familias admitidas en train; si ninguna cumple, curva conjunta solo diagnóstica.')
            recovery=data.get('risk_recovery_train') or {}
            if recovery.get('attempted'):
                st.markdown('#### Recuperación de riesgo — solo entrenamiento')
                st.caption('Misma hipótesis y costos; se probaron tamaños menores de posición en TRAIN completo. No implica aprobación de fondeo ni prueba OOS favorable.')
                st.dataframe(pd.DataFrame(recovery.get('variants',[])),hide_index=True,use_container_width=True)
                st.info('Resultado: '+str(recovery.get('reason','')).strip())
            diag=data.get('base',{}).get('breach_evidence')
            if diag:
                with st.expander('Diagnóstico del primer incumplimiento (OHLC)'):
                    st.json(diag)
            st.divider()
            st.markdown('### Familias evaluadas: estadísticas atribuidas a la cartera')
            individual=data.get('base',{}).get('by_strategy',{})
            if individual:
                table=[]
                labels={'trend':'Tendencial (EMA)','reversion':'Reversión (RSI)','breakout':'Laboratorio C · SSRN'}
                for family,item in individual.items():
                    table.append({'Estrategia':labels.get(family,family), 'Trades':item.get('trades'),
                                  'PnL USD':item.get('pnl_usd'),'Win rate %':item.get('win_rate_pct'),
                                  'Profit factor':item.get('profit_factor'),
                                  'Expectativa USD/trade':item.get('expectancy_usd'),
                                  'Máx. pérdidas seguidas':item.get('max_consecutive_losses')})
                st.dataframe(pd.DataFrame(table).sort_values('PnL USD',ascending=False),hide_index=True,use_container_width=True)
                st.caption('Ordenadas por PnL descendente. Estadísticas atribuidas dentro de la cartera conjunta.')
                st.caption('El resultado conjunto solo incluye las familias aprobadas por prefiltrado, si las hay. Si ninguna pasó, la curva es diagnóstica. Las estadísticas individuales aisladas están en el prefiltro.')
            st.divider()
            st.markdown('### Monte Carlo — elegir ámbito de análisis')
            completed=read_report(job_id)
            final_individual=(completed or {}).get('standalone',{})
            if final_individual:
                mc_scope=st.selectbox('Evaluar', [f"Cartera seleccionada ({len(completed.get('selected_families',[]))} estrategias)",
                    'A · Tendencia aislada', 'B · Reversión aislada', 'C · Académica aislada'],key=f'results_mc_{job_id}')
                standalone_key={'A · Tendencia aislada':'trend','B · Reversión aislada':'reversion',
                                'C · Académica aislada':'breakout'}.get(mc_scope)
                mc_data=(final_individual[standalone_key]['monte_carlo'] if standalone_key else data.get('mc'))
                st.caption('AISLADA = cuenta propia $100K por estrategia admitida. CONJUNTA = familias admitidas comparten una cuenta. No sumar las probabilidades.')
            else:
                mc_data=data.get('mc')
                st.caption('Cartera filtrada sobre el MISMO capital. Monte Carlos individuales disponibles al generar informe final.')
            render_monte_carlo(mc_data, cfg=json.loads(j['config']))

        else: st.caption('Sin backtests todavía.')
    with tabs[2]:
        e=get_events(job_id,limit=120)
        if e:
            for entry in e:
                hour=datetime.fromtimestamp(entry['at']).strftime('%H:%M:%S')
                icon='🔴' if entry['kind']=='error' else '🟡' if entry['kind']=='warning' else '·'
                st.markdown(f"`{hour}` {icon} **{entry['agent']}** — {entry['message']}")
        else: st.caption('Esperando eventos.')
        timing=get_stage_history(job_id)
        if timing:
            st.markdown('**Duración de etapas completadas**')
            st.dataframe(pd.DataFrame([{'Etapa':x['stage'],
                'Duración (segundos)':round(x['duration_seconds'],2)} for x in timing]),
                use_container_width=True,hide_index=True)
    with tabs[3]:
        r=read_report(job_id)
        if r:
            st.success('Informe de investigación generado. No constituye validación para dinero real.')
            st.markdown(f"**Candidato de desarrollo seleccionado:** intento #{r.get('selected_attempt','—')}")
            if r.get('meets_preliminary_filters'):
                st.warning('Supera filtros preliminares; falta validación independiente y normativa completa.')
            else:
                st.error('No se confirmaron tres estrategias con evidencia suficiente. La misión concluyó sin candidato validado.')
            st.markdown('#### Simulación de riesgo exploratoria — cartera conjunta')
            individual_mc=r.get('standalone',{})
            choices=['Cartera conjunta (solo si fue admitida TRAIN)']+[
                {'trend':'A · Tendencia (solo)','reversion':'B · Reversión (solo)','breakout':'C · Paper (solo)'}[f]
                for f in ('trend','reversion','breakout') if f in individual_mc]
            mc_choice=st.selectbox('Monte Carlo que deseas visualizar',choices,key=f'mc_scope_{job_id}')
            if mc_choice==choices[0]:
                st.caption('Simulación conjunta para familias admitidas TRAIN. Una cartera descartada no tendrá Monte Carlo; no sumar probabilidades individuales.')
                selected_mc=r.get('monte_carlo')
            else:
                family={'A · Tendencia (solo)':'trend','B · Reversión (solo)':'reversion','C · Paper (solo)':'breakout'}[mc_choice]
                standalone=individual_mc[family]
                st.caption('Experimento contrafactual AISLADO: solo una estrategia con $100K. No reproduce su exposición dentro de la cartera conjunta.')
                b=standalone.get('summary',{})
                st.metric('PnL estrategia aislada',f"${b.get('total_pnl_usd',0):,.2f}")
                selected_mc=standalone['monte_carlo']
            render_monte_carlo(selected_mc, cfg=json.loads(j['config']))
            if r.get('hypotheses'):
                st.markdown('#### Reporte individual de cada hipótesis')
                for family,record in r['hypotheses'].items():
                    with st.expander(record['name']+' — '+record['verdict']):
                        st.markdown('**Mecanismo propuesto:** '+record['mechanism_hypothesis'])
                        st.markdown('**Criterio de rechazo:** '+record['rejection_criteria'])
                        st.markdown('**Parámetros utilizados**')
                        st.json(record['parameters'])
                        c1,c2=st.columns(2)
                        with c1:
                            st.markdown('**Desarrollo**')
                            st.json(record['development_stats'])
                        with c2:
                            st.markdown('**Fuera de muestra**')
                            st.json(record['holdout_stats'])
                        hypothesis_file=REPORTS/f'{job_id}_hipotesis_{family}.md'
                        if hypothesis_file.is_file():
                            st.download_button('Descargar hipótesis para Obsidian',
                                hypothesis_file.read_bytes(),file_name=hypothesis_file.name,
                                mime='text/markdown',key=f'{job_id}_{family}')
            st.caption('Probabilidades condicionales al remuestreo. No equivalen a una aprobación real ni a un retiro garantizado.')
            report_path=REPORTS/f'{job_id}_reporte.md'
            if report_path.exists():
                st.download_button('Descargar informe Markdown',report_path.read_bytes(),
                                   file_name=report_path.name,mime='text/markdown')
            result_path=REPORTS/f'{job_id}_resultado.json'
            st.download_button('Descargar resultados JSON',result_path.read_bytes(),
                               file_name=result_path.name,mime='application/json')
        else:st.caption('El reporte estará disponible al cerrar la misión.')

    with tabs[4]:
        r=read_report(job_id)
        if not r:
            st.info('La validación walk-forward aparece al finalizar la misión.')
        else:
            wfa=r.get('walk_forward') or {}
            st.markdown('#### Validación cronológica fuera de muestra')
            st.caption('PF ≥ 1.20 (base y costos ×2), DD máximo configurable; parámetros elegidos SOLO en train; test posterior separado. '
                       'No se utilizan los resultados del holdout final para elegir parámetros.')
            if wfa.get('plan'):
                st.info('Cobertura / protocolo: '+str(wfa['plan'].get('reason','N/D'))+' · '+str(wfa['plan'].get('evidence_level','')))
            if wfa.get('coverage'):
                st.caption('Sesiones reales en desarrollo por año: '+str(wfa['coverage'].get('years',{})))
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
                                 'Profit factor OOS':s.get('test_profit_factor'),
                                 'PF costos ×2':s.get('test_stress_profit_factor'),
                                 'Máx DD OOS %':s.get('max_test_drawdown_pct'),
                                 'USD / punto DD':s.get('pnl_per_drawdown_point'),
                                 'Ventanas PF aprobado':s.get('folds_pf_pass',0),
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


    with tabs[5]:
        st.markdown('### Bitácora temporal de pruebas y validaciones')
        st.caption('La ejecución usa timestamps UTC reales. El rango histórico es el intervalo de velas analizado, '
                   'NO la fecha en que Python ejecutó el backtest. No se inventan fechas de misiones anteriores.')
        executions=get_test_executions(job_id,limit=500)
        if executions:
            records=[]
            for r in executions:
                info=json.loads(r['result_json'] or '{}')
                records.append({
                    'Prueba':r['test_type'], 'Fase':r['stage'],
                    'Intento':r['attempt'],
                    'Familias':', '.join(json.loads(r['families_json'] or '[]')) or 'Todas',
                    'Inicio real UTC':r['start_utc'], 'Fin real UTC':r['end_utc'] or 'En ejecución',
                    'Duración s':round(r['duration_seconds'],3) if r['duration_seconds'] is not None else None,
                    'Inicio histórico UTC':r['historical_start_utc'],
                    'Fin histórico UTC':r['historical_end_utc'],
                    'Estado':r['status'],'PF':info.get('profit_factor'),
                    'PnL USD':info.get('total_pnl_usd'),
                    'Causa':r['error']})
            st.dataframe(pd.DataFrame(records),hide_index=True,use_container_width=True)
            timeline=REPORTS/f'{job_id}_cronologia_pruebas.md'
            if timeline.exists():
                st.download_button('Descargar cronología para Obsidian',timeline.read_bytes(),
                    file_name=timeline.name,mime='text/markdown',key='timeline_'+job_id)
            st.caption(f"Total disponible en tabla: {len(records)}. La exportación guarda la secuencia completa de la misión.")
        else:
            st.info('No hay registros temporales por backtest para esta misión antigua o aún no se han ejecutado pruebas.')

if chosen:
    live(chosen)
else:
    st.markdown('### FLUJO DE INVESTIGACIÓN')
    c1,c2,c3=st.columns(3)
    for col,title,info in ((c1,'01 / Datos','Yahoo automático o CSV del broker; validación OHLC'),
                           (c2,'02 / Agentes','Crear 3 estrategias y auditar parámetros'),
                           (c3,'03 / Validación','Backtests, estrés, Monte Carlo y reporte')):
        with col:
            with st.container(border=True):
                st.markdown('**'+title+'**')
                st.caption(info)
st.caption('QUANTUM WAR ROOM V3.5 · Supervisor observable, Gemini 7/30 + 14/60 y Bid/Ask sintético · Sin trading real.')
