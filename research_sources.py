"""Fuentes académicas verificables y PDF proporcionado por el usuario.
El resumen de SSRN NO equivale a revisar el paper completo.
"""
from __future__ import annotations
import hashlib
from pathlib import Path

PAPERS = {
 'orb_stocks': {
  'title': 'A Profitable Day Trading Strategy For The U.S. Equity Market',
  'authors': 'Carlo Zarattini, Andrea Barbon, Andrew Aziz',
  'url': 'https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284',
  'abstract': ('Estudia estrategias Opening Range Breakout de 5, 15, 30 y 60 minutos '
               'sobre más de 7.000 acciones de EE. UU. (2016-2023), con énfasis en Stocks in Play. '
               'La selección de acciones por actividad anormal es parte esencial del método; '
               'el paper NO valida una estrategia NQ/NDX100.'),
  'source_scope':'Resumen bibliográfico verificado; metodología completa no extraída automáticamente',
 },
 'momentum_etfs': {
  'title': 'Market Intraday Momentum',
  'authors': 'Lei Gao, Yufeng Han, Sophia Zhengzi Li, Guofu Zhou',
  'url': 'https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2440866',
  'abstract': ('Con datos de SPY/ETF, estudia si el retorno de la primera media hora '
               'ayuda a predecir la última media hora. El efecto reportado varía con volatilidad, '
               'volumen y noticias; debe adaptarse y verificarse independientemente en Nasdaq.'),
  'source_scope':'Resumen bibliográfico verificado; estrategia intradiaria adaptada',
 },
 'orb_qqq': {
  'title': 'Can Day Trading Really Be Profitable?',
  'authors': 'Carlo Zarattini, Andrew Aziz',
  'url': 'https://doi.org/10.2139/ssrn.4416622',
  'abstract': ('Estudio de Opening Range Breakout aplicado a QQQ y otras exposiciones, '
               'con énfasis en apalancamiento y costos. No es evidencia directa sobre el CFD Nasdaq de FundingPips.'),
  'source_scope':'Resumen bibliográfico verificado; método completo no replicado',
 },
}


def save_pdf(blob: bytes, directory: Path):
    if not blob.startswith(b'%PDF-'):
        raise ValueError('El archivo no tiene cabecera de PDF.')
    if len(blob) > 15*1024*1024:
        raise ValueError('PDF superior a 15 MB; usa uno más pequeño.')
    folder = directory/'papers'
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'paper_{hashlib.sha256(blob).hexdigest()[:20]}.pdf'
    path.write_bytes(blob)
    return path


def read_pdf(path, max_pages=25, max_chars=18000):
    """Extrae texto de páginas sin OCR ni afirmar contenido ilegible."""
    from pypdf import PdfReader
    path=Path(path)
    if not path.is_file() or path.suffix.lower()!='.pdf':
        raise ValueError('PDF local inexistente.')
    if path.stat().st_size>15*1024*1024:
        raise ValueError('PDF supera el límite de 15 MB.')
    pages=PdfReader(str(path)).pages
    chunks=[]
    for i,page in enumerate(pages[:max_pages]):
        chunk=(page.extract_text() or '').strip()
        if chunk:
            chunks.append(f'[PÁGINA {i+1}]\n{chunk}')
        if sum(len(x) for x in chunks)>=max_chars:
            break
    content='\n\n'.join(chunks)[:max_chars]
    if len(content)<150:
        raise ValueError('No hay texto suficiente en el PDF; podría ser escaneado.')
    return {'text':content,'pages_read':len(chunks),'total_pages':len(pages),'truncated':len(pages)>len(chunks) or len(content)>=max_chars}


def research_context(paper_id, pdf_path=''):
    item=PAPERS.get(paper_id)
    if not item:
        raise ValueError('Referencia SSRN desconocida.')
    out={**item,'id':paper_id,'full_text_available':False,'text':item['abstract']}
    if pdf_path:
        extracted=read_pdf(pdf_path)
        out.update({'full_text_available':True,'text':extracted['text'],
                    'pages_read':extracted['pages_read'], 'total_pages':extracted['total_pages'],
                    'truncated':extracted['truncated'],
                    'source_scope':'Texto extraído de PDF aportado por el usuario; lectura parcial si está truncado'})
    return out
