import streamlit as st
import json
import os
import uuid
from pathlib import Path
from documind.config import settings
from documind.store import DocumentStore
from documind.rag import answer_question, retrieve
from documind.features import summarize_documents, extract_key_info, compare_documents, build_knowledge_graph, detect_conflicts, compare_document_content, detect_contradictions
from documind.security import (login, current_user, logout, can_access, init_security, get_user, create_user, list_users, set_user_active, grant_document, revoke_document, audit_event, audit_events, require_admin, reset_password)
from documind.monitoring import system_metrics
from documind.reports import make_report
from documind.agents import run_research
from documind.knowledge_graph import search_graph

st.set_page_config(page_title="DocuMind", page_icon="📚", layout="wide")
st.markdown("""<style>
.stApp {background:linear-gradient(135deg,#fff8ef 0%,#f5f2ff 48%,#effaf6 100%);}
.block-container{padding-top:1.3rem;max-width:1450px}
div[data-testid="stMetric"]{background:linear-gradient(135deg,#fff,#f7f0ff);padding:16px;border-radius:18px;border:1px solid #eadffb}
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#fff4e9,#f3efff)}
h1,h2,h3{color:#35234b}
.stButton>button{border-radius:12px;font-weight:650}
</style>""", unsafe_allow_html=True)

store = DocumentStore(settings.data_dir)
init_security()
st.title("📚 DocuMind")
st.caption("Enterprise Document Intelligence Assistant · Ask, analyse and connect knowledge across documents")

if "user" not in st.session_state:
    st.session_state.user = None
if st.session_state.user:
    st.session_state.user = get_user(st.session_state.user.get("username"))
    if not st.session_state.user:
        st.session_state.clear()
        st.session_state.user = None
if not st.session_state.user:
    st.subheader("Welcome to DocuMind")
    st.write("Sign in to manage your private document workspace.")
    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", use_container_width=True)
    if submitted:
        user = login(username, password)
        if user:
            st.session_state.clear()
            st.session_state.user = user
            st.rerun()
        st.error("Invalid username or password. Configure accounts in .env or use the first-run setup described in README.")
    st.info("First run: copy `.env.example` to `.env`, then set DOCUMIND_ADMIN_PASSWORD to a password of your choice.")
    st.stop()

user = st.session_state.user
with st.sidebar:
    st.markdown(f"### 👤 {user['username']}")
    st.caption(f"Role: {user['role']}")
    if st.button("Sign out"):
        logout(user)
        st.session_state.clear()
        st.rerun()
    pages = ["Overview", "Documents", "Ask DocuMind", "Research & Analysis", "Multi-step Research", "Knowledge Graph", "Evaluation & Monitoring", "Settings"]
    if user["role"] == "admin": pages.append("Admin Console")
    page = st.radio("Workspace", pages, key="page")
    st.caption("On a phone, close this menu to see the selected page.")

def go_to(name):
    st.session_state["page"] = name

docs = store.list_documents(user)
if page == "Overview":
    st.subheader("Your knowledge workspace")
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Documents", len(docs))
    c2.metric("Indexed chunks", store.chunk_count(user))
    c3.metric("Chat sessions", len(st.session_state.get("history", [])))
    m = system_metrics()
    c4.metric("RAM used", f"{m['ram_percent']}%")
    st.markdown("### Quick actions")
    a,b,c = st.columns(3)
    a.button("📄 Upload & index", on_click=go_to, args=("Documents",), use_container_width=True, key="qa_upload")
    b.button("💬 Ask with evidence", on_click=go_to, args=("Ask DocuMind",), use_container_width=True, key="qa_ask")
    c.button("🔎 Analyse documents", on_click=go_to, args=("Research & Analysis",), use_container_width=True, key="qa_analyse")
    st.markdown("### Recent documents")
    if docs:
        st.dataframe([{"Name":d["name"],"Type":d["kind"],"Pages":d["pages"],"Added":d["created"][:19]} for d in docs], use_container_width=True)
    else:
        st.info("Upload your first document from the Documents page.")

elif page == "Documents":
    st.subheader("Document library")
    uploads = st.file_uploader("Upload PDF, DOCX, XLSX, PPTX, TXT or CSV files", type=["pdf", "docx", "xlsx", "pptx", "txt", "csv"], accept_multiple_files=True)
    background = bool(os.getenv("DOCUMIND_REDIS_URL")) and st.checkbox("Process in background (requires Redis + Celery worker)")
    for level, message in st.session_state.pop("upload_messages", []):
        getattr(st, level)(message)
    if uploads and st.button("Process and index documents", type="primary"):
        bar = st.progress(0, text="Indexing… please wait")
        messages = []
        for i, f in enumerate(uploads):
            try:
                if background:
                    pending = Path(settings.data_dir) / "pending_ingestion"
                    pending.mkdir(parents=True, exist_ok=True)
                    staged = pending / f"{uuid.uuid4().hex}_{Path(f.name).name}"
                    staged.write_bytes(f.getvalue())
                    from documind.tasks import enqueue_ingestion
                    task = enqueue_ingestion(staged, user, f.name)
                    messages.append(("success", f"Queued {f.name} for background indexing · Task {task.id}"))
                else:
                    result = store.add_upload(f, user)
                    messages.append(("success", f"Indexed {f.name}: {result['pages']} pages, {result['chunks']} chunks."))
            except Exception as e:
                messages.append(("error", f"{f.name}: {e}"))
            bar.progress((i+1)/len(uploads))
        if background: messages.append(("info", "Refresh the Documents page after the worker finishes to see newly indexed files."))
        st.session_state["upload_messages"] = messages
        st.rerun()
    if docs:
        query = st.text_input("Filter by filename")
        filtered = [d for d in docs if query.lower() in d["name"].lower()]
        for d in filtered:
            with st.expander(f"📄 {d['name']} · {d['pages']} pages · {d['chunks']} chunks"):
                st.write(f"Category: {d.get('category','Uncategorised')} · Version: {d.get('version',1)}")
                st.write(d.get("summary","No summary generated yet."))
                sure = st.checkbox("Confirm permanent deletion", key=f"sure{d['id']}")
                if st.button("Delete document", key=f"del{d['id']}", disabled=not sure):
                    if store.delete_document(d["id"], user):
                        for k in ("knowledge_graph_result", "latest_answer", "answer_audio", "history"):
                            st.session_state.pop(k, None)
                        st.rerun()
                    st.error("You do not have permission to delete this document.")
    else:
        st.info("No documents yet.")

elif page == "Ask DocuMind":
    st.subheader("Ask questions across your documents")
    if not docs:
        st.warning("Upload documents first.")
    else:
        selected = st.multiselect("Search scope", [d["name"] for d in docs], default=[d["name"] for d in docs])
        if st.session_state.get("voice_question_to_use"):
            st.session_state["question_input"] = st.session_state.pop("voice_question_to_use")
        q = st.text_area("Your question", placeholder="What are the key obligations and deadlines mentioned in these documents?", key="question_input")
        with st.expander("🎙️ Ask by voice (optional, local processing)"):
            audio_question = st.audio_input("Record your question")
            if audio_question and st.button("Transcribe recording", key="transcribe_question"):
                try:
                    from documind.voice import transcribe_audio
                    st.session_state["voice_question"] = transcribe_audio(audio_question.getvalue())
                except Exception as exc:
                    st.error(str(exc))
            if st.session_state.get("voice_question"):
                st.success("Recognised question")
                st.code(st.session_state["voice_question"])
                if st.button("Use this question", key="use_voice_question"):
                    st.session_state["voice_question_to_use"] = st.session_state["voice_question"]
                    st.rerun()
        col1,col2,col3,col4,col5 = st.columns(5)
        use_hyde = col1.checkbox("HyDE query expansion")
        rerank = col2.checkbox("Cross-encoder reranking (optional)")
        semantic = col3.checkbox("Semantic retrieval (downloads model on first use)", value=os.getenv("DOCUMIND_SEMANTIC_SEARCH","true").lower()=="true")
        explain = col4.checkbox("Explain evidence")
        use_graph = col5.checkbox("Knowledge graph context")
        if st.button("Ask", type="primary", disabled=not q.strip()):
            with st.spinner("Searching evidence and preparing an answer..."):
                answer, sources, meta = answer_question(q, store, user, selected, use_hyde=use_hyde, rerank=rerank, semantic=semantic, use_graph=use_graph, docs=docs, history=st.session_state.get("history"))
                audit_event(user, "document_query", ",".join(selected), q[:300])
            st.markdown("### Answer")
            st.write(answer)
            st.caption(f"Latency: {meta['latency']:.2f}s · Retrieval mode: {meta['mode']} · Evidence strength: {meta['evidence']}")
            st.markdown("### Sources and supporting passages")
            for s in sources:
                with st.expander(f"{s['document']} · Page {s['page']} · Score {s['score']:.3f}"):
                    st.write(s["text"])
            with st.expander("🔎 Answer grounding screen (heuristic)"):
                from documind.evaluation import audit_answer_grounding
                grounding = audit_answer_grounding(answer, sources)
                st.json({key: value for key, value in grounding.items() if key != "details"})
                st.dataframe(grounding["details"], use_container_width=True)
                st.caption(grounding["limitations"])
            if explain:
                st.info("Evidence strength is a retrieval-based indicator, not a calibrated probability. Verify critical decisions against the cited source.")
            st.session_state.setdefault("history", []).append({"question":q,"answer":answer,"sources":sources})
            st.session_state["latest_answer"] = answer
        if st.session_state.get("latest_answer"):
            with st.expander("🔊 Listen to the latest answer (offline TTS)"):
                speech_rate = st.slider("Speech speed", 100, 250, 175, key="speech_rate")
                if st.button("Generate spoken answer", key="generate_tts"):
                    try:
                        from documind.voice import synthesize_speech
                        st.session_state["answer_audio"] = synthesize_speech(st.session_state["latest_answer"], speech_rate)
                    except Exception as exc:
                        st.error(str(exc))
                if st.session_state.get("answer_audio"):
                    st.audio(st.session_state["answer_audio"], format="audio/wav")
        if st.session_state.get("history"):
            with st.expander("Conversation history"):
                for item in st.session_state.history[-20:]:
                    st.markdown(f"**Q:** {item['question']}\n\n**A:** {item['answer']}")

elif page == "Research & Analysis":
    st.subheader("Document intelligence tools")
    if not docs:
        st.info("Upload documents first.")
    else:
        names = [d["name"] for d in docs]
        mode = st.selectbox("Choose analysis", ["Smart summarisation","Key information extraction","Compare document versions","Contradiction detection","Risk and clause scan","Chart and figure understanding (Gemini)","Generate research report","Duplicate detection"])
        chosen = st.multiselect("Documents", names, default=names[:min(3,len(names))])
        share_visuals = False
        if mode == "Chart and figure understanding (Gemini)":
            st.warning("Privacy notice: this option sends rendered pages from the selected PDFs to your configured Gemini service. Do not use it for confidential documents unless your organisation permits this.")
            share_visuals = st.checkbox("I understand and consent to sending these selected PDF pages to Gemini")
        if mode == "Smart summarisation":
            style = st.selectbox("Summary style", ["Executive","Detailed","Section-wise"])
        if st.button("Run analysis", type="primary", disabled=(mode == "Chart and figure understanding (Gemini)" and not share_visuals)):
            selected_docs = [d for d in docs if d["name"] in chosen]
            if mode == "Smart summarisation":
                result = summarize_documents(selected_docs, style)
            elif mode == "Key information extraction":
                result = extract_key_info(selected_docs)
            elif mode == "Compare document versions":
                result = compare_document_content(selected_docs) if len(selected_docs) == 2 else compare_documents(selected_docs)
            elif mode == "Contradiction detection":
                result = detect_contradictions(selected_docs)
            elif mode == "Risk and clause scan":
                result = detect_conflicts(selected_docs, risk_mode=True)
            elif mode == "Duplicate detection":
                result = store.duplicate_report(user)
            elif mode == "Chart and figure understanding (Gemini)":
                from documind.visual_analysis import analyse_pdf_figures
                result = []
                try:
                    for selected_doc in selected_docs:
                        if selected_doc.get("kind") == "pdf":
                            result.append(analyse_pdf_figures(selected_doc))
                    if not result: result = {"message": "Select at least one PDF document."}
                except Exception as exc:
                    result = {"error": str(exc)}
            else:
                result = summarize_documents(selected_docs, "Executive")
            st.markdown(result if isinstance(result,str) else f"```json\n{json.dumps(result,indent=2,ensure_ascii=False)}\n```")
            if mode == "Generate research report":
                report = make_report("DocuMind Research Report", str(result))
                st.download_button("Download report", report, "documind_report.md", "text/markdown")

elif page == "Multi-step Research":
    st.subheader("Multi-step evidence research")
    st.caption("Breaks a compound question into focused searches, gathers document evidence, synthesises an answer and checks citation references.")
    if not docs:
        st.info("Upload documents first.")
    else:
        scope = st.multiselect("Research scope", [d["name"] for d in docs], default=[d["name"] for d in docs], key="research_scope")
        question = st.text_area("Research question", placeholder="Compare the responsibilities, deadlines and risks across the selected documents.", key="research_question")
        semantic_research = st.checkbox("Use semantic retrieval", key="research_semantic")
        if st.button("Run research workflow", type="primary", disabled=not question.strip() or not scope):
            with st.spinner("Planning searches, retrieving evidence and verifying references..."):
                result = run_research(question, store, user, scope, semantic=semantic_research)
                audit_event(user, "multi_step_research", ",".join(scope), question[:300])
            st.markdown("### Research answer")
            st.write(result["answer"])
            st.markdown("### Research plan")
            for i, subquery in enumerate(result["plan"], 1): st.write(f"{i}. {subquery}")
            st.markdown("### Citation reference check")
            st.json(result["verification"])
            st.caption(result["limitations"])
            st.markdown("### Evidence")
            for source in result["sources"]:
                with st.expander(f"{source['document']} · Page {source['page']} · {source['score']:.3f}"):
                    st.write(source["text"])
            st.download_button("Download research result", json.dumps(result, indent=2, ensure_ascii=False), "documind_research.json", "application/json")

elif page == "Knowledge Graph":
    st.subheader("Cross-document knowledge graph")
    if not docs:
        st.info("Upload documents to build a graph.")
    else:
        if "knowledge_graph_result" not in st.session_state:
            st.session_state["knowledge_graph_result"] = None
        if st.button("Build / refresh knowledge graph"):
            st.session_state["knowledge_graph_result"] = build_knowledge_graph(docs, db_path=Path(settings.data_dir) / "knowledge_graph.sqlite3")
        graph = st.session_state.get("knowledge_graph_result")
        if graph:
            st.write(f"Extracted {len(graph['entities'])} candidate entities and {len(graph['relations'])} co-occurrence links.")
            graph_query = st.text_input("Find entities and connected evidence", key="graph_query")
            if graph_query:
                st.markdown("#### Matching graph evidence")
                st.json(search_graph(graph, graph_query))
            with st.expander("View graph data"):
                st.json(graph)
            st.download_button("Download graph JSON", json.dumps(graph,indent=2,ensure_ascii=False), "knowledge_graph.json")
        else:
            st.info("Build the graph to search entities and evidence links.")

elif page == "Evaluation & Monitoring":
    st.subheader("Quality and system monitoring")
    m = system_metrics()
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("CPU", f"{m['cpu_percent']}%")
    c2.metric("RAM", f"{m['ram_percent']}%")
    c3.metric("RAM available", f"{m['ram_available_gb']} GB")
    c4.metric("Indexed chunks", store.chunk_count(user))
    st.markdown("### Retrieval evaluation")
    st.write("Retrieval JSONL: `question`, `expected_keywords`, and optionally `expected_document`, `expected_documents`, `expected_page`.")
    ev = st.file_uploader("Retrieval evaluation JSONL", type=["jsonl"], key="retrieval_eval_file")
    if ev and st.button("Evaluate retrieval"):
        from documind.evaluation import evaluate_file
        result = evaluate_file(ev.getvalue(), store, user)
        st.json(result)
    st.divider()
    st.write("Answer evaluation JSONL: `question`, a human-reviewed `expected_answer`, and optionally `expected_citations` as document/page pairs.")
    answer_ev = st.file_uploader("Answer evaluation JSONL", type=["jsonl"], key="answer_eval_file")
    if answer_ev and st.button("Evaluate answers"):
        from documind.evaluation import evaluate_answers
        try: st.json(evaluate_answers(answer_ev.getvalue(), store, user))
        except Exception as exc: st.error(str(exc))
    st.caption("Answer evaluation reports token overlap and expected-source retrieval. These are transparent reference metrics, not proof of factual entailment or a calibrated hallucination score.")
    st.divider()
    st.markdown("### Human-reviewed claim faithfulness audit")
    st.write("Upload JSONL containing each question and answer claims labelled by a reviewer as supported, unsupported or uncertain. DocuMind reports reviewer-label rates and checks whether cited document/page references were retrieved.")
    st.code('{"question":"When is payment due?","claims":[{"claim":"Payment is due in 30 days.","verdict":"supported","citations":[{"document":"Policy.pdf","page":2}]},{"claim":"Late fees apply.","verdict":"uncertain","citations":[]}]}', language="json")
    claim_file = st.file_uploader("Human-reviewed claims JSONL", type=["jsonl"], key="claim_eval_file")
    if claim_file and st.button("Evaluate reviewed claims"):
        from documind.evaluation import evaluate_claim_annotations
        try:
            st.json(evaluate_claim_annotations(claim_file.getvalue(), store, user))
        except Exception as exc:
            st.error(str(exc))

elif page == "Settings":
    st.subheader("Workspace settings")
    st.write("Current workspace is private to your account. Admins can manage users and document access in the deployment database.")
    if user.get("role") == "admin":
        st.markdown("### Workspace backup and restore")
        st.caption("Backups include indexed documents, uploaded originals, metadata, security accounts and audit records. Store downloaded backups securely.")
        if st.button("Create verified workspace backup", type="primary"):
            import tempfile
            from documind.backup import create_backup
            fd, backup_path = tempfile.mkstemp(suffix=".zip", prefix="documind-backup-")
            os.close(fd)
            try:
                details = create_backup(settings.data_dir, backup_path)
                with open(backup_path, "rb") as backup_stream:
                    st.download_button("Download workspace backup", backup_stream.read(), "documind_workspace_backup.zip", "application/zip")
                st.success(f"Backup created and checksummed: {details['files']} files.")
            except Exception as exc:
                st.error(f"Backup failed: {exc}")
            finally:
                try: os.unlink(backup_path)
                except OSError: pass
        restore_file = st.file_uploader("Restore from DocuMind backup ZIP", type=["zip"], key="workspace_restore_zip")
        st.warning("Restore overwrites files with matching paths in the current workspace. Create and download a backup first.")
        confirm_restore = st.checkbox("I understand that restoring will overwrite matching workspace files.", key="confirm_workspace_restore")
        if restore_file and confirm_restore and st.button("Validate and restore backup", type="secondary"):
            import tempfile
            from documind.backup import inspect_backup, restore_backup
            fd, restore_path = tempfile.mkstemp(suffix=".zip", prefix="documind-restore-")
            try:
                with os.fdopen(fd, "wb") as stream: stream.write(restore_file.getvalue())
                manifest = inspect_backup(restore_path)
                result = restore_backup(restore_path, settings.data_dir)
                audit_event(user, "workspace_backup_restored", "workspace", f"{result['restored_files']} files")
                st.success(f"Validated backup and restored {result['restored_files']} files. Restart the app to refresh active sessions.")
            except Exception as exc:
                st.error(f"Restore failed; no files were restored unless validation had completed: {exc}")
            finally:
                try: os.unlink(restore_path)
                except OSError: pass
    st.markdown("**Configured integrations**")
    st.write("Gemini API and Ollama local generation are supported optional integrations. PDF OCR requires Tesseract. Celery/Redis background ingestion is available when the optional worker stack is installed and configured.")
    st.write("Optional voice input uses local faster-whisper speech recognition; optional spoken answers use offline pyttsx3. Install them separately with `pip install -r requirements-voice.txt`. First use may download the selected Whisper model. No voice recording is sent to a hosted speech service by these features.")
    st.code("DOCUMIND_LLM=extractive\\nGEMINI_API_KEY=\\nOLLAMA_BASE_URL=http://localhost:11434")


elif page == "Admin Console":
    st.subheader("Administrator console")
    st.caption("Manage accounts, document access and audit history. Core account controls are included without paid tiers.")
    with st.expander("Create account", expanded=True):
        with st.form("create_account"):
            new_name = st.text_input("Username", key="new_username")
            new_password = st.text_input("Temporary password (minimum 10 characters)", type="password")
            new_role = st.selectbox("Role", ["member", "admin"])
            make_user = st.form_submit_button("Create account")
        if make_user:
            try:
                create_user(new_name, new_password, new_role, user["username"])
                st.success(f"Account {new_name} created.")
            except Exception as exc: st.error(str(exc))
    with st.expander("Reset a user's password"):
        active_accounts = [a["username"] for a in list_users(user) if a["active"]]
        if active_accounts:
            with st.form("reset_account_password"):
                reset_name = st.selectbox("Account", active_accounts)
                reset_value = st.text_input("New password (minimum 10 characters)", type="password")
                reset_submit = st.form_submit_button("Reset password")
            if reset_submit:
                try:
                    reset_password(reset_name, reset_value, user)
                    st.success(f"Password reset for {reset_name}.")
                except Exception as exc: st.error(str(exc))
    st.markdown("### Accounts")
    try:
        accounts = list_users(user)
        for account in accounts:
            c1,c2,c3 = st.columns([3,2,2])
            c1.write(f"**{account['username']}** · {account['role']}")
            c2.write("Active" if account["active"] else "Inactive")
            if account["username"].lower() != user["username"].lower():
                if c3.button("Deactivate" if account["active"] else "Activate", key=f"toggle_{account['username']}"):
                    try:
                        set_user_active(account["username"], not bool(account["active"]), user); st.rerun()
                    except Exception as exc: st.error(str(exc))
    except Exception as exc: st.error(str(exc))
    st.markdown("### Document access")
    if docs:
        selected_doc = st.selectbox("Document", docs, format_func=lambda d: d["name"], key="share_doc")
        active_names = [a["username"] for a in list_users(user) if a["active"] and a["username"].lower()!=selected_doc["owner"].lower()]
        if active_names:
            with st.form("grant_access"):
                target_user = st.selectbox("Share with", active_names)
                permission = st.selectbox("Permission", ["viewer", "editor"])
                share = st.form_submit_button("Save access")
            if share:
                try:
                    grant_document(selected_doc["id"], target_user, permission, user); st.success("Document access updated.")
                except Exception as exc: st.error(str(exc))
            st.write("Existing grants")
            from documind.security import document_grants
            grants = document_grants(selected_doc["id"], user)
            for grant in grants:
                a,b = st.columns([4,1]); a.write(f"{grant['username']} · {grant['permission']}")
                if b.button("Revoke", key=f"revoke_{selected_doc['id']}_{grant['username']}"):
                    revoke_document(selected_doc["id"], grant["username"], user); st.rerun()
        else: st.info("Create an active member account before sharing documents.")
    else: st.info("No documents are available to share.")
    st.markdown("### Recent audit events")
    st.dataframe(audit_events(user, 200), use_container_width=True)
