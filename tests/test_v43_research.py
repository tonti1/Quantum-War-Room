import copy
import numpy as np
import pytest
import core
import paper_evidence as papers
import academic_retrieval as retrieval


def test_full_text_pinned_extracted_not_reviewed(tmp_path,monkeypatch):
    xml=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2501.12345v1</id><title>Fixture</title><author><name>Test</name></author><summary>Abstract from synthetic fixture only.</summary></entry></feed>'
    source=papers.import_identifier('arxiv','2501.12345v1',lambda u:xml)
    import research_sources
    monkeypatch.setattr(research_sources,'read_pdf',lambda *a,**k:{'text':'Complete synthetic text for extraction test. '*10,'pages_read':2,'total_pages':2,'truncated':False})
    result=retrieval.full_text(source,lambda u:b'%PDF-synthetic')
    record=papers.get(result)
    assert record['review'] is None and record['evidence_scope']=='full_text_available'
    assert retrieval.full_text(source,lambda u:pytest.fail('duplicate fetch'))==result
    with pytest.raises(ValueError):papers.evidence([result])
    with pytest.raises(ValueError):retrieval.download('https://localhost/secret.pdf')
    with pytest.raises(ValueError):retrieval.full_text(papers.demo_source(),lambda u:pytest.fail('network'))


def test_bounded_research_uses_existing_source_cache():
    calls=[]
    def loader(url):
        import json
        calls.append(url)
        if 'query.bibliographic' in url:
            assert 'prefix:10.2139' in url
            return json.dumps({'message':{'items':[{'DOI':'10.2139/ssrn.123','title':['Fixture']}]}}).encode()
        return json.dumps({'message':{'DOI':'10.2139/ssrn.123','title':['Fixture'],'author':[{'family':'Test'}]}}).encode()
    result=retrieval.discover('ssrn','quantitative volatility',loader=loader)
    assert result==retrieval.discover('ssrn','quantitative volatility',loader=lambda u:pytest.fail('repeat'))
    assert len(calls)==2 and papers.get(result[0])['evidence_scope']=='metadata_only'


def test_portfolio_rejects_copied_signals_and_operations():
    from portfolio_research import prepare
    rng=np.random.default_rng(11);records=[]
    for n,op in enumerate(('mean','std','diff')):
        records.append({'id':str(n),'mathematical_family':str(n),'formula':{'version':4,'threshold':.3,'expression':{'op':op,'window':20,'args':[{'op':'field','name':'Close'}]}},
                        'daily':{str(i):float(x) for i,x in enumerate(rng.normal(size=100))},
                        'signals':{str(i):int(x) for i,x in enumerate(rng.choice([-1,0,1],size=500))},
                        'trades':[[str(n)+':'+str(i),str(i),1] for i in range(20)]})
    assert prepare(records)['ready']
    copied=copy.deepcopy(records);copied[1]['signals']=copied[0]['signals'];copied[1]['trades']=copied[0]['trades']
    result=prepare(copied)
    assert not result['ready'] and 'signal_dependence' in result['reasons'] and 'operation_overlap' in result['reasons']


def test_three_labs_nested_demo_and_streamlit(tmp_path):
    from demo_scientific_labs import demonstrate
    result=demonstrate(tmp_path/'demo',nested=True)
    assert result['cycles']==3 and result['simulated_calls']==['A','B','C']
    assert result['replay']['passed'] and not result['holdout']
    assert result['monitor']['variants']==54
    with core.connect() as db:assert db.execute('SELECT count(*) FROM experiment_manifests').fetchone()[0]==228
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string('from campaign_page import _render_campaign_monitor\n_render_campaign_monitor('+repr(result['campaign'])+')').run(timeout=60)
    assert not app.exception
