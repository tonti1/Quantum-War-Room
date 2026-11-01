"""Aprendizajes de hipótesis anteriores: solo desarrollo; nada de holdout/OOS."""
from __future__ import annotations
import json

def failure_ledger(trials, limit=6):
    entries=[]
    for trial in list(trials)[-limit:]:
        try:
            metrics=json.loads(trial['metrics'])
            specs=json.loads(trial['specs'])
            base=metrics.get('base',{})
            reasons=[]
            if str(base.get('status','')).startswith('BRECHA'):
                evidence=base.get('breach_evidence') or {}
                reasons.append('brecha '+base['status']+' en '+evidence.get('timestamp_utc','desconocido'))
            for family,record in base.get('by_strategy',{}).items():
                pf=record.get('profit_factor')
                if pf is None or float(pf)<1.2:
                    reasons.append(f'{family}: PF {pf} < 1.20')
                if float(record.get('pnl_usd',0))<=0:
                    reasons.append(f'{family}: PnL no positivo')
            entries.append({'attempt':trial['attempt'],
                'signal_families':{k:{x:specs.get(k,{}).get(x) for x in ('signal_kind','mode') if x in specs.get(k,{})} for k in ('trend','reversion','breakout')},
                'training_failures':reasons[:8]})
        except (ValueError,KeyError,TypeError):continue
    return entries
