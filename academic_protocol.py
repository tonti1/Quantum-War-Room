"""Trazabilidad conservadora paper -> especificación permitida -> auditoría.
No interpreta PDF para crear código arbitrario ni declara réplica de un estudio.
"""
from __future__ import annotations
import re

MAPPINGS={
 'orb':'Ruptura del máximo/mínimo del rango cash de apertura NY; ejecución posterior al cierre de la barra de señal.',
 'orb_retest':'Primera ruptura del rango de apertura seguida de retest confirmado; ejecución al open siguiente.',
 'rolling':'Ruptura de canal móvil de máximos/mínimos previos; señal ejecutada en barra siguiente.',
 'momentum_close':'Dirección del primer tramo cash 09:30-10:00 NY aplicada a una entrada tardía en sesión.',
 'volatility_breakout':'Ruptura tras compresión de rango; diseño propio, no réplica SSRN.',
}


def academic_protocol(specs, paper, draft=None):
    """Informa limitaciones y audita campos, sin dar por ciertas citas del modelo."""
    draft=draft if isinstance(draft,dict) else {}
    source_scope=paper.get('source_scope','Fuente sin detallar')
    pdf=bool(paper.get('full_text_available'))
    # Use the execution schema, including family-specific modes and safe formulas.
    # A mapping entry alone must never authorize an executable proposal.
    from engine import validate_specs
    audited=validate_specs(specs)
    mode=audited['breakout']['mode']
    rule=('Fórmula causal validada por symbolic_formulas; ejecución al open siguiente. '
          'Diseño exploratorio, no réplica del paper.' if mode=='formula' else MAPPINGS[mode])
    original_market={
        'orb_stocks':'Acciones de EE. UU. (filtros Stocks in Play)',
        'momentum_etfs':'ETF y/o índice estudiado por autores',
        'orb_qqq':'QQQ / ETF, no CFD NDX100',
    }.get(paper.get('id'),'Verificar instrumento original')
    available_pages={int(n) for n in re.findall(r'\[PÁGINA\s+(\d+)\]',paper.get('text',''))}
    raw_pages=draft.get('cited_pages',[])
    if not isinstance(raw_pages,list):raw_pages=[]
    cited=[int(x) for x in raw_pages if type(x) is int and x in available_pages]
    def safe(k):return str(draft.get(k,'')).replace('\x00','')[:700].strip()
    return {
        'title':str(paper.get('title','Referencia sin título')),
        'url':str(paper.get('url','')),
        'source_scope':source_scope,
        'source_full_text_extracted':pdf,
        'source_truncated':bool(paper.get('truncated')),
        'original_market':original_market,
        'target_market':'NQ exploratorio; ejecución en NDX100 no verificada',
        'implemented_mode':mode,
        'implemented_rule':rule,
        'audited_formula':audited['breakout'].get('formula'),
        'agent_claim_unverified':safe('source_claim'),
        'agent_adaptation_notes':safe('adaptation_limits'),
        'agent_falsification':safe('falsification'),
        'cited_pages_available_in_extract':cited,
        'reproduction_status':'ADAPTACIÓN EXPERIMENTAL, NO RÉPLICA',
        'audit_passed':True,
        'audit_note':('Se verificó que la regla se encuentra entre los modos permitidos, NO la conclusión del paper. '
                      'Las citas propuestas solo se incluyen si la página está en el texto extraído; '
                      'una página presente no demuestra la afirmación atribuida.'),
    }
