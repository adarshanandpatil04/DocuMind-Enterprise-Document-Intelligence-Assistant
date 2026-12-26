# DocuMind build status

This is an intermediate development build, not the final consolidated release.

## Implemented in this working tree
- PDF, DOCX, XLSX and PPTX ingestion with page/chunk metadata; PDF tables/OCR, DOCX tables, worksheet-by-worksheet spreadsheet extraction, slide-by-slide presentation text/table extraction, and embedded Excel/PowerPoint chart series data extraction.
- BM25 retrieval, optional MiniLM semantic retrieval with SQLite embedding cache, optional HyDE query expansion and cross-encoder reranking.
- Evidence-linked heuristic knowledge graph, SQLite snapshots, entity search and graph-based query expansion.
- Multi-step specialist research workflow with deterministic query planning, evidence retrieval, grounded synthesis and citation-reference checks.
- Text-level version comparison and rule-based contradiction candidate detection with document/page evidence.
- Retrieval metrics, reviewed-reference answer metrics, human-annotated claim audit, and an answer grounding screen that checks citation references plus lexical overlap. These are review aids, not automatic truth or entailment judges.
- Persistent SQLite account security, PBKDF2 password hashing, admin/member roles, document grants, access filtering and audit log.
- Optional Redis/Celery background ingestion; synchronous ingestion remains available.
- Optional local voice input using faster-whisper and offline TTS using pyttsx3 (`requirements-voice.txt`). Optional dependencies are not part of the core install.
- Opt-in Gemini multimodal PDF chart/figure analysis with an explicit UI privacy consent step. Selected rendered pages are sent to the configured Gemini service.
- Streamlit UI for documents, Q&A, multi-step research, graph, analysis, evaluation, settings and admin controls; administrator-only workspace backup and restore with SHA-256 manifest validation and path-traversal checks.

## Verification in this coding environment
- `python -m py_compile app.py documind/*.py` — passed.
- `python -m pytest -q` — 44 tests passed, including Excel/PowerPoint embedded chart extraction and backup/restore integrity tests.
- Streamlit, Docker and Docker Compose browser/runtime tests have not been run in this environment.
- Voice packages and Whisper model weights have not been installed or tested end-to-end.
- Gemini visual analysis has not been run against a real API key/document. The test suite covers dependency/configuration guards.
- Semantic retrieval and reranking model weights still require download and quality validation.

## Remaining work / validation
- Validated semantic claim-level entailment/hallucination scoring remains unimplemented; the grounding screen is lexical and warning-oriented.
- Validate voice capture, Whisper multilingual transcription, and TTS on supported deployment OSes.
- Validate chart interpretation with real charts, tables, low-resolution scans and mixed-language documents.
- Broader real-document testing for graph extraction, contradictions, version comparison, XLSX/PPTX chart objects and access-control edge cases.
- Streamlit browser tests, Docker/Compose execution and deployment validation.
- Backup/restore logic has unit coverage, but an end-to-end restore against a live deployment database and uploaded production documents still needs an operational rehearsal.

No default login credentials are shipped. The first admin is provisioned only when `DOCUMIND_ADMIN_PASSWORD` is configured. Core features remain free; optional third-party services may have their own usage costs, with local alternatives where practical.


## Previous continuation
- Added an answer grounding screen in Ask DocuMind: checks whether cited document/page references exist in retrieved evidence and calculates lexical overlap per answer sentence. Low overlap, missing references and uncited sentences are flagged for review. This is not semantic entailment or an automatic hallucination detector.
- Added XLSX ingestion by worksheet and PPTX ingestion by slide, including text and tables. Worksheet/slide index is retained as the source page reference. At that stage, embedded Office chart data extraction had not yet been added.
- Added three grounding audit tests and two Office ingestion tests. Automated suite at that stage: 39 passed.


## Latest continuation (December 25, 2026)
- XLSX ingestion now extracts embedded chart series names, category labels and numeric values into searchable evidence segments.
- PPTX ingestion now extracts embedded chart series names, category labels and values into slide evidence. Chart visual styling, complex combo charts and embedded images are not visually interpreted by these extractors.
- Added administrator-only workspace backup/restore controls. Backups include a SHA-256 manifest; SQLite databases are snapshotted through SQLite's backup API; restore validates archive paths and checksums before writing.
- Added backup round-trip, tamper detection, path traversal, XLSX chart and PPTX chart tests.
- Latest automated suite: 44 passed; Python compilation passed. Streamlit browser, Docker and deployment runtime remain unverified.

## Fix pass (December 26, 2026)
- Dashboard quick actions are now real buttons; sidebar has a phone hint.
- Session state is cleared on login, logout and deactivation (previously history could reach the next user).
- Document deletion needs confirmation and clears grants, graph snapshot and embedding cache.
- Metadata saves are atomic; failed uploads leave no orphan file; Docker honours $PORT.
- Verified: py_compile; a smoke test of deletion permissions/grant cleanup (PyMuPDF stubbed).
- NOT run: pytest suite (including new tests/test_navigation.py), Streamlit UI, Docker, Render. The 44-pass result above predates these changes.
- Open: the reported Render navigation freeze is not reproduced. Check Render logs for restarts/memory errors.
