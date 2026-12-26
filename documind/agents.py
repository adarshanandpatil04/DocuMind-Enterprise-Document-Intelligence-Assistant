"""Grounded research workflow built from specialised, auditable stages."""
import re
from .rag import retrieve, _generate


def plan_research(question):
    """Split compound questions into focused evidence searches deterministically."""
    q=re.sub(r"\s+", " ", question).strip()
    parts=re.split(r"\s+(?:and|also|;|\?|,\s*(?=what|how|why|when|where|which))\s+",q,flags=re.I)
    queries=[]
    for part in parts:
        part=part.strip(" ?.,;")
        if len(part)>=8 and part.casefold() not in {x.casefold() for x in queries}: queries.append(part)
    if not queries: queries=[q]
    return queries[:5]


def _verify_citations(answer, sources):
    valid={(s["document"],str(s["page"])) for s in sources}
    citations=re.findall(r"\[([^\],]+),\s*page\s*(\d+)\]",answer,re.I)
    invalid=[{"document":d.strip(),"page":p} for d,p in citations if (d.strip(),p) not in valid]
    return {"valid_citations":len(citations)-len(invalid),"invalid_citations":invalid,
            "has_sources":bool(sources),"status":"review_required" if invalid or not citations else "citation_refs_verified"}


def run_research(question, store, user, names=None, semantic=None):
    plan=plan_research(question)
    collected=[]
    for subquery in plan:
        collected.extend(retrieve(subquery,store,user,names,use_hyde=False,rerank=False,semantic=semantic))
    # Deduplicate passages while preserving the best score and source identity.
    unique={}
    for item in collected:
        key=(item["document"],item["page"],item["text"])
        if key not in unique or item["score"]>unique[key]["score"]: unique[key]=item
    sources=sorted(unique.values(),key=lambda x:x["score"],reverse=True)[:12]
    answer=_generate(question,sources)
    verification=_verify_citations(answer,sources)
    return {"plan":plan,"answer":answer,"sources":[{"document":s["document"],"page":s["page"],"text":s["text"],"score":s["score"]} for s in sources],
            "verification":verification,
            "workflow":"Planner → parallel-style evidence retrieval per subquestion → grounded synthesis → citation reference check",
            "limitations":"Specialist stages are deterministic workflows, not independent autonomous LLM agents. Citation checking validates document/page references against retrieved passages; it does not prove every claim is entailed."}
