"""Ilustraciones SVG ligeras compatibles con Obsidian, sin navegador ni GPU."""
from __future__ import annotations
from pathlib import Path
from html import escape
import math


def _numeric(values):
    out=[]
    for v in values:
        try: v=float(v)
        except (ValueError,TypeError): continue
        if math.isfinite(v):out.append(v)
    return out


def _path(values, mn, mx, width=760, height=230):
    if not values:return ''
    denom=max(mx-mn,1e-6)
    coords=[]
    for i,v in enumerate(values):
        x=72+i/(max(1,len(values)-1))*(width-105)
        y=42+(mx-v)/denom*(height-78)
        coords.append(f'{"M" if i==0 else "L"}{x:.1f},{y:.1f}')
    return ' '.join(coords)


def _svg(title, lines, note):
    vals=[v for seq in lines for v in seq[0]]
    if not vals: return None
    mn=min(vals);mx=max(vals)
    pad=max((mx-mn)*0.14,5)
    mn-=pad;mx+=pad
    width=760;height=230
    horizontal=[]
    for i in range(5):
        y=42+(height-78)*i/4
        val=mx-(mx-mn)*i/4
        horizontal.append(f'<line x1="72" y1="{y:.1f}" x2="{width-33}" y2="{y:.1f}" stroke="#e1e6ed" stroke-width="1"/>')
        horizontal.append(f'<text x="61" y="{y+4:.1f}" text-anchor="end" fill="#637085" font-size="11">${val:,.0f}</text>')
    paths=[]
    for seq,color,alpha in lines:
        paths.append(f'<path d="{_path(seq,mn,mx)}" stroke="{color}" stroke-opacity="{alpha}" fill="none" stroke-width="{"2.2" if alpha==1 else "1.2"}"/>')
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 245" role="img" aria-label="{escape(title)}">
<rect width="760" height="245" fill="#ffffff" rx="8"/>
<text x="72" y="24" fill="#142338" font-size="17" font-family="Arial, sans-serif" font-weight="700">{escape(title)}</text>
{''.join(horizontal)}
{''.join(paths)}
<text x="72" y="227" fill="#637085" font-size="11" font-family="Arial, sans-serif">{escape(note)}</text>
</svg>'''
    return svg


def save_figures(directory:Path, job_id:str, curve:list, mc:dict):
    files=[]
    equity=_numeric([p.get('equity') for p in curve or []])
    if len(equity)>=2:
        # Reducir complejidad del SVG sin alterar rango temporal.
        step=max(1,len(equity)//450)
        seq=equity[::step]
        if seq[-1]!=equity[-1]:seq.append(equity[-1])
        svg=_svg('Figura 1. Equity simulada — desarrollo',[(seq,'#066a88',1)],
            'Datos de desarrollo; cuenta combinada de tres estrategias; no es resultado real.')
        target=directory/f'{job_id}_equity.svg'
        target.write_text(svg,encoding='utf-8');files.append(target)
    samples=(mc or {}).get('sample_paths') or []
    lines=[]
    for path in samples[:25]:
        vals=_numeric(path.get('capital',[]))
        if len(vals)>1:lines.append((vals,'#7657ab',0.22))
    if lines:
        svg=_svg('Figura 2. Monte Carlo — trayectorias de capital',lines,
            'Remuestreo de PnL diario; la gráfica no representa probabilidad validada de retiro.')
        target=directory/f'{job_id}_montecarlo.svg'
        target.write_text(svg,encoding='utf-8');files.append(target)
    return files
