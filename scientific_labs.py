"""Deterministic research lanes; execution families are not laboratories."""
LABS={
    'A':'Econometric and statistical hypotheses about conditional return dependence.',
    'B':'Alternative probabilistic models, volatility transformations and original symbolic formulas.',
    'C':'Academic extrapolations supported only by selected examined source passages.'}


def selected(cfg,attempt):
    if not cfg.get('scientific_labs'):return None
    if not cfg.get('scientific_v42') or not cfg.get('scientific_v41') or not cfg.get('v4_pipeline'):
        raise ValueError('Laboratories require the scientific V4.2 pipeline')
    return tuple(LABS)[(int(cfg.get('campaign_iteration',0))*int(cfg.get('max_attempts',1))+attempt-1)%3]


def validate_origin(lab,hypothesis):
    if not lab:return
    expected='paper_extrapolation' if lab=='C' else 'original_agent'
    if hypothesis['origin']!=expected:raise ValueError('Laboratory '+lab+' requires '+expected)
