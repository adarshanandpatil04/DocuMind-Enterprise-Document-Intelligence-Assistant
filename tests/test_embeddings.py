from documind.embeddings import EmbeddingCache, encode_cached, cosine_similarity

class FakeEncoder:
    def __init__(self): self.calls = []
    def encode(self, texts, **kwargs):
        self.calls.append(list(texts))
        return [[len(t), sum(map(ord,t)) % 17, 1] for t in texts]

def test_embedding_cache_persists_vectors(tmp_path):
    encoder = FakeEncoder(); path = tmp_path / "cache.sqlite3"
    first = encode_cached(["alpha", "beta"], "fake-v1", path, encoder)
    second = encode_cached(["alpha", "beta"], "fake-v1", path, encoder)
    assert first == second
    assert len(encoder.calls) == 1

def test_embedding_cache_only_encodes_missing_items(tmp_path):
    encoder = FakeEncoder(); path = tmp_path / "cache.sqlite3"
    encode_cached(["alpha"], "fake-v1", path, encoder)
    encode_cached(["alpha", "gamma"], "fake-v1", path, encoder)
    assert encoder.calls == [["alpha"], ["gamma"]]

def test_cosine_similarity():
    assert round(cosine_similarity([1,0], [1,0]), 5) == 1
    assert round(cosine_similarity([1,0], [0,1]), 5) == 0
