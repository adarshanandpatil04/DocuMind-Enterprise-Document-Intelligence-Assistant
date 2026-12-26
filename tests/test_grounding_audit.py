from documind.evaluation import audit_answer_grounding


def test_grounding_audit_detects_retrieved_citation_and_overlap():
    answer = "Payment is due within thirty days [Policy.pdf, page 2]."
    sources = [{"document": "Policy.pdf", "page": 2, "text": "Payment is due within thirty days of invoice receipt."}]
    result = audit_answer_grounding(answer, sources)
    assert result["sentences_checked"] == 1
    assert result["sentences_needing_review"] == 0
    assert result["details"][0]["status"] == "citation_and_lexical_overlap_found"


def test_grounding_audit_flags_missing_and_uncited_sources():
    answer = "Payment is due within thirty days [Policy.pdf, page 9]. Late fees may apply."
    result = audit_answer_grounding(answer, [{"document": "Policy.pdf", "page": 2, "text": "Payment is due within thirty days."}])
    assert result["uncited_sentences"] == 1
    assert result["details"][0]["status"] == "citation_not_in_retrieved_sources"
    assert result["sentences_needing_review"] == 2


def test_grounding_audit_does_not_claim_semantic_truth():
    result = audit_answer_grounding("The contract is valid [Policy.pdf, page 2].", [
        {"document": "Policy.pdf", "page": 2, "text": "The invoice is payable within 30 days."}
    ])
    assert result["details"][0]["status"] == "low_lexical_support_review"
    assert "not semantic entailment" in result["limitations"]
