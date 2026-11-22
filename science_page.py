"""Existing Streamlit style; background calculations with durable study controls."""
import json
from concurrent.futures import ThreadPoolExecutor
import streamlit as st
from data_auditor import load_raw
from science_service import audit_cached, register, resume, history, get, control, multiplicity


@st.cache_resource
def executor():return ThreadPoolExecutor(max_workers=1,thread_name_prefix='scientific-validation')


def render(page='Data Auditor'):
    st.title(page)
    st.caption('Solo datos TRAIN autorizados. No subir ni seleccionar el holdout final. Cálculos locales, sin Gemini.')
    source=st.text_input('Ruta de un dataset TRAIN CSV/TSV',key='science_source')
    timezone=st.text_input('Zona horaria original (solo si consta en metadatos)',key='science_timezone')
    audit_json=st.text_area('Configuración de auditoría JSON',value='{"frequency":"1min"}',key='science_audit')
    confirmed=st.checkbox('Confirmo que este archivo contiene exclusivamente TRAIN',key='science_train')
    if page=='Statistical Validator':
        spec_text=st.text_area('Contrato de hipótesis JSON prerregistrado',value='{}',key='science_spec')
    if st.button('Iniciar auditoría' if page=='Data Auditor' else 'Registrar y validar',disabled=not (confirmed and source)):
        try:
            config=json.loads(audit_json)
            # File loading also happens outside the UI thread.
            def task():
                frame=load_raw(source,timezone or None)
                if page=='Data Auditor':return audit_cached(frame,config)
                return resume(register(frame,json.loads(spec_text),config))
            st.session_state['science_future']=executor().submit(task)
        except (ValueError,OSError) as exc:st.error(str(exc))
    future=st.session_state.get('science_future')
    if future:
        if not future.done():st.info('RUNNING: cálculo en segundo plano; progreso parcial no estimable.')
        else:
            try:
                result=future.result()
                st.success('Proceso terminado');st.json({k:v for k,v in (result or {}).items() if k!='events'})
            except Exception as exc:st.error(type(exc).__name__+': '+str(exc)[:300])
    st.button('Actualizar estado')
    records=history('data-audits' if page=='Data Auditor' else 'statistical-state')
    st.subheader('Historial persistente')
    if records:
        selected=st.selectbox('Registro',[r['id'] for r in records])
        record=next(r for r in records if r['id']==selected)
        st.json(record)
        if page=='Data Auditor':
            st.metric('Anomalías',sum(a['count'] for a in record['anomalies']))
            st.bar_chart(record['coverage'].get('month',{}))
        else:
            a,b,c=st.columns(3)
            if a.button('Pausar'):control(selected,'PAUSED')
            if b.button('Reanudar'):control(selected,'QUEUED');st.session_state['science_future']=executor().submit(resume,selected)
            if c.button('Cancelar'):control(selected,'CANCELLED')
            result=get('statistical-result',selected)
            if result:
                st.metric('Eventos / horizontes',len(result['events']));st.write(result['status'])
                st.json(result['tests']);st.json(result.get('regimes',{}))
                st.json(multiplicity(result['contract']['dataset_sha256']))
    else:st.info('Sin registros en este workspace.')
