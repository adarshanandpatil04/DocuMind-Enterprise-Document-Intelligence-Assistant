from documind.features import compare_document_content, detect_contradictions


def test_content_comparison_reports_added_and_removed_lines():
    docs=[{"name":"old.pdf","page_text":[(1,"Payment: 30 days\nTerm: one year")]},
          {"name":"new.pdf","page_text":[(1,"Payment: 45 days\nTerm: one year")]}]
    result=compare_document_content(docs)
    assert result["change_count"] == 1
    assert result["changes"][0]["change"] == "replace"


def test_contradiction_candidates_keep_both_source_pages():
    docs=[{"name":"A.pdf","page_text":[(2,"Payment period: 30 days")]},
          {"name":"B.pdf","page_text":[(4,"Payment period: 45 days")]}]
    result=detect_contradictions(docs)
    assert result["candidate_count"] == 1
    assert {x["page"] for x in result["candidates"][0]["values"]} == {2,4}
