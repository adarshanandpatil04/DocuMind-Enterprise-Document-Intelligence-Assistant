"""Ground-truth-assisted retrieval evaluation (not an LLM faithfulness judge)."""
import json, time


def evaluate_file(raw, store, user, k=5):
    rows=[json.loads(x) for x in raw.decode("utf8").splitlines() if x.strip()]
    details=[]; keyword_hits=keyword_total=0; relevant_retrieved=0; relevant_total=0
    reciprocal_ranks=[]; citation_hits=citation_total=0; latencies=[]
    for row in rows:
        start=time.perf_counter()
        chunks=store.retrieve(row["question"],user,top_k=k)
        latencies.append(time.perf_counter()-start)
        expected_keywords=[str(x).casefold() for x in row.get("expected_keywords",[])]
        expected_docs={str(x).casefold() for x in row.get("expected_documents",[])}
        if row.get("expected_document"): expected_docs.add(str(row["expected_document"]).casefold())
        retrieved_text=[c["text"].casefold() for c in chunks]
        joined=" ".join(retrieved_text)
        matched=[term for term in expected_keywords if term in joined]
        keyword_hits += len(matched); keyword_total += len(expected_keywords)
        relevant=[c for c in chunks if expected_docs and c["document"].casefold() in expected_docs]
        relevant_retrieved += len({c["document"].casefold() for c in relevant})
        relevant_total += len(expected_docs)
        rank=next((i+1 for i,c in enumerate(chunks) if c["document"].casefold() in expected_docs),None)
        reciprocal_ranks.append(1/rank if rank else 0.0)
        expected_page=row.get("expected_page")
        if expected_docs and expected_page is not None:
            citation_total += 1
            citation_hits += int(any(c["document"].casefold() in expected_docs and int(c["page"])==int(expected_page) for c in chunks))
        details.append({"question":row["question"],"retrieved":len(chunks),"matched_keywords":matched,
                        "expected_keywords":expected_keywords,"relevant_documents_found":sorted({c["document"] for c in relevant}),
                        "first_relevant_rank":rank,"latency_seconds":round(latencies[-1],4),
                        "expected_citation_found":(None if expected_page is None else bool(relevant and any(int(c["page"])==int(expected_page) for c in relevant)))})
    n=len(rows)
    return {
        "questions":n,"k":k,
        "keyword_recall":round(keyword_hits/keyword_total,3) if keyword_total else None,
        "document_recall_at_k":round(relevant_retrieved/relevant_total,3) if relevant_total else None,
        "mrr":round(sum(reciprocal_ranks)/n,3) if n and any(expected for expected in reciprocal_ranks) else (0.0 if n and any("expected_document" in r or "expected_documents" in r for r in rows) else None),
        "citation_page_accuracy":round(citation_hits/citation_total,3) if citation_total else None,
        "average_retrieval_latency_seconds":round(sum(latencies)/len(latencies),4) if latencies else None,
        "details":details,
        "limitations":"These are ground-truth retrieval checks. Answer faithfulness and hallucination rate require reviewed answer-level references or a validated evaluator; they are not inferred here."
    }


def _normalised_terms(text):
    import re
    return set(re.findall(r"[\w]+", str(text).casefold()))


def evaluate_answers(raw, store, user, k=6):
    """Evaluate generated answers against human-reviewed reference answers.

    Lexical overlap is a transparent proxy, not a semantic faithfulness judge.
    Optional expected_citations are objects with document and page fields.
    """
    from .rag import answer_question
    rows=[json.loads(line) for line in raw.decode("utf8").splitlines() if line.strip()]
    details=[]; f1_values=[]; citation_hits=citation_total=0
    for row in rows:
        if not str(row.get("expected_answer","")).strip():
            raise ValueError("Every answer-evaluation row needs a reviewed expected_answer.")
        # Use the retrieval API and answer generator explicitly to keep the requested k.
        from .rag import retrieve, _generate
        passages=retrieve(row["question"],store,user,names=row.get("documents"))[:k]
        answer=_generate(row["question"],passages)
        import re
        answer_text=re.sub(r"\[[^\]]+\]", " ", answer)
        expected=_normalised_terms(row["expected_answer"]); actual=_normalised_terms(answer_text)
        overlap=len(expected & actual)
        precision=overlap/len(actual) if actual else 0.0
        recall=overlap/len(expected) if expected else 0.0
        f1=(2*precision*recall/(precision+recall)) if precision+recall else 0.0
        f1_values.append(f1)
        expected_citations=row.get("expected_citations",[])
        matched=[]
        available={(s["document"].casefold(),int(s["page"])) for s in passages}
        for citation in expected_citations:
            citation_total+=1
            ok=(str(citation["document"]).casefold(),int(citation["page"])) in available
            citation_hits+=int(ok)
            if ok: matched.append(citation)
        details.append({"question":row["question"],"answer":answer,"reference_answer":row["expected_answer"],
                        "token_precision":round(precision,3),"token_recall":round(recall,3),"token_f1":round(f1,3),
                        "expected_citations_found":matched,"expected_citation_count":len(expected_citations),
                        "retrieved_sources":[{"document":p["document"],"page":p["page"]} for p in passages]})
    return {"questions":len(rows),"mean_token_f1":round(sum(f1_values)/len(f1_values),3) if f1_values else None,
            "expected_citation_recall":round(citation_hits/citation_total,3) if citation_total else None,
            "details":details,
            "limitations":"Token overlap and expected citation retrieval are reproducible reference checks, not proof of entailment or a calibrated hallucination/faithfulness score. Human review remains necessary."}


def evaluate_claim_annotations(raw, store, user, k=8):
    """Score human-labelled answer claims and verify their cited source references.

    Input JSONL rows contain question and claims: [{claim, verdict, citations}].
    Verdict is a reviewer annotation: supported, unsupported, or uncertain.
    """
    rows = [json.loads(line) for line in raw.decode("utf8").splitlines() if line.strip()]
    totals = {"supported": 0, "unsupported": 0, "uncertain": 0}
    citation_total = citation_found = 0
    details = []
    for row in rows:
        question = str(row.get("question", "")).strip()
        claims = row.get("claims")
        if not question or not isinstance(claims, list) or not claims:
            raise ValueError("Each row needs a question and a non-empty claims list.")
        passages = store.retrieve(question, user, names=row.get("documents"), top_k=k)
        available = {(str(p["document"]).casefold(), int(p["page"])) for p in passages}
        claim_details = []
        for claim in claims:
            verdict = str(claim.get("verdict", "")).casefold()
            if verdict not in totals:
                raise ValueError("Claim verdict must be supported, unsupported, or uncertain.")
            if not str(claim.get("claim", "")).strip():
                raise ValueError("Every claim needs claim text.")
            totals[verdict] += 1
            citations = claim.get("citations", [])
            checked = []
            for citation in citations:
                citation_total += 1
                key = (str(citation.get("document", "")).casefold(), int(citation.get("page", 0)))
                found = key in available
                citation_found += int(found)
                checked.append({"document": citation.get("document"), "page": citation.get("page"), "retrieved": found})
            claim_details.append({"claim": claim["claim"], "reviewer_verdict": verdict,
                                  "citations": checked, "has_citation": bool(citations)})
        details.append({"question": question, "claims": claim_details,
                        "retrieved_sources": [{"document": p["document"], "page": p["page"]} for p in passages]})
    total = sum(totals.values())
    determinate = totals["supported"] + totals["unsupported"]
    return {
        "questions": len(rows), "claims_reviewed": total, **totals,
        "human_review_support_rate": round(totals["supported"] / determinate, 3) if determinate else None,
        "human_review_unsupported_rate": round(totals["unsupported"] / determinate, 3) if determinate else None,
        "citation_reference_recall": round(citation_found / citation_total, 3) if citation_total else None,
        "details": details,
        "limitations": "Verdicts are supplied by human reviewers; this function does not automatically decide whether a claim is true. Citation checks only confirm that a document/page was retrieved, not that it entails the claim."
    }


def audit_answer_grounding(answer, sources, min_overlap=0.15):
    """Run a transparent lexical grounding screen over answer sentences.

    This is a warning-oriented heuristic: overlap cannot establish entailment,
    and a correct paraphrase may have low overlap. Citations are checked against
    the retrieved source list, then sentence terms are compared with cited text.
    """
    import re
    stop_words = {"the", "and", "for", "with", "from", "that", "this", "are", "was", "were", "has", "have", "had", "its", "into", "within", "their", "they", "you", "your", "but", "not", "can", "may", "will", "shall", "must"}
    source_map = {}
    for source in sources or []:
        key = (str(source.get("document", "")).casefold(), str(source.get("page", "")))
        source_map.setdefault(key, []).append(str(source.get("text", "")))

    # Keep citation spans attached to their sentence while removing them from
    # the natural-language token comparison.
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", str(answer or "")) if part.strip()]
    details = []
    cited_total = cited_found = 0
    for sentence in sentences:
        refs = re.findall(r"\[([^\],]+),\s*page\s*(\d+)\]", sentence, flags=re.I)
        clean = re.sub(r"\[[^\]]+\]", " ", sentence)
        terms = {t for t in re.findall(r"[\w]+", clean.casefold()) if len(t) > 2 and t not in stop_words}
        if not terms:
            continue
        matched_refs = []
        for document, page in refs:
            cited_total += 1
            passages = source_map.get((document.strip().casefold(), str(page)), [])
            found = bool(passages)
            cited_found += int(found)
            overlap = 0.0
            if found:
                evidence_terms = set()
                for passage in passages:
                    evidence_terms.update(t for t in re.findall(r"[\w]+", passage.casefold()) if len(t) > 2 and t not in stop_words)
                overlap = len(terms & evidence_terms) / len(terms) if terms else 0.0
            matched_refs.append({"document": document.strip(), "page": int(page),
                                 "retrieved": found, "lexical_overlap": round(overlap, 3)})
        if not refs:
            status = "uncited"
        elif not any(item["retrieved"] for item in matched_refs):
            status = "citation_not_in_retrieved_sources"
        elif max((item["lexical_overlap"] for item in matched_refs if item["retrieved"]), default=0) < float(min_overlap):
            status = "low_lexical_support_review"
        else:
            status = "citation_and_lexical_overlap_found"
        details.append({"sentence": sentence, "status": status, "citations": matched_refs})

    n = len(details)
    return {
        "sentences_checked": n,
        "citation_reference_precision": round(cited_found / cited_total, 3) if cited_total else None,
        "sentences_with_retrieved_citations": sum(d["status"] in {"citation_and_lexical_overlap_found", "low_lexical_support_review"} for d in details),
        "uncited_sentences": sum(d["status"] == "uncited" for d in details),
        "sentences_needing_review": sum(d["status"] in {"citation_not_in_retrieved_sources", "low_lexical_support_review", "uncited"} for d in details),
        "details": details,
        "limitations": "Heuristic screening only. Lexical overlap is not semantic entailment: paraphrases may be flagged, and matching words do not prove a claim is true. Human review is required for consequential use."
    }
