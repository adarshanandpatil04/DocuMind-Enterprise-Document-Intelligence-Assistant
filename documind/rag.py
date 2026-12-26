import os, time, re
from functools import lru_cache
from .config import settings
def _hy_de(query):
    """Generate a hypothetical retrieval passage when an LLM is configured.

    The generated passage is used only to find evidence; it is never shown as
    the factual answer. Without an LLM, use a clearly labelled lexical fallback.
    """
    if settings.llm == "gemini" and settings.gemini_key:
        try:
            import google.generativeai as genai
            genai.configure(api_key=settings.gemini_key)
            model=genai.GenerativeModel(settings.gemini_model)
            prompt=("Write a short hypothetical passage that could answer this question. "
                    "Do not claim it is factual; it is only a retrieval aid. Question: "+query)
            return model.generate_content(prompt).text or query
        except Exception:
            pass
    if settings.llm == "ollama":
        try:
            import requests
            prompt="Write a short hypothetical passage that could answer this question for document retrieval only: "+query
            response=requests.post(settings.ollama_url+"/api/generate",json={"model":settings.ollama_model,"prompt":prompt,"stream":False},timeout=45)
            response.raise_for_status()
            return response.json().get("response") or query
        except Exception:
            pass
    return query+" key details definitions requirements dates responsibilities"

@lru_cache(maxsize=2)
def _cross_encoder(model_name):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(model_name)
def contextualize(query, history=None):
    """Extend short or referring follow-ups with the previous question."""
    if history and (len(query.split())<=5 or re.search(r"\b(it|its|they|them|their|that|those|these|he|she)\b",query,re.I)):
        return history[-1]["question"]+" "+query
    return query

@lru_cache(maxsize=1)
def _llama(path):
    from llama_cpp import Llama
    return Llama(model_path=path,n_ctx=4096,verbose=False)

def _generate(query, passages, history=None):
    if not passages: return _extractive(query,passages)
    context="\n\n".join(f"[{p['document']} p.{p['page']}] {p['text']}" for p in passages)
    asked="; ".join(h["question"] for h in (history or [])[-3:])
    if asked: query=f"{query} (earlier questions, for context only: {asked})"
    if settings.llm=="llamacpp":
        try:
            prompt=f"[INST] Answer only from the evidence. Cite [document, page N]. Say if evidence is insufficient.\nQuestion: {query}\nEvidence:\n{context[:9000]} [/INST]"
            return _llama(os.environ["LLAMA_MODEL_PATH"])(prompt,max_tokens=400,temperature=0)["choices"][0]["text"].strip()
        except Exception:
            return _extractive(query,passages)
    if settings.llm=="gemini" and settings.gemini_key:
        try:
            import google.generativeai as genai
            genai.configure(api_key=settings.gemini_key)
            model=genai.GenerativeModel(settings.gemini_model)
            prompt=("Answer only using the evidence below. If evidence is insufficient, say so. "
                    "Cite every factual claim as [document, page]. Do not invent details.\n\n"
                    f"Question: {query}\nEvidence:\n{context}")
            return model.generate_content(prompt).text
        except Exception as e:
            return "Gemini integration failed; extractive fallback follows. "+_extractive(query,passages)
    if settings.llm=="ollama":
        try:
            import requests
            prompt=f"Answer only from evidence. Cite [document, page]. Say when evidence is insufficient.\nQuestion: {query}\nEvidence:\n{context}"
            r=requests.post(settings.ollama_url+"/api/generate",json={"model":settings.ollama_model,"prompt":prompt,"stream":False},timeout=90)
            r.raise_for_status(); return r.json().get("response","")
        except Exception:
            pass
    return _extractive(query,passages)
def _extractive(query,passages):
    if not passages:return "I couldn't find relevant evidence in the selected documents. Please upload a relevant document or rephrase the question."
    q=set(re.findall(r"\w+",query.lower()))
    scored=[]
    for p in passages:
        sentences=re.split(r"(?<=[.!?])\s+",p["text"])
        for s in sentences:
            score=len(q & set(re.findall(r"\w+",s.lower())))
            if score: scored.append((score,s,p))
    scored.sort(key=lambda x:x[0],reverse=True)
    if not scored:return "The selected documents do not provide enough matching evidence to answer confidently."
    chosen=scored[:5]
    return "Based on the retrieved passages:\n\n"+"\n\n".join(f"- {s.strip()} [{p['document']}, page {p['page']}]" for _,s,p in chosen)
def retrieve(query,store,user,names=None,use_hyde=False,rerank=False,semantic=None):
    q=_hy_de(query) if use_hyde else query
    items=store.retrieve(q,user,names,top_k=12 if rerank else 6,semantic=semantic)
    # Optional cross-encoder reranking when installed.
    if rerank and items:
        try:
            model=_cross_encoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
            scores=model.predict([(query,x["text"]) for x in items])
            items=[x for _,x in sorted(zip(scores,items),key=lambda z:z[0],reverse=True)[:6]]
        except Exception: items=items[:6]
    return items
def answer_question(query,store,user,names=None,use_hyde=False,rerank=False,semantic=None,use_graph=False,docs=None,history=None):
    start=time.time()
    asked=query
    query=contextualize(query,history)
    passages=(graph_retrieve(query,store,user,docs or [],names,semantic) if use_graph else retrieve(query,store,user,names,use_hyde,rerank,semantic))
    if use_graph and rerank and passages:
        try:
            model=_cross_encoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
            scores=model.predict([(query,item["text"]) for item in passages])
            passages=[item for _,item in sorted(zip(scores,passages),key=lambda pair:pair[0],reverse=True)[:6]]
        except Exception:
            pass
    answer=_generate(asked,passages,history)
    evidence="Strong" if passages and passages[0]["score"]>.55 else ("Moderate" if passages else "Insufficient")
    sources=[{"document":p["document"],"page":p["page"],"text":p["text"],"score":p["score"]} for p in passages]
    mode = passages[0].get("retrieval_mode", "BM25") if passages else ("BM25" if not use_hyde else "BM25 query expansion")
    if use_graph and passages: mode += " + knowledge-graph expansion"
    if rerank and passages: mode += " + cross-encoder (if available)"
    return answer,sources,{"latency":time.time()-start,"mode":mode,"evidence":evidence}


def graph_retrieve(query, store, user, docs, names=None, semantic=None, top_k=6):
    """Blend ordinary retrieval with query expansion from evidence-linked graph nodes."""
    from .knowledge_graph import build_graph, search_graph
    scoped=[d for d in docs if names is None or d["name"] in set(names)]
    graph=build_graph(scoped, db_path=store.root/"knowledge_graph.sqlite3")
    matches=search_graph(graph,query,limit=8)
    entity_names=[item["name"] for item in matches["entities"]]
    matched_ids={item["id"] for item in matches["entities"]}
    for edge in matches["relations"]:
        for key in ("source","target"):
            if edge[key] not in matched_ids:
                connected=next((e["name"] for e in graph["entities"] if e["id"]==edge[key]),None)
                if connected: entity_names.append(connected); matched_ids.add(edge[key])
    base=store.retrieve(query,user,names,top_k=top_k,semantic=semantic)
    if not entity_names: return base
    expanded=store.retrieve(query+" "+" ".join(entity_names[:12]),user,names,top_k=top_k,semantic=semantic)
    merged={}
    for item in base+expanded:
        key=(item["document"],item["page"],item["text"])
        if key not in merged or item["score"]>merged[key]["score"]: merged[key]=item
    return sorted(merged.values(),key=lambda x:x["score"],reverse=True)[:top_k]
