from documind.features import extract_key_info, compare_documents, build_knowledge_graph
def sample(name,text):
    return {"name":name,"page_text":[(1,text)],"chunk_data":[]}
def test_extract_dates():
    d=sample("a","Deadline is Jan 12, 2027. Fee ₹5,000.")
    r=extract_key_info([d])["a"]
    assert r["dates"] and r["money_or_amounts"]
def test_compare_needs_two():
    assert "at least two" in compare_documents([sample("a","hello")])
def test_graph():
    g=build_knowledge_graph([sample("a","Acme Corporation signed the contract.")])
    assert g["entities"]
