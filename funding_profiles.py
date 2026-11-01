"""Perfiles de referencia de FundingPips, mantenidos como configuración explícita.

Estos parámetros NO equivalen al reglamento completo ni validan pagos.
Consultar reglas oficiales antes de comprar una cuenta.
"""
from __future__ import annotations

PROFILES = {
    'zero': {
        'label': 'FundingPips Zero — Master instantáneo',
        'phase': 'master',
        'target_pct': None,
        'daily_loss_choices': (3.0,),
        'daily_loss_pct': 3.0,
        'max_loss_pct': 5.0,
        'loss_type': 'trailing',
        'open_loss_pct': 1.0,
        'description': 'Sin evaluación; 3% pérdida diaria, 5% trailing, 1% pérdida flotante abierta. La elegibilidad de retiro todavía es parcial.',
        'source': 'https://help.fundingpips.com/hc/en-us/articles/34502157694865-FundingPips-Zero',
    },
    'flex': {
        'label': 'FundingPips 1 Step Flex — evaluación',
        'phase': 'evaluation',
        'target_pct': 12.0,
        'daily_loss_choices': (2.0, 3.0),
        'daily_loss_pct': 3.0,
        'max_loss_pct': 12.0,
        'loss_type': 'static',
        'open_loss_pct': None,
        'description': 'Evaluación de una fase: 12% de objetivo, 12% pérdida total estática; límite diario de 2% o 3% según contrato. Etapa Master no validada.',
        'source': 'https://help.fundingpips.com/hc/en-us/articles/34501697434385-1-Step-Flex',
    },
    'standard': {
        'label': 'FundingPips 2 Step Standard — fase 1 (proxy)',
        'phase': 'evaluation_phase_1_only',
        'target_pct': 8.0,
        'phase_2_target_pct': 5.0,
        'daily_loss_choices': (3.0, 5.0),
        'daily_loss_pct': 5.0,
        'max_loss_pct': 10.0,
        'loss_type': 'static',
        'open_loss_pct': None,
        'description': 'Sólo simula la fase 1 (8%); la fase 2 (5%), los días mínimos y Master NO están implementados.',
        'source': 'https://help.fundingpips.com/hc/en-us/articles/34501809112081-2-Step-Standard',
    },
}


def get_profile(profile_id: str) -> dict:
    if profile_id not in PROFILES:
        raise ValueError(f'Perfil no admitido: {profile_id}')
    return dict(PROFILES[profile_id])


def apply_profile(profile_id: str, balance: float = 100000., daily_loss_pct: float | None = None) -> dict:
    p = get_profile(profile_id)
    daily = p['daily_loss_pct'] if daily_loss_pct is None else float(daily_loss_pct)
    if daily not in p['daily_loss_choices']:
        raise ValueError('El límite diario no corresponde a las opciones documentadas del perfil.')
    return {
        'funding_profile': profile_id,
        'initial_balance': float(balance),
        'target_pct': float(p['target_pct'] or 0),
        'daily_loss_pct': daily,
        'max_loss_pct': float(p['max_loss_pct']),
        'open_loss_pct': p['open_loss_pct'],
        'profile_simulation_scope': p['phase'],
    }
