import re, json, hashlib
from collections import Counter
def _text(d): return "\n".join(t for _,t in d.get("page_text",[]))
def summarize_documents(docs,style="Executive"):
    out=[]
    for d in docs:
        text=_text(d); sentences=re.split(r"(?<=[.!?])\s+",text)
        # frequency-based extractive summary; no unsupported generative claims
        words=re.findall(r"\w+",text.lower()); freq=Counter(words)
        ranked=[]
        for s in sentences:
            toks=re.findall(r"\w+",s.lower()); score=sum(freq[t] for t in toks if len(t)>3)/(len(toks)+1)
            if s.strip(): ranked.append((score,s.strip()))
        n=4 if style=="Executive" else (12 if style=="Detailed" else 8)
        summary=[s for _,s in sorted(ranked,reverse=True)[:n]]
        out.append(f"## {d['name']}\n"+"\n".join(f"- {s}" for s in summary))
    return "\n\n".join(out) or "No documents selected."
def extract_key_info(docs):
    patterns={"dates":r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b",
              "money_or_amounts":r"(?:₹|\$|USD|INR)\s?[\d,]+(?:\.\d+)?",
              "emails":r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b",
              "percentages":r"\b\d+(?:\.\d+)?%"}
    result={}
    for d in docs:
        t=_text(d); result[d["name"]]={k:sorted(set(re.findall(p,t,re.I))) for k,p in patterns.items()}
    return result
def compare_documents(docs):
    if len(docs)<2:return "Select at least two documents to compare."
    result=[]
    for d in docs:
        t=_text(d); result.append({"document":d["name"],"characters":len(t),"sha256":hashlib.sha256(t.encode()).hexdigest()[:16],"dates":extract_key_info([d])[d["name"]]["dates"]})
    return {"comparison":result,"note":"This structural comparison highlights metadata and date differences. For legally significant version comparison, review the original clauses side by side."}
def detect_conflicts(docs,risk_mode=False):
    out=[]
    for d in docs:
        for page,text in d.get("page_text",[]):
            for line in text.splitlines():
                s=line.strip()
                if risk_mode:
                    if re.search(r"\b(shall|must|required|penalty|liability|indemnif|terminate|confidential|breach|warranty)\b",s,re.I):
                        out.append({"document":d["name"],"page":page,"flag":"Potential risk / obligation clause","text":s[:500]})
                elif re.search(r"\b(must|shall|deadline|effective|expires|期限)\b",s,re.I):
                    out.append({"document":d["name"],"page":page,"flag":"Review for possible inconsistency","text":s[:500]})
    return json.dumps(out[:100],indent=2,ensure_ascii=False) if out else "No candidate clauses were detected by the rule-based scan. This is not proof that no risks or contradictions exist."
def build_knowledge_graph(docs, db_path=None):
    from .knowledge_graph import build_graph
    return build_graph(docs, db_path=db_path)

def compare_document_content(docs):
    """Compare selected document text and report reviewable line-level changes."""
    import difflib
    if len(docs) != 2:
        return {"error": "Select exactly two documents for a content comparison."}
    left, right = docs
    left_lines=[line.strip() for _,text in left.get("page_text",[]) for line in text.splitlines() if line.strip()]
    right_lines=[line.strip() for _,text in right.get("page_text",[]) for line in text.splitlines() if line.strip()]
    matcher=difflib.SequenceMatcher(a=left_lines,b=right_lines,autojunk=False)
    changes=[]
    for tag,i1,i2,j1,j2 in matcher.get_opcodes():
        if tag == "equal": continue
        changes.append({"change":tag,"document_a":left["name"],"document_a_lines":left_lines[i1:i2],
                        "document_b":right["name"],"document_b_lines":right_lines[j1:j2]})
    return {"documents":[left["name"],right["name"]],"change_count":len(changes),"changes":changes[:500],
            "note":"Text-level comparison only. Formatting, layout and meaning may differ without a line change; review original documents before relying on this result."}


def detect_contradictions(docs):
    """Find candidate conflicting values for repeated labels; retain both citations."""
    label_value=re.compile(r"^\s*([A-Za-z][A-Za-z0-9 /_-]{2,55})\s*[:=\-]\s*(.{1,100})\s*$")
    records={}
    for doc in docs:
        for page,text in doc.get("page_text",[]):
            for line in text.splitlines():
                match=label_value.match(line.strip())
                if not match: continue
                label=re.sub(r"\s+"," ",match.group(1)).strip().casefold()
                value=match.group(2).strip().rstrip(".;")
                if len(value)<2: continue
                records.setdefault(label,[]).append({"value":value,"document":doc["name"],"page":int(page),"line":line.strip()[:300]})
    candidates=[]
    for label,items in records.items():
        values={x["value"].casefold() for x in items}
        if len(values)<2: continue
        # Avoid flagging multiple mentions from only one source unless values differ clearly.
        if len(items)>1:
            candidates.append({"label":label,"values":items,"flag":"Conflicting values for the same extracted label; manual review required"})
    return {"candidate_count":len(candidates),"candidates":candidates[:200],
            "note":"Rule-based candidate detection only. Different labels, units, dates or contexts can produce false positives; absence of a flag does not prove consistency."}
