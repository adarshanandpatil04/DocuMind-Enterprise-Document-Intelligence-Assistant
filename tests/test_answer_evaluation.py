import json
from documind import evaluation


class FakeStore:
    def retrieve(self, query, user, names=None, top_k=6, semantic=None):
        return [{"document":"Guide.pdf","page":2,"text":"The payment period is thirty days.","score":1.0}]


def test_answer_evaluation_uses_reviewed_reference_and_reports_transparent_metrics(monkeypatch):
    monkeypatch.setattr(evaluation, "_normalised_terms", evaluation._normalised_terms, raising=False)
    import documind.rag
    monkeypatch.setattr(documind.rag, "retrieve", lambda *a, **k: FakeStore().retrieve("",{}))
    monkeypatch.setattr(documind.rag, "_generate", lambda q, p: "The payment period is thirty days. [Guide.pdf, page 2]")
    payload={"question":"What is the payment period?","expected_answer":"The payment period is thirty days.","expected_citations":[{"document":"Guide.pdf","page":2}]}
    result=evaluation.evaluate_answers((json.dumps(payload)+"\n").encode(),FakeStore(),{"username":"reader","role":"member"})
    assert result["mean_token_f1"] > 0.9
    assert result["expected_citation_recall"] == 1.0


def test_claim_annotation_metrics_and_citation_check():
    import json
    from documind.evaluation import evaluate_claim_annotations
    class Store:
        def retrieve(self, question, user, names=None, top_k=8):
            return [{"document": "Policy.pdf", "page": 2, "text": "Payment is due in 30 days."}]
    payload = {
        "question": "When is payment due?",
        "claims": [
            {"claim": "Payment is due in 30 days.", "verdict": "supported", "citations": [{"document": "Policy.pdf", "page": 2}]},
            {"claim": "Payment is due in 60 days.", "verdict": "unsupported", "citations": [{"document": "Policy.pdf", "page": 9}]},
            {"claim": "Late fee applies.", "verdict": "uncertain", "citations": []}
        ]
    }
    result = evaluate_claim_annotations((json.dumps(payload) + "\n").encode(), Store(), {"username": "tester"})
    assert result["claims_reviewed"] == 3
    assert result["human_review_support_rate"] == 0.5
    assert result["citation_reference_recall"] == 0.5
