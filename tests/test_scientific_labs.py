import pytest
import core
from scientific_labs import selected,validate_origin


def test_laboratory_schedule_and_origin():
    cfg={'scientific_labs':True,'scientific_v42':True,'scientific_v41':True,'v4_pipeline':True,'max_attempts':1}
    assert [selected({**cfg,'campaign_iteration':n},1) for n in range(3)]==['A','B','C']
    with pytest.raises(ValueError):validate_origin('C',{'origin':'original_agent'})
    with pytest.raises(ValueError):selected({'scientific_labs':True},1)


@pytest.mark.parametrize('scientific_contract',[False,True])
def test_laboratories_full_demo_resume_replay_streamlit(tmp_path,monkeypatch,scientific_contract):
    import paper_evidence
    monkeypatch.setattr(paper_evidence,'fetch',lambda *a:pytest.fail('network'))
    from demo_scientific_labs import demonstrate
    result=demonstrate(tmp_path/'labs',scientific_contract=scientific_contract)
    assert result['cycles']==3 and result['paused_after_cycles']==1
    assert result['simulated_calls']==['A','B','C'] and result['replay']['passed']
    assert not result['holdout']
    contracts=result['monitor']['scientific']
    assert {r['laboratory'] for r in contracts}=={'A','B','C'}
    assert len({r['formula_id'] for r in contracts})==3
    assert len({r['hypothesis_id'] for r in contracts})==3
    assert result['monitor']['variants']==18
    assert sum(e['state']=='VAULT' for e in result['monitor']['events'])==3
    from discovery_v4 import training_memory
    for record in contracts:
        records=training_memory(record['dataset_hash'],record['laboratory'])
        assert len(records)==1
        assert records[0]['hypothesis']['mathematical_family']==record['hypothesis']['mathematical_family']
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string('from campaign_page import _render_campaign_monitor\n_render_campaign_monitor('+repr(result['campaign'])+')').run(timeout=60)
    assert not app.exception
    assert any('laboratory' in element.value for element in app.json)


def test_parameter_copy_cannot_count_as_another_laboratory():
    from scientific_research import preregister,demo_hypothesis
    from discovery_v4 import scientific_demo_specs
    cfg={**core.DEFAULTS,'scientific_v42':True,'research_laboratory':'A'}
    formula=scientific_demo_specs(1,'trend',[])['trend']['formula']
    preregister('a',1,demo_hypothesis(),formula,cfg,'data')
    formula['threshold']=2
    with pytest.raises(ValueError,match='Another laboratory'):
        preregister('b',1,demo_hypothesis(),formula,{**cfg,'research_laboratory':'B'},'data')
