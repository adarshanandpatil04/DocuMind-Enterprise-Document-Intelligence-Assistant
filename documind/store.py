import json, uuid, hashlib, re, os, tempfile
from pathlib import Path
from datetime import datetime
import fitz
from docx import Document
try:
    from rank_bm25 import BM25Okapi
except ImportError:  # Keep basic keyword search available before optional deps install.
    class BM25Okapi:
        def __init__(self, corpus):
            self.corpus = corpus
            self.doc_len = [len(doc) for doc in corpus]
            self.avgdl = sum(self.doc_len) / max(1, len(self.doc_len))
            self.df = {}
            for doc in corpus:
                for term in set(doc): self.df[term] = self.df.get(term, 0) + 1
        def get_scores(self, query):
            import math
            scores=[]; n=len(self.corpus)
            for doc, length in zip(self.corpus, self.doc_len):
                score=0.0
                for term in query:
                    freq=doc.count(term)
                    if not freq: continue
                    idf=math.log(1 + (n-self.df.get(term,0)+0.5)/(self.df.get(term,0)+0.5))
                    score += idf * (freq*2.2)/(freq + 1.2*(0.25 + 0.75*length/max(1,self.avgdl)))
                scores.append(score)
            return scores
from .config import settings
from .security import document_permission, audit_event, revoke_all_grants

def _tokens(s):
    """Unicode-aware tokenisation that keeps Indic vowel signs/diacritics."""
    import unicodedata
    tokens=[]; current=[]
    for char in s.casefold():
        category=unicodedata.category(char)
        if category[0] in {"L", "M", "N"} or char == "_":
            current.append(char)
        elif char in {"'", "’", "-"} and current:
            current.append(char)
        else:
            if current:
                tokens.append("".join(current).strip("'’-_")); current=[]
    if current: tokens.append("".join(current).strip("'’-_"))
    return [token for token in tokens if token]
class DocumentStore:
    def __init__(self, root):
        self.root=Path(root); self.upload=self.root/"uploads"; self.meta=self.root/"metadata.json"
        self.upload.mkdir(parents=True,exist_ok=True); self.root.mkdir(parents=True,exist_ok=True)
        if not self.meta.exists(): self.meta.write_text("[]",encoding="utf8")
    def _all(self): return json.loads(self.meta.read_text(encoding="utf8"))
    def _save(self,x):
        # Write then rename, so an interrupted save cannot truncate the library.
        fd,tmp=tempfile.mkstemp(dir=self.root,suffix=".tmp")
        with os.fdopen(fd,"w",encoding="utf8") as f: json.dump(x,f,indent=2,ensure_ascii=False)
        os.replace(tmp,self.meta)
    def list_documents(self,user):
        return [d for d in self._all() if user and (user["role"]=="admin" or d.get("owner", "").lower()==user["username"].lower() or document_permission(d["id"], user) is not None)]
    def _extract(self,path,kind):
        pages=[]
        if kind=="pdf":
            doc=fitz.open(path)
            for i,p in enumerate(doc):
                page_no=i+1
                parts=[p.get_text("text")]
                # Extract structured PDF tables when PyMuPDF can detect them.
                try:
                    # Table detection is slow and memory-hungry, so skip it on long PDFs.
                    found=p.find_tables() if len(doc)<=int(os.getenv("DOCUMIND_TABLE_MAX_PAGES","20")) else None
                    for table in found.tables:
                        rows=table.extract() or []
                        clean=[" | ".join(re.sub(r"\s+", " ", str(cell or "")).strip() for cell in row) for row in rows]
                        if clean:
                            parts.append("[PDF TABLE]\n"+"\n".join(clean)+"\n[/PDF TABLE]")
                except Exception:
                    pass
                # OCR embedded page images if Tesseract and Pillow are available.
                if len(parts[0].strip())<50 and os.getenv("DOCUMIND_OCR_ENABLED", "true").lower() in {"1","true","yes"}:
                    try:
                        import io
                        from PIL import Image
                        import pytesseract
                        for image_info in p.get_images(full=True):
                            xref=image_info[0]
                            pix=fitz.Pixmap(doc,xref)
                            if pix.n - pix.alpha > 3: pix=fitz.Pixmap(fitz.csRGB,pix)
                            image=Image.open(io.BytesIO(pix.tobytes("png")))
                            recognized=pytesseract.image_to_string(image).strip()
                            if recognized: parts.append("[IMAGE OCR]\n"+recognized+"\n[/IMAGE OCR]")
                    except Exception:
                        # OCR is an optional enhancement; selectable PDF text remains available.
                        pass
                pages.append((page_no,"\n\n".join(part for part in parts if part.strip())))
        elif kind in ("txt","csv"):
            text=Path(path).read_text(encoding="utf-8-sig",errors="replace")
            if kind=="csv":
                import csv, io
                text="\n".join(" | ".join(r) for r in csv.reader(io.StringIO(text)))
            pages.append((1,text))
        elif kind == "xlsx":
            from openpyxl import load_workbook
            workbook = load_workbook(path, read_only=True, data_only=False)
            for sheet_no, sheet in enumerate(workbook.worksheets, 1):
                rows = []
                for row in sheet.iter_rows(values_only=True):
                    values = ["" if value is None else str(value).strip() for value in row]
                    while values and not values[-1]:
                        values.pop()
                    if any(values):
                        rows.append(" | ".join(values))
                text = f"[WORKSHEET: {sheet.title}]\n" + "\n".join(rows) if rows else f"[WORKSHEET: {sheet.title}]\n[No populated cells]"
                pages.append((sheet_no, text))
            workbook.close()
            try:
                from .office_charts import extract_xlsx_charts
                charts = extract_xlsx_charts(path)
                for chart in charts:
                    chart_text = [f"[EXCEL CHART: {chart['type']} · {chart['worksheet']} · {chart.get('title','')}]".strip()]
                    for series in chart["series"]:
                        chart_text.append(f"Series: {series['name']}")
                        for category, value in zip(series.get("categories", []), series.get("values", [])):
                            chart_text.append(f"{category}: {value}")
                        if not series.get("categories"):
                            chart_text.append("Values: " + ", ".join(map(str, series.get("values", []))))
                    pages.append((len(pages) + 1, "\n".join(chart_text) + "\n[/EXCEL CHART]"))
            except Exception:
                pass
        elif kind == "pptx":
            from pptx import Presentation
            presentation = Presentation(path)
            for slide_no, slide in enumerate(presentation.slides, 1):
                blocks = []
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False):
                        value = shape.text.strip()
                        if value:
                            blocks.append(value)
                    if getattr(shape, "has_table", False):
                        rows = []
                        for row in shape.table.rows:
                            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                            if any(cells):
                                rows.append(" | ".join(cells))
                        if rows:
                            blocks.append("[SLIDE TABLE]\n" + "\n".join(rows))
                    if getattr(shape, "has_chart", False):
                        try:
                            chart = shape.chart
                            chart_lines = [f"[POWERPOINT CHART: {chart.chart_type}]"]
                            for series in chart.series:
                                chart_lines.append(f"Series: {series.name}")
                                try:
                                    labels = [str(category.label) for category in chart.plots[0].categories]
                                except Exception:
                                    labels = []
                                values = list(series.values)
                                if labels and len(labels) == len(values):
                                    chart_lines.extend(f"{label}: {value}" for label, value in zip(labels, values))
                                else:
                                    chart_lines.append("Values: " + ", ".join(map(str, values)))
                            chart_lines.append("[/POWERPOINT CHART]")
                            blocks.append("\n".join(chart_lines))
                        except Exception:
                            blocks.append("[POWERPOINT CHART: embedded chart data could not be extracted]")
                pages.append((slide_no, "\n\n".join(blocks)))
        else:
            d=Document(path)
            # Walk the document body so paragraphs and tables remain in source order.
            from docx.text.paragraph import Paragraph
            from docx.table import Table
            body = d.element.body
            blocks=[]
            for child in body.iterchildren():
                tag=child.tag.rsplit("}",1)[-1]
                if tag == "p":
                    value=Paragraph(child,d).text.strip()
                    if value: blocks.append(value)
                elif tag == "tbl":
                    table=Table(child,d)
                    rows=[]
                    for row in table.rows:
                        cells=[re.sub(r"\s+", " ", cell.text).strip() for cell in row.cells]
                        if any(cells): rows.append(" | ".join(cells))
                    if rows: blocks.append("[TABLE]\n"+"\n".join(rows)+"\n[/TABLE]")
            text="\n\n".join(blocks)
            # Word files have no reliable page boundaries until rendered; retain
            # stable logical segment numbers rather than inventing page numbers.
            for i,part in enumerate([text[j:j+4500] for j in range(0,len(text),4500)] or [""]):
                pages.append((i+1,part))
        return pages
    def _chunks(self,pages, size=1100, overlap=160):
        out=[]
        for page,text in pages:
            units=[]
            for u in re.split(r"(?<=[.!?\u0964])\s+|\n+",text):
                u=u.strip()
                while len(u)>size: units.append(u[:size]); u=u[size-overlap:]
                if u: units.append(u)
            buf=[]
            for u in units:
                if buf and len(" ".join(buf))+len(u)>size:
                    out.append({"page":page,"text":" ".join(buf)})
                    buf=buf[-1:] if len(buf[-1])<=overlap else []
                buf.append(u)
            if buf: out.append({"page":page,"text":" ".join(buf)})
        return out
    def add_upload(self, uploaded, user):
        ext=Path(uploaded.name).suffix.lower()
        if ext not in [".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".csv"]:
            raise ValueError("Supported formats: PDF, DOCX, XLSX, PPTX, TXT and CSV.")
        did=uuid.uuid4().hex[:12]; target=self.upload/f"{did}{ext}"
        target.write_bytes(uploaded.getvalue())
        try:
            pages=self._extract(target, ext[1:])
            chunks=self._chunks(pages)
            if not any(c["text"].strip() for c in chunks): raise ValueError("No extractable text found. Scanned PDFs need OCR; see README.")
        except Exception:
            target.unlink(missing_ok=True)
            raise
        item={"id":did,"name":uploaded.name,"path":str(target),"kind":ext[1:],"pages":len(pages),"chunks":len(chunks),"created":datetime.utcnow().isoformat(),"owner":user["username"],"category":"Uncategorised","version":1,"page_text":pages,"chunk_data":chunks}
        bucket=os.getenv("DOCUMIND_S3_BUCKET")
        if bucket:
            import boto3
            boto3.client("s3").upload_file(str(target),bucket,f"documents/{target.name}")
        all_docs=self._all(); all_docs.append(item); self._save(all_docs)
        audit_event(user, "document_uploaded", did, uploaded.name)
        return {"pages":len(pages),"chunks":len(chunks)}
    def delete_document(self,did,user):
        all_docs=self._all(); kept=[]; deleted=False
        for d in all_docs:
            is_owner = d.get("owner", "").lower() == user.get("username", "").lower()
            permission = document_permission(did, user)
            allowed = user.get("role") == "admin" or is_owner or permission == "editor"
            if d["id"] == did and allowed:
                bucket=os.getenv("DOCUMIND_S3_BUCKET")
                if bucket:
                    import boto3
                    boto3.client("s3").delete_object(Bucket=bucket,Key=f"documents/{Path(d['path']).name}")
                try: Path(d["path"]).unlink(missing_ok=True)
                except OSError: pass
                deleted=True
            else:
                kept.append(d)
        self._save(kept)
        if deleted:
            revoke_all_grants(did)
            # Derived caches can hold deleted text; both are rebuilt on demand.
            for name in ("knowledge_graph.sqlite3","embedding_cache.sqlite3"):
                (self.root/name).unlink(missing_ok=True)
            audit_event(user, "document_deleted", did)
        return deleted
    def chunk_count(self,user): return sum(d["chunks"] for d in self.list_documents(user))
    def all_chunks(self,user,names=None):
        docs=self.list_documents(user); names=set([d["name"] for d in docs] if names is None else names)
        out=[]
        for d in docs:
            if d["name"] in names:
                for c in d["chunk_data"]: out.append({"document":d["name"],"page":c["page"],"text":c["text"],"owner":d["owner"]})
        return out
    def duplicate_report(self,user):
        seen={}; duplicates=[]
        for d in self.list_documents(user):
            raw=" ".join(c["text"] for c in d["chunk_data"]).lower()
            h=hashlib.sha256(raw.encode()).hexdigest()
            if h in seen: duplicates.append({"duplicate":d["name"],"matches":seen[h]})
            else: seen[h]=d["name"]
        return {"duplicates":duplicates,"unique_documents":len(seen)}
    def retrieve(self,query,user,names=None,top_k=6,semantic=None):
        chunks=self.all_chunks(user,names)
        if not chunks:return []
        corpus=[_tokens(c["text"]) for c in chunks]
        bm=BM25Okapi(corpus); lexical=list(bm.get_scores(_tokens(query)))
        use_semantic = (os.getenv("DOCUMIND_SEMANTIC_SEARCH", "false").lower() in {"1","true","yes"}) if semantic is None else semantic
        combined = lexical[:]; mode = "BM25"
        if use_semantic:
            try:
                from .embeddings import encode_cached, cosine_similarity
                model_name=os.getenv("DOCUMIND_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
                cache_path=self.root/"embedding_cache.sqlite3"
                vectors=encode_cached([c["text"] for c in chunks]+[query], model_name, cache_path)
                qv=vectors[-1]
                try:
                    import faiss, numpy as np
                    m=np.array(vectors[:-1],dtype="float32"); qm=np.array([qv],dtype="float32")
                    faiss.normalize_L2(m); faiss.normalize_L2(qm)
                    index=faiss.IndexFlatIP(m.shape[1]); index.add(m)
                    sims,ids=index.search(qm,len(chunks)); semantic_scores=[0.0]*len(chunks)
                    for v,k in zip(sims[0],ids[0]): semantic_scores[k]=max(0.0,float(v))
                except ImportError:
                    semantic_scores=[max(0.0,cosine_similarity(v,qv)) for v in vectors[:-1]]
                lmax=max(lexical) if lexical else 0; smax=max(semantic_scores) if semantic_scores else 0
                lexical_norm=[v/lmax if lmax else 0.0 for v in lexical]
                semantic_norm=[v/smax if smax else 0.0 for v in semantic_scores]
                combined=[0.55*a+0.45*b for a,b in zip(lexical_norm,semantic_norm)]
                mode="Hybrid BM25 + semantic"
            except Exception:
                mode="BM25 (semantic fallback)"
        # Out-of-scope gate: need shared content words or strong semantic similarity.
        stop=set("a an and are as at be by can did do does for from how in is it me of on or please tell that the this to was what when where which who why will with about".split())
        terms=set(_tokens(query))-stop
        cosines=semantic_scores if mode.startswith("Hybrid") else [0.0]*len(chunks)
        floor=float(os.getenv("DOCUMIND_MIN_SIMILARITY","0.6"))
        relevant=[(c,s) for c,s,words,cos in zip(chunks,combined,corpus,cosines)
                  if (terms and len(terms&set(words))/len(terms)>=0.34) or cos>=floor]
        ranked=sorted(relevant,key=lambda x:x[1],reverse=True)[:top_k]
        mx=max([score for _,score in ranked] or [1]) or 1
        return [{**c,"score":float(score/mx),"retrieval_mode":mode} for c,score in ranked]
