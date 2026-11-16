import copy
import json
import pytest
import paper_evidence as papers
from paper_assessment import assess,overlap


def source(scope='full_text_available',identifier='10.1234/fixture'):
    import hashlib
    text='Synthetic methods: causal lagged returns; sample 2000-01-01 through 2010-12-31; costs remain uncertain.'
    raw=papers._store({'identifier':identifier,'doi':identifier,'title':'Synthetic source','authors':['Fixture'],
        'url':'','provider':'synthetic_fixture','text':text,'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
        'evidence_scope':scope,'review':None})
    return papers.examine(raw,text,'Fixture method only.','No empirical evidence.','test')


def review(identifier):
    citation={'source_id':identifier,'passage':papers.get(identifier)['review']['passage']}
    return {'relation':'adaptation','differences':'Different instrument and execution policy.',
        'reviewer':'fixture','criteria':{'falsifiability':{'points':20,'reason':'Predefined testable null.','citation':citation}},
        'data_periods':[{'start':'2000-01-01','end':'2010-12-31','citation':citation}],
        'limitations':'Synthetic rubric fixture only.','findings':{'methodology':{'interpretation':'Test conditional returns.','citation':citation}}}


def test_rubric_unknowns_dates_and_immutable_versions():
    original=source();raw=review(original);new=assess(original,raw)
    record=papers.get(new)['scientific_assessment']
    assert record['score']==20 and record['priority']=='low'
    assert record['criteria']['economics']['status']=='unknown'
    assert not record['replication_verified'] and 'sample_size' in record['unknown_findings']
    assert 'scientific_assessment' not in papers.get(original)
    assert overlap(new,'2010-01-01','2011-01-01')['period_overlap'] is True
    assert overlap(new,'2025-01-01','2025-12-31')['period_overlap'] is False
    assert overlap(original,'2025-01-01','2025-12-31')['period_overlap'] is None
    assert not overlap(new,'2025-01-01','2025-12-31')['independent_evidence_certified']


def test_scores_require_examined_passages_and_independent_identity():
    original=source('abstract');raw=review(original)
    raw['criteria']['statistics']={'points':20,'reason':'Claimed robustness.','citation':raw['criteria']['falsifiability']['citation']}
    with pytest.raises(ValueError,match='Abstract'):assess(original,raw)
    original=source();raw=review(original);raw['criteria']['independent_replication']=copy.deepcopy(raw['criteria']['falsifiability'])
    raw['criteria']['independent_replication']['points']=10
    with pytest.raises(ValueError,match='not independent'):assess(original,raw)
    raw=review(original);raw['criteria']['falsifiability']['citation']['passage']='Invented methodology never examined in this paper.'
    with pytest.raises(ValueError,match='examined passage'):assess(original,raw)


def test_academic_score_orders_sources_without_validation_feedback():
    from research_policy import plan
    first=source(identifier='10.1234/first');second=source(identifier='10.1234/second')
    scored=assess(second,review(second))
    tasks=plan({'scientific_max_hypotheses':2,'research_allocation':[100,0,0],
                'scientific_source_ids':[first,scored]})['tasks']
    assert tasks[0]['source_ids']==[scored] and tasks[0]['academic_priority']==20
    assert tasks[1]['source_ids']==[first]


def test_openalex_bounded_lookup_and_crossref_identity():
    calls=[]
    def loader(url):
        calls.append(url)
        if 'search=' in url:return json.dumps({'results':[{'id':'https://openalex.org/W123','title':'Fixture','doi':'https://doi.org/10.1234/test'}]}).encode()
        if 'openalex' in url:return json.dumps({'id':'https://openalex.org/W123','doi':'https://doi.org/10.1234/test'}).encode()
        return json.dumps({'message':{'DOI':'10.1234/test','title':['Fixture'],'author':[{'family':'Test'}],
                'published':{'date-parts':[[2020,3]]},'type':'journal-article'}}).encode()
    from academic_retrieval import discover
    result=discover('openalex','causal intraday return dependence',limit=1,loader=loader)
    record=papers.get(result[0])
    assert len(calls)==3 and record['discovery_identifier']=='W123'
    assert record['publication_date_parts']==[[2020,3]] and record['peer_review_status']=='unknown'
    assert discover('openalex','causal intraday return dependence',limit=1,loader=lambda u:pytest.fail('repeat'))==result
    with pytest.raises(ValueError):papers.import_identifier('openalex','https://localhost/secret',loader)


def test_paper_actions_reject_implicit_identity_or_unknown_fields():
    from academic_retrieval import paper_request
    with pytest.raises(ValueError):paper_request({'action':'attach','source_id':'x','pdf':'x','identity_attested':1})
    with pytest.raises(ValueError):paper_request({'action':'search','provider':'ssrn','query':'returns','limit':100,'full_text':False})
    with pytest.raises(ValueError):paper_request({'action':'evaluate_python','code':'bad'})
