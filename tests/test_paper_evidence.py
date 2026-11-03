import json
import pytest
import core
import paper_evidence as papers
from scientific_research import validate_hypothesis,demo_hypothesis,preregister
from discovery_v4 import scientific_demo_specs


def crossref(url):
    assert url.startswith('https://api.crossref.org/works/')
    return json.dumps({'message':{'DOI':'10.2139/ssrn.12345','title':['Synthetic test source'],
        'author':[{'given':'Test','family':'Author'}],
        'abstract':'Conditional lagged return covariance is estimated using prior observations only.'}}).encode()


def test_ssrn_metadata_review_and_deduplication():
    first=papers.import_identifier('ssrn','12345',crossref)
    assert first==papers.import_identifier('doi','10.2139/ssrn.12345',crossref)
    record=papers.get(first)
    assert record['evidence_scope']=='abstract' and record['review'] is None
    with pytest.raises(ValueError):papers.evidence([first])
    reviewed=papers.examine(first,record['text'],'Estimate conditional covariance.','Not validated on NQ.','test reviewer')
    assert papers.get(reviewed)['review']['scope']=='selected_passage_only'
    assert papers.get(first)['review'] is None
    raw=demo_hypothesis();raw.update(origin='paper_extrapolation',sources=[reviewed])
    assert validate_hypothesis(raw,papers.evidence([reviewed]))['origin']=='paper_extrapolation'
    with pytest.raises(ValueError):validate_hypothesis(raw,[])
    with pytest.raises(ValueError):papers.examine(first,'a fabricated passage not in the source','method','limits','reviewer')


def test_arxiv_version_and_untrusted_inputs():
    xml=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2501.12345v2</id><title>Fixture</title><author><name>Test Author</name></author><summary>Synthetic abstract with no empirical claims.</summary></entry></feed>'''
    identifier=papers.import_identifier('arxiv','2501.12345',lambda url:xml)
    assert papers.get(identifier)['identifier']=='2501.12345v2'
    with pytest.raises(ValueError):papers.import_identifier('arxiv','2501.12345v1',lambda url:xml)
    with pytest.raises(ValueError):papers.import_identifier('arxiv','https://localhost/secrets',lambda u:pytest.fail('network'))
    with pytest.raises(ValueError):papers.import_identifier('arxiv','2501.99999',lambda u:b'<!DOCTYPE x>'+xml)
    with pytest.raises(ValueError):papers.fetch('http://127.0.0.1/')


def test_source_integrity_and_partial_pdf(tmp_path,monkeypatch):
    identifier=papers.import_identifier('ssrn','12345',crossref)
    path=tmp_path/'fixture.pdf';path.write_bytes(b'%PDF-fixture')
    import research_sources
    monkeypatch.setattr(research_sources,'read_pdf',lambda p:{'text':'Partial methods from a synthetic PDF passage.','pages_read':1,'total_pages':10,'truncated':True})
    with pytest.raises(ValueError):papers.attach_pdf(identifier,path)
    attached=papers.attach_pdf(identifier,path,identity_attested=True)
    assert papers.get(attached)['evidence_scope']=='partial_text'
    assert 'user_attested' in papers.get(attached)['pdf_identity']
    with core.connect() as db:db.execute("UPDATE durable_checkpoints SET result_json='{}' WHERE scope='papers-v42' AND operation=?",(attached,))
    with pytest.raises(ValueError,match='altered'):papers.get(attached)


def test_dataset_budget_cannot_reset_in_new_campaign():
    cfg={**core.DEFAULTS,'scientific_v42':True,'scientific_max_hypotheses':1}
    formula=scientific_demo_specs(1,'trend',[])['trend']['formula']
    one=preregister('job1',1,demo_hypothesis(),formula,cfg,'same_dataset')
    assert preregister('job1',1,demo_hypothesis(),formula,cfg,'same_dataset')==one
    with pytest.raises(RuntimeError,match='budget exhausted'):
        preregister('job2',1,demo_hypothesis(),formula,{**cfg,'seed':43},'same_dataset')
    with pytest.raises(RuntimeError,match='protocol changed'):
        preregister('job3',1,demo_hypothesis(),formula,{**cfg,'scientific_max_hypotheses':2},'same_dataset')


def test_synthetic_sources_explicit_only():
    source=papers.demo_source();raw=demo_hypothesis();raw.update(origin='paper_extrapolation',sources=[source])
    cfg={**core.DEFAULTS,'scientific_v42':True,'scientific_source_ids':[source]}
    formula=scientific_demo_specs(1,'trend',[])['trend']['formula']
    with pytest.raises(ValueError,match='Synthetic'):preregister('j',1,raw,formula,cfg,'data')
    record=preregister('j',1,raw,formula,{**cfg,'allow_synthetic_sources':True},'data')
    assert record['source_evidence'][0]['provider']=='synthetic_fixture'


def test_persistent_lookup_cache_and_tampering():
    first=papers.import_identifier('ssrn','12345',crossref)
    assert papers.import_identifier('ssrn','12345',lambda u:pytest.fail('duplicate network request'))==first
    with core.connect() as db:
        row=db.execute("SELECT operation,result_json FROM durable_checkpoints WHERE scope='paper-cache'").fetchone()
        record=json.loads(row[1]);record['body']='altered'
        db.execute("UPDATE durable_checkpoints SET result_json=? WHERE scope='paper-cache' AND operation=?",(json.dumps(record),row[0]))
    with pytest.raises(ValueError,match='Altered paper cache'):
        papers.import_identifier('ssrn','12345',lambda u:pytest.fail('network after corruption'))


def test_offline_source_audit_does_not_overwrite(tmp_path):
    from paper_audit import audit
    papers.demo_source()
    out=tmp_path/'audit.md'
    result=audit(core.DB,out)
    assert result=={'records':2,'reviewed':1,'integrity':'passed'}
    assert 'synthetic_fixture' in out.read_text(encoding='utf-8')
    with pytest.raises(FileExistsError):audit(core.DB,out)


def test_review_context_is_not_silently_truncated():
    raw=papers.import_identifier('ssrn','12345',crossref)
    source=papers.get(raw)
    reviewed=papers.examine(raw,source['text'],'m'*2000,'l'*2000,'r'*2000)
    with pytest.raises(ValueError,match='prompt budget'):
        papers.prompt_context([reviewed]*3)
