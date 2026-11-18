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


def test_windows_bom_review_request_preserves_scientific_text(tmp_path,monkeypatch,capsys):
    import research_cli
    original=source();record=papers.get(original)
    request={'action':'review','source_id':record['parent'],'passage':record['text'],
             'methodology':'Hipótesis de reversión condicional.','limitations':'Sin validación independiente.','reviewer':'fixture'}
    path=tmp_path/'request.json';path.write_text(json.dumps(request,ensure_ascii=False),encoding='utf-8-sig')
    monkeypatch.setattr(research_cli,'configure',lambda workspace:tmp_path)
    research_cli.main(['paper','--workspace',str(tmp_path),'--paper-request',str(path)])
    identifier=json.loads(capsys.readouterr().out)
    assert papers.get(identifier)['review']['methodology_examined']==request['methodology']


@pytest.mark.parametrize('automatic_search',[False,True])
def test_model_passage_review_binds_exact_evidence_before_backtest(tmp_path,monkeypatch,automatic_search):
    import numpy as np
    import pandas as pd
    import core
    import discovery_v4
    from google import genai
    from types import SimpleNamespace
    from research_fixtures import scientific_proposals
    candidate=papers.get(source())['parent']
    raw=scientific_proposals()['A'][0]
    raw['research_lab']='C';raw['hypothesis'].update(origin='paper_extrapolation',sources=[candidate])
    raw['source_review']={'source_id':candidate,'passage':papers.get(candidate)['text'],
        'methodology':'Evaluate lagged returns from this selected synthetic passage.',
        'limitations':'Synthetic evidence only; no empirical NQ profitability.',
        'relation':'derived_hypothesis','differences':'Different signal and synthetic dataset.'}
    if automatic_search:
        import academic_retrieval, research_sources
        xml=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2501.12345v1</id><title>Synthetic fixture</title><author><name>Fixture</name></author><summary>Synthetic abstract, not empirical evidence.</summary></entry></feed>'
        monkeypatch.setattr(papers,'fetch',lambda url:xml)
        monkeypatch.setattr(academic_retrieval,'download',lambda url:b'%PDF-fixture')
        monkeypatch.setattr(research_sources,'read_pdf',lambda *a,**kw:{'text':raw['source_review']['passage']*3,'pages_read':1,'total_pages':1,'truncated':False})
    calls=[]
    class Client:
        def __init__(self,**kw):self.models=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def generate_content(self,**kw):
            assert 'Academic review profile' in kw['contents']
            if automatic_search:
                selected=next(i for i,r in papers.catalog() if r.get('pdf_identity')=='official_versioned_arxiv_endpoint' and not r.get('review'))
                raw['source_review']['source_id']=selected;raw['hypothesis']['sources']=[selected]
            calls.append(1);return SimpleNamespace(text=json.dumps(raw))
    monkeypatch.setattr(genai,'Client',Client);monkeypatch.setenv('GEMINI_API_KEY','fixture')
    x=20000+np.random.default_rng(52).normal(0,3,1800).cumsum()
    data=tmp_path/'synthetic.csv'
    pd.DataFrame({'Open':x,'High':x+4,'Low':x-4,'Close':x},index=pd.date_range('2025-01-01',periods=len(x),freq='15min',tz='UTC')).to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_v42':True,'scientific_labs':True,
         'proposal_contract_version':5,'scientific_max_hypotheses':1,'max_attempts':1,'max_requests':1,
         'scientific_candidate_source_ids':[candidate],'allow_synthetic_sources':True,
         'research_policy':'ROBUST_EDGE_FIRST','research_allocation':[100,0,0]}
    if automatic_search:
        cfg.pop('scientific_candidate_source_ids')
        cfg['academic_searches']=[{'provider':'arxiv','query':'causal intraday return dependence','full_text':True}]
    job=core.new_job(data,cfg,'fixture');result=discovery_v4.run(job)
    assert result[0]['base'] and result[0]['stress']
    assert discovery_v4.run(job)==result and len(calls)==1
    bound=result[0]['hypothesis']['sources'][0]
    assert bound!=candidate and papers.get(candidate)['review'] is None
    assert papers.get(bound)['semantic_verification']=='not_verified'
    assert papers.get(bound)['review_origin']=='model_selected_passage'
    assert result[0]['scientific_contract']['paper_training_overlap'][bound]['period_overlap'] is None
    assert not discovery_v4.memory('v4-forward:'+job,'1')


def test_automatic_source_lookup_does_not_retry_unknown_network(monkeypatch):
    import academic_retrieval as retrieval
    from urllib.error import URLError
    calls=[]
    def fail(*a,**kw):calls.append(1);raise URLError('unknown outcome')
    monkeypatch.setattr(retrieval,'discover',fail)
    with pytest.raises(ValueError,match='no automatic resend'):
        retrieval.campaign_source([{'provider':'ssrn','query':'causal futures returns','full_text':False}],0)
    assert len(calls)==1


@pytest.mark.parametrize('payload',['{','{}','{"body": null}'])
def test_malformed_bibliographic_cache_is_an_integrity_error(payload):
    import core,hashlib,time
    url='https://api.crossref.org/works/10.1234/fixture'
    with core.connect() as db:db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',
        ('paper-cache',hashlib.sha256(url.encode()).hexdigest(),payload,time.time()))
    with pytest.raises(papers.PaperIntegrityError,match='Malformed'):
        papers.cached_load(url,lambda u:pytest.fail('network after corrupted cache'))


def test_model_review_rejects_fabricated_quotes_and_abstracts():
    from research_fixtures import scientific_proposals
    candidate=papers.get(source())['parent'];context=papers.candidate_context(candidate)
    raw=scientific_proposals()['A'][0];raw['research_lab']='C'
    raw['hypothesis'].update(origin='paper_extrapolation',sources=[candidate])
    raw['source_review']={'source_id':candidate,'passage':'A fabricated quote absent from the archived evidence.',
        'methodology':'test','limitations':'test','relation':'adaptation','differences':'test'}
    before=len(papers.catalog())
    with pytest.raises(ValueError,match='Passage not present'):papers.bind_generated_review(raw,context,'fixture')
    assert len(papers.catalog())==before
    with pytest.raises(ValueError,match='SOURCE_UNAVAILABLE'):papers.candidate_context(source('abstract'))


@pytest.mark.parametrize('period_state',['unknown','overlap','separate'])
def test_favorable_mock_metrics_cannot_override_paper_period_guard(monkeypatch,period_state):
    import pandas as pd
    import core,engine,v4_lifecycle, research_registry
    original=source();raw=review(original)
    if period_state=='unknown':raw['data_periods']=[]
    reviewed=assess(original,raw)
    start='2005-01-01' if period_state=='overlap' else '2025-01-01'
    frame=pd.DataFrame(index=pd.date_range(start,periods=500,freq='15min',tz='UTC'))
    monkeypatch.setattr(v4_lifecycle,'transition',lambda *a,**kw:None)
    monkeypatch.setattr(research_registry,'upsert_candidate',lambda *a,**kw:'fixture')
    monkeypatch.setattr(research_registry,'record_v4_forward',lambda *a,**kw:None)
    result={'family':'trend','specs':engine.BASE_SPECS,'hypothesis':{'sources':[reviewed]},
            'scientific_contract':{'criteria':{'paper_period_independence_required':True}}}
    def metrics(*a,**kw):
        return {'summary':{'profit_factor':1.5,'trades':1000,'total_pnl_usd':500,'max_drawdown_pct':-1,'status':'OK'}}
    verdict=v4_lifecycle.validate_forward('fixture',1,result,[frame.iloc[:250],frame.iloc[250:]],
        {**core.DEFAULTS,'proposal_contract_version':5},lambda:False,runner=metrics)
    assert verdict['state']==('OOS_FAVORABLE_NO_CERTIFICADA' if period_state=='separate' else 'OOS_RECHAZADA')
    if period_state!='separate':assert 'paper_period_overlap_or_unknown' in verdict['reasons']


def test_corrupt_source_pauses_before_api_or_backtest(tmp_path,monkeypatch):
    import pandas as pd
    import core,discovery_v4,worker
    bad=source()
    with core.connect() as db:db.execute("UPDATE durable_checkpoints SET result_json='{}' WHERE scope='papers-v42' AND operation=?",(bad,))
    data=tmp_path/'synthetic.csv';x=list(range(20000,21800))
    pd.DataFrame({'Open':x,'High':[v+1 for v in x],'Low':[v-1 for v in x],'Close':x},
        index=pd.date_range('2025-01-01',periods=len(x),freq='15min',tz='UTC')).to_csv(data,index_label='datetime')
    cfg={**core.DEFAULTS,'v4_pipeline':True,'scientific_v41':True,'scientific_v42':True,'scientific_labs':True,
         'proposal_contract_version':5,'scientific_source_ids':[bad],'scientific_max_hypotheses':1,
         'research_policy':'ROBUST_EDGE_FIRST','research_allocation':[100,0,0],'max_attempts':1,'max_requests':1}
    monkeypatch.setattr(worker,'gemini_propose',lambda *a,**kw:pytest.fail('API after corruption'))
    job=core.new_job(data,cfg,'fixture')
    assert discovery_v4.run(job)==[] and core.get_job(job)['status']=='PAUSADO'
    with core.connect() as db:assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==0
