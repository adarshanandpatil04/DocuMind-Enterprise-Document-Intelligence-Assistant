"""Evidence-linked, deterministic document knowledge graph.

Entities and co-occurrence links are heuristic candidates, never asserted facts.
Every edge retains the exact source document, page and supporting sentence.
"""
import hashlib, json, re, sqlite3
from pathlib import Path

_ENTITY = re.compile(r"\b(?:[A-Z][A-Za-z0-9&.-]*(?:\s+(?:of|and|the|[A-Z][A-Za-z0-9&.-]*)){0,3}|[A-Z]{2,}(?:-[A-Z0-9]+)?)\b")
_STOP = {"The", "This", "That", "These", "Those", "However", "Therefore", "Whereas", "Section", "Figure", "Table", "Page"}

def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 20]

def build_graph(docs, db_path=None):
    nodes, edges = {}, {}
    for doc in docs:
        for page, text in doc.get("page_text", []):
            for sentence in _sentences(text):
                found=[]
                for raw in _ENTITY.findall(sentence):
                    name=re.sub(r"\s+", " ", raw).strip(" .,:;-")
                    if len(name)<3 or name in _STOP or name.isdigit(): continue
                    key=name.casefold()
                    nodes.setdefault(key,{"id":key,"name":name,"mentions":0,"sources":set()})
                    nodes[key]["mentions"] += 1
                    nodes[key]["sources"].add((doc["name"], int(page)))
                    if key not in found and len(found) < 20: found.append(key)
                # Co-occurrence is recorded as a candidate association, not a semantic relation.
                for i, left in enumerate(found):
                    for right in found[i+1:]:
                        pair=tuple(sorted((left,right)))
                        edge=edges.setdefault(pair,{"source":pair[0],"target":pair[1],"type":"co_mentioned_in_sentence","evidence":[]})
                        evidence={"document":doc["name"],"page":int(page),"text":sentence[:700]}
                        if evidence not in edge["evidence"] and len(edge["evidence"])<20: edge["evidence"].append(evidence)
    node_list=[]
    for n in nodes.values():
        node_list.append({**n,"sources":[{"document":d,"page":p} for d,p in sorted(n["sources"])]})
    result={"entities":sorted(node_list,key=lambda x:(-x["mentions"],x["name"].casefold()))[:1000],
            "relations":list(edges.values())[:3000],
            "note":"Entities are heuristic name candidates. Links mean only that two candidates occur in the same sentence; they are not verified semantic or causal relationships. Each link includes source evidence."}
    if db_path:
        path=Path(db_path); path.parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS graph_snapshots (snapshot_id TEXT PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP, payload TEXT NOT NULL)")
            fingerprint=hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            con.execute("INSERT OR REPLACE INTO graph_snapshots(snapshot_id,payload) VALUES(?,?)",(fingerprint,json.dumps(result,ensure_ascii=False)))
    return result

def search_graph(graph, query, limit=12):
    terms={x.casefold() for x in re.findall(r"[\w-]+",query) if len(x)>2}
    ranked=[]
    for entity in graph.get("entities",[]):
        name=entity["name"].casefold(); overlap=len(terms & set(re.findall(r"[\w-]+",name)))
        if overlap: ranked.append((overlap,entity))
    ranked.sort(key=lambda x:(-x[0],-x[1]["mentions"],x[1]["name"]))
    ids={e["id"] for _,e in ranked[:limit]}
    links=[r for r in graph.get("relations",[]) if r["source"] in ids or r["target"] in ids]
    return {"entities":[e for _,e in ranked[:limit]],"relations":links[:limit*3]}
