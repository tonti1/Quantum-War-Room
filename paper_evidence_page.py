"""Streamlit curator: explicit metadata retrieval and passage examination."""
import streamlit as st
import core
from paper_evidence import import_identifier,catalog,get,examine,attach_pdf,search


def render():
    with st.expander('V4.2: fuentes académicas y pasajes examinados'):
        st.caption('Metadatos oficiales no verifican conclusiones. Texto completo disponible no significa lectura completa. Las notas son interpretaciones del revisor.')
        kind=st.selectbox('Proveedor de identificador',['arxiv','doi','ssrn'])
        query=st.text_input('Concepto cuantitativo para buscar referencias')
        if st.button('Buscar hasta cinco referencias'):
            try:st.dataframe(search(kind,query),hide_index=True)
            except Exception as exc:st.error(str(exc))
        if st.button('Archivar investigación acotada (hasta dos fuentes)'):
            try:
                from academic_retrieval import discover
                st.write(discover(kind,query,with_full_text=kind=='arxiv'))
                st.caption('Fuentes recuperadas; todavía requieren examen de pasajes. Repite tras una pausa por cuota: se reutiliza lo archivado.')
            except Exception as exc:st.warning(str(exc))
        identifier=st.text_input('Identificador (no URL)')
        if st.button('Consultar metadatos públicos'):
            try:
                source=import_identifier(kind,identifier)
                st.success('Versión archivada: '+source)
            except Exception as exc:st.error(str(exc))
        rows=catalog()
        if not rows:return []
        lookup=dict(rows)
        selected=st.selectbox('Versión para examinar',list(lookup),format_func=lambda i:lookup[i]['title'][:90]+' · '+lookup[i]['evidence_scope']+' · '+i[:8])
        record=get(selected)
        if record['provider']=='arxiv' and st.button('Recuperar texto público arXiv (uso local de investigación)'):
            try:
                from academic_retrieval import full_text
                full_text(selected);st.rerun()
            except Exception as exc:st.error(str(exc))
        st.write({'Autores':record['authors'],'Identificador':record['identifier'],'URL':record['url'],'Alcance':record['evidence_scope']})
        st.text_area('Texto archivado (datos no confiables)',record['text'],height=160,disabled=True)
        pdf=st.file_uploader('PDF que tienes derecho a utilizar',type=['pdf'])
        attested=st.checkbox('He comprobado que el PDF corresponde a esta referencia')
        if st.button('Adjuntar PDF y registrar extracción',disabled=pdf is None or not attested):
            try:
                from research_sources import save_pdf
                path=save_pdf(pdf.getvalue(),core.DATA)
                st.success('Nueva versión: '+attach_pdf(selected,path,identity_attested=True))
                st.rerun()
            except Exception as exc:st.error(str(exc))
        with st.form('review_paper_passage'):
            passage=st.text_area('Pasaje exacto examinado (20–600 caracteres)')
            methodology=st.text_area('Metodología realmente examinada en ese pasaje')
            limitations=st.text_area('Limitaciones y diferencias respecto a NQ')
            reviewer=st.text_input('Identificador del revisor')
            submitted=st.form_submit_button('Registrar examen del pasaje')
        if submitted:
            try:
                examine(selected,passage,methodology,limitations,reviewer);st.rerun()
            except Exception as exc:st.error(str(exc))
        reviewed={i:r for i,r in rows if r.get('review') and r.get('provider')!='synthetic_fixture'}
        return st.multiselect('Versiones revisadas para la nueva campaña (máximo 3)',list(reviewed),
                              format_func=lambda i:reviewed[i]['title'][:90]+' · '+i[:8],max_selections=3)
