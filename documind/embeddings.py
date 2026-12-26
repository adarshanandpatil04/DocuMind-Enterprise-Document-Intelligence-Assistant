"""Optional sentence-transformer embeddings with a persistent SQLite cache."""
import hashlib, json, sqlite3
from pathlib import Path

class EmbeddingCache:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS embeddings (cache_key TEXT PRIMARY KEY, model TEXT NOT NULL, vector TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")

    @staticmethod
    def key(text, model):
        return hashlib.sha256((model + "\\0" + text).encode("utf-8")).hexdigest()

    def get_many(self, texts, model):
        keys = [self.key(t, model) for t in texts]
        with sqlite3.connect(self.path) as con:
            rows = con.execute(f"SELECT cache_key,vector FROM embeddings WHERE cache_key IN ({','.join('?' for _ in keys)})", keys).fetchall() if keys else []
        return {k: json.loads(v) for k,v in rows}

    def put_many(self, texts, vectors, model):
        rows = [(self.key(t, model), model, json.dumps([float(x) for x in v])) for t,v in zip(texts,vectors)]
        with sqlite3.connect(self.path) as con:
            con.executemany("INSERT OR REPLACE INTO embeddings(cache_key,model,vector) VALUES(?,?,?)", rows)


def cosine_similarity(a, b):
    import math
    na = math.sqrt(sum(x*x for x in a)); nb = math.sqrt(sum(x*x for x in b))
    if not na or not nb: return 0.0
    return sum(x*y for x,y in zip(a,b))/(na*nb)


def encode_cached(texts, model_name, cache_path, encoder=None):
    """Return vectors; loads SentenceTransformer lazily unless a test encoder is supplied."""
    cache = EmbeddingCache(cache_path)
    found = cache.get_many(texts, model_name)
    missing = list(dict.fromkeys(t for t in texts if cache.key(t, model_name) not in found))
    if missing:
        if encoder is None:
            from sentence_transformers import SentenceTransformer
            encoder = SentenceTransformer(model_name, device="cpu")
        vectors = encoder.encode(missing, normalize_embeddings=False, show_progress_bar=False)
        cache.put_many(missing, vectors, model_name)
        found.update({cache.key(t, model_name): [float(x) for x in v] for t,v in zip(missing,vectors)})
    return [found[cache.key(t, model_name)] for t in texts]
