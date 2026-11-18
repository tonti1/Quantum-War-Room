"""Evidence-linked reviewer rubric, not automatic verification of scientific claims."""
from datetime import date
import re
import paper_evidence as papers

WEIGHTS={'falsifiability':25,'data_methodology':25,'statistics':20,'economics':20,'independent_replication':10}
RELATIONS=('replication_intent','adaptation','derived_hypothesis')


def _text(value,limit=1500):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError('Expected bounded nonempty review text')
    return value.strip()


def _citation(item,primary,independent=False):
    if not isinstance(item,dict) or set(item)!={'source_id','passage'}:raise ValueError('Invalid assessment citation')
    record=papers.get(item['source_id']);passage=item['passage']
    review=record.get('review') or {}
    if (not isinstance(passage,str) or not 20<=len(passage)<=600 or
        passage not in review.get('passage','') or passage not in record['text']):
        raise ValueError('Assessment needs an exact previously examined passage')
    def work_id(source):
        return (source.get('doi') or re.sub(r'v\d+$','',source['identifier'])).lower()
    same=work_id(record)==work_id(primary)
    if independent and same:raise ValueError('A second version of the same paper is not independent replication')
    if not independent and not same:raise ValueError('Primary assessment evidence must describe the same paper')
    return record


def assess(identifier,review):
    primary=papers.get(identifier)
    if not primary.get('review'):raise ValueError('Examine a source passage before scoring')
    fields={'relation','differences','reviewer','criteria','data_periods','limitations','findings'}
    if not isinstance(review,dict) or set(review)-{'priority_thresholds'}!=fields:raise ValueError('Invalid assessment contract')
    thresholds=review.get('priority_thresholds',{'high':80,'additional_review':65})
    if (not isinstance(thresholds,dict) or set(thresholds)!={'high','additional_review'} or
        any(type(v) is not int for v in thresholds.values()) or
        not 0<=thresholds['additional_review']<thresholds['high']<=100):raise ValueError('Invalid priority thresholds')
    if review['relation'] not in RELATIONS:raise ValueError('Unknown research relation; replication must remain an intent')
    for field in ('differences','reviewer','limitations'):_text(review[field])
    findings=review['findings']
    allowed={'research_question','hypothesis','equations','variables','data','methodology','sample_size',
             'statistical_tests','reported_results','execution_costs','biases','replications'}
    if not isinstance(findings,dict) or set(findings)-allowed:raise ValueError('Unknown paper finding')
    for field,value in findings.items():
        if not isinstance(value,dict) or set(value)!={'interpretation','citation'}:raise ValueError('Findings require citations')
        _text(value['interpretation']);source=_citation(value['citation'],primary)
        if field in {'equations','data','methodology','sample_size','statistical_tests','execution_costs','replications'} and source['evidence_scope'] not in ('partial_text','full_text_available'):
            raise ValueError('Abstract/metadata cannot establish examined methodology findings')
    criteria=review['criteria'];scored={}
    if not isinstance(criteria,dict) or set(criteria)-set(WEIGHTS):raise ValueError('Unknown rubric category')
    for category,maximum in WEIGHTS.items():
        item=criteria.get(category)
        if item is None:
            scored[category]={'points':0,'status':'unknown','reason':'No reviewed evidence supplied'};continue
        if not isinstance(item,dict) or set(item)!={'points','reason','citation'}:raise ValueError('Scores require evidence and rationale')
        if type(item['points']) is not int or not 0<=item['points']<=maximum:raise ValueError('Rubric points exceed category budget')
        _text(item['reason']);source=_citation(item['citation'],primary,category=='independent_replication')
        if category!='falsifiability' and item['points'] and source['evidence_scope'] not in ('partial_text','full_text_available'):
            raise ValueError('Abstract/metadata cannot support methodology, robustness or execution scoring')
        scored[category]={**item,'status':'reviewer_assessment_not_semantically_verified'}
    periods=review['data_periods']
    if not isinstance(periods,list) or len(periods)>10:raise ValueError('Invalid paper data periods')
    for period in periods:
        if not isinstance(period,dict) or set(period)!={'start','end','citation'}:raise ValueError('Period needs cited start/end')
        if date.fromisoformat(period['start'])>date.fromisoformat(period['end']):raise ValueError('Reversed paper period')
        _citation(period['citation'],primary)
    score=sum(item['points'] for item in scored.values())
    assessment={**review,'criteria':scored,'score':score,'maximum':100,
                'priority_thresholds':thresholds,
                'priority':'high' if score>=thresholds['high'] else 'additional_review' if score>=thresholds['additional_review'] else 'low',
                'scope':'selected_passages_only','replication_verified':False,
                'independent_validation_required':True,'unknown_findings':sorted(allowed-set(findings))}
    return papers._store({**primary,'parent':identifier,'scientific_assessment':assessment})


def overlap(identifier,start,end):
    """Compare declared date ranges only; never inspect reserved price observations."""
    lo,hi=date.fromisoformat(start),date.fromisoformat(end)
    if lo>hi:raise ValueError('Reversed experiment dates')
    periods=papers.get(identifier).get('scientific_assessment',{}).get('data_periods',[])
    return {'period_overlap':any(date.fromisoformat(p['start'])<=hi and date.fromisoformat(p['end'])>=lo for p in periods) if periods else None,
            'independent_evidence_certified':False,'basis':'reviewer-declared cited periods; not a dataset identity check'}
