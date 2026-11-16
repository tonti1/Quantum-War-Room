"""V5 scientific wire contract and explicit adapter to the existing V4 executor."""
from dataclasses import dataclass
import copy
import hashlib
import json

from math_dsl import DSLValidationError, validate, generation_contract
from scientific_research import validate_hypothesis, TEXT_FIELDS

VERSION=5
POLICY='fixed_atr_v1'


class ProposalContractError(DSLValidationError):
    def __init__(self,reason,path,expected):
        super().__init__(reason,path)
        self.schema_version=VERSION
        self.expected=expected


def contract_schema():
    return {'version':VERSION,'required_fields':['version','research_lab','hypothesis','formula','execution_policy_id'],
            'research_lab':['A','B','C'],'execution_policy_id':[POLICY],
            'hypothesis':{'required_fields':sorted(TEXT_FIELDS|{'origin','sources'}),
                          'text_fields':sorted(TEXT_FIELDS),'text_length':[1,1500],
                          'origin':['original_agent','paper_extrapolation'],
                          'sources':'exact reviewed source IDs; [] for original_agent'},
            'formula':generation_contract()}


def generation_prompt():
    return ('Return ONE scientific proposal as JSON matching this versioned contract exactly: '+
            json.dumps(contract_schema(),sort_keys=True)+
            '\nDo not supply trend/reversion/breakout, capital, position sizing or administrative engine fields. '
            'Python supplies fixed_atr_v1: fixed SL=1.7 ATR and TP=2.5 ATR before TRAIN optimization; '
            'risk, costs and scientific gates belong to the preregistered campaign. '
            'Formula includes all scientific numeric choices: explicit causal windows, constants and threshold. '
            'No defaults will be supplied for missing scientific values. '
            'hypothesis.failure_modes must state falsifiable rejection conditions; '
            'hypothesis.rationale describes the proposed mechanism, not proven profitability. '
            'Only available OHLC data and reviewed source IDs are allowed. '
            'No arbitrary code, invented operators or citations. Use TRAIN feedback only.')


def store_pending_operator(raw,diagnostic,job):
    """Archive an unexecutable proposal for human/audited implementation, never eval it."""
    import time
    import core
    try:encoded=json.dumps(raw,sort_keys=True,allow_nan=False)
    except (ValueError,TypeError,RecursionError):return None
    if len(encoded.encode())>128000:return None
    identifier=hashlib.sha256(encoded.encode()).hexdigest()
    record={'status':'PENDING_AUDITED_IMPLEMENTATION','executable':False,'job_id':job,
            'proposal':raw,'diagnostic':diagnostic,'proposal_sha256':identifier}
    with core.connect() as db:
        db.execute('INSERT OR IGNORE INTO durable_checkpoints VALUES(?,?,?,?)',
                   ('v5-pending-operators',identifier,json.dumps(record,allow_nan=False),time.time()))
    return identifier


@dataclass(frozen=True)
class ScientificProposal:
    """Canonical JSON fields preserve the exact validated science, without mutable dicts."""
    research_lab: str
    hypothesis_json: str
    formula_json: str
    execution_policy_id: str

    @classmethod
    def parse(cls,raw,laboratory,source_records=()):
        def reject(reason,path,expected):raise ProposalContractError(reason,path,expected)
        schema=contract_schema()
        if not isinstance(raw,dict):reject('Proposal must be an object','$','object')
        if set(raw)!=set(schema['required_fields']):
            missing=sorted(set(schema['required_fields'])-set(raw))
            reject('Invalid proposal fields','$.'+missing[0] if missing else '$',schema['required_fields'])
        if type(raw['version']) is not int or raw['version']!=VERSION:reject('Invalid contract version','$.version',VERSION)
        if raw['research_lab'] not in ('A','B','C') or raw['research_lab']!=laboratory:
            reject('Laboratory mismatch','$.research_lab',laboratory)
        if raw['execution_policy_id']!=POLICY:reject('Unsupported execution policy','$.execution_policy_id',POLICY)
        hypothesis=raw['hypothesis']
        required=TEXT_FIELDS|{'origin','sources'}
        if not isinstance(hypothesis,dict):reject('Hypothesis must be an object','$.hypothesis','object')
        if set(hypothesis)!=required:
            missing=sorted(required-set(hypothesis))
            reject('Invalid hypothesis fields','$.hypothesis.'+missing[0] if missing else '$.hypothesis',sorted(required))
        for field in sorted(TEXT_FIELDS):
            if not isinstance(hypothesis[field],str) or not hypothesis[field].strip() or len(hypothesis[field])>1500:
                reject('Invalid scientific text','$.hypothesis.'+field,'nonempty string, at most 1500 characters')
        try:
            hypothesis=validate_hypothesis(hypothesis,source_records)
            from scientific_labs import validate_origin
            validate_origin(laboratory,hypothesis)
        except ValueError:
            reject('Origin or sources incompatible with laboratory','$.hypothesis.sources','reviewed source IDs and laboratory-compatible origin')
        try:formula=validate(raw['formula'])
        except DSLValidationError as exc:
            error=ProposalContractError('UNSUPPORTED_OPERATOR' if exc.reason=='Unauthorized operator' else exc.reason,
                                        '$.formula'+exc.path[1:],'audited V4 AST')
            error.operator=exc.operator
            raise error from None
        return cls(laboratory,json.dumps(hypothesis,sort_keys=True),json.dumps(formula,sort_keys=True),POLICY)

    def record(self):
        payload={'version':VERSION,'research_lab':self.research_lab,'hypothesis':json.loads(self.hypothesis_json),
                 'formula':json.loads(self.formula_json),'execution_policy_id':self.execution_policy_id}
        return {**payload,'hypothesis_id':'HYP-'+hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}

    def to_execution(self,slot):
        from engine import BASE_SPECS,FAMILIES,validate_specs
        if slot not in FAMILIES:raise ValueError('Unknown compatibility execution slot')
        specs=copy.deepcopy(BASE_SPECS)
        specs[slot].update({'mode' if slot=='breakout' else 'signal_kind':'formula',
                            'formula':json.loads(self.formula_json),'sl_atr':1.7,'tp_atr':2.5})
        return {**validate_specs(specs),'_scientific_hypotheses':{slot:json.loads(self.hypothesis_json)},
                '_proposal_contract':self.record()}

    def to_generic_execution(self):
        from engine import validate_specs
        record=self.record()
        identifier='STR-'+record['hypothesis_id'][4:]
        specs={identifier:{'formula':json.loads(self.formula_json),'sl_atr':1.7,'tp_atr':2.5,'risk_multiplier':1.}}
        return {**validate_specs(specs),'_strategy_id':identifier,
                '_scientific_hypotheses':{identifier:json.loads(self.hypothesis_json)},'_proposal_contract':record}
