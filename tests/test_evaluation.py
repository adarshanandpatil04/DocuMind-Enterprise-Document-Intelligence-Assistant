import json
from documind.evaluation import evaluate_file

class FakeStore:
    def retrieve(self, question, user, top_k=5):
        return [
            {"document":"policy.pdf","page":3,"text":"Employees must submit claims within 30 days."},
            {"document":"guide.pdf","page":1,"text":"Claims are reviewed by finance."},
        ][:top_k]

def test_evaluation_reports_recall_mrr_citation_and_latency():
    row={"question":"claim deadline","expected_keywords":["30 days","claims"],"expected_document":"policy.pdf","expected_page":3}
    result=evaluate_file((json.dumps(row)+"\n").encode(),FakeStore(),{"username":"u","role":"member"})
    assert result["keyword_recall"] == 1.0
    assert result["document_recall_at_k"] == 1.0
    assert result["mrr"] == 1.0
    assert result["citation_page_accuracy"] == 1.0
    assert result["average_retrieval_latency_seconds"] is not None
