from documind.agents import plan_research, _verify_citations


def test_planner_splits_compound_questions():
    plan=plan_research("What are the deadlines and what are the responsibilities?")
    assert len(plan)>=2


def test_citation_checker_flags_unknown_source_page():
    sources=[{"document":"Guide.pdf","page":3}]
    result=_verify_citations("Supported [Guide.pdf, page 3]. Unsupported [Other.pdf, page 9].",sources)
    assert result["valid_citations"]==1
    assert result["invalid_citations"]==[{"document":"Other.pdf","page":"9"}]
