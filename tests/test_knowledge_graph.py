from documind.knowledge_graph import build_graph, search_graph


def test_graph_preserves_document_page_evidence_and_persists(tmp_path):
    docs=[{"name":"Policy.pdf","page_text":[(2,"Acme Corporation works with Northwind Labs. Acme Corporation manages the annual review process.")]}]
    path=tmp_path/"graph.sqlite3"
    graph=build_graph(docs,path)
    assert any(e["name"]=="Acme Corporation" and {"document":"Policy.pdf","page":2} in e["sources"] for e in graph["entities"])
    assert any(r["type"]=="co_mentioned_in_sentence" and r["evidence"][0]["page"]==2 for r in graph["relations"])
    assert path.exists()


def test_graph_search_returns_related_nodes_and_edges():
    graph=build_graph([{"name":"A.docx","page_text":[(1,"Acme Corporation partners with Northwind Labs on compliance.")]}])
    result=search_graph(graph,"Acme Corporation")
    assert result["entities"]
    assert all("evidence" in relation for relation in result["relations"])


def test_graph_retrieval_expands_query_with_entities(tmp_path):
    from documind.rag import graph_retrieve
    class Store:
        root=tmp_path
        def __init__(self): self.queries=[]
        def retrieve(self,query,user,names=None,top_k=6,semantic=None):
            self.queries.append(query)
            return [{"document":"Policy.pdf","page":1,"text":"Evidence about Acme Corporation.","score":0.8,"retrieval_mode":"BM25"}]
    store=Store()
    docs=[{"name":"Policy.pdf","page_text":[(1,"Acme Corporation provides services for Northwind Labs.")]}]
    graph_retrieve("Acme Corporation",store,{"username":"u","role":"member"},docs)
    assert len(store.queries)==2
    assert "Northwind Labs" in store.queries[1]
