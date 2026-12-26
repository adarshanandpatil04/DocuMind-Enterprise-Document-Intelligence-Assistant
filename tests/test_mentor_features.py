from documind.rag import contextualize
from documind.store import DocumentStore


class Upload:
    name = "policy.txt"
    def getvalue(self): return b"Payment is due within 30 days. Late fees apply after that."


def test_txt_retrieval_and_refusal(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUMIND_DATA_DIR", str(tmp_path))
    from documind.security import init_security
    init_security()
    store, user = DocumentStore(tmp_path), {"username": "admin", "role": "admin"}
    store.add_upload(Upload(), user)
    assert store.retrieve("When is payment due?", user, semantic=False)
    assert store.retrieve("Who painted the Mona Lisa?", user, semantic=False) == []


def test_follow_up_uses_previous_question():
    history = [{"question": "What is the payment deadline?"}]
    assert "payment deadline" in contextualize("Is it extendable?", history)
