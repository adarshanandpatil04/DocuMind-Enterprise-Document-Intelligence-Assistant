# DocuMind – Enterprise Document Intelligence Assistant

A Python + Streamlit document intelligence workspace for PDF/DOCX/XLSX/PPTX ingestion, multi-document search, evidence-grounded Q&A, summaries, extraction, comparisons, knowledge-graph hints, and system monitoring.

## What works in this package
- PDF, DOCX, XLSX and PPTX upload, text extraction, page/chunk metadata, multi-document indexing; PDF table extraction and optional OCR of embedded image text when Tesseract is installed. Embedded Excel and PowerPoint chart series names, category labels and values are also extracted into searchable evidence.
- BM25 keyword retrieval and evidence passages with document/page references. Optional MiniLM semantic retrieval combines with BM25 (55/45 normalized weighting) and caches vectors in SQLite when enabled.
- Grounded extractive answers by default; optional Gemini or Ollama generation.
- Optional HyDE-style query expansion and optional cross-encoder reranking.
- Extractive executive/detailed summaries, key date/amount/email/percentage extraction.
- Line-level text comparison for two documents, candidate contradiction detection, risk/clause scan and duplicate detection.
- Evidence-linked knowledge graph with heuristic entity candidates, sentence co-occurrence evidence, SQLite snapshots and optional graph query expansion.
- Multi-step research workflow with query planning, evidence retrieval, synthesis and citation-reference checks.
- Optional Redis/Celery background ingestion; synchronous uploads work without Redis.
- Retrieval and reference-answer evaluation metrics.
- Persistent SQLite accounts with PBKDF2 password hashing, admin/member roles, account activation controls, document sharing (viewer/editor), server-side retrieval filtering, and audit events.
- Administrator console for account management, document grants/revocation, and audit review. No public self-registration or shipped default credentials.
- CPU/RAM monitoring, JSONL retrieval evaluation (keyword recall, document recall@k, MRR, citation-page accuracy and retrieval latency), Markdown report download.
- Responsive Streamlit interface, Dockerfile and compose configuration.

## Important honesty note
This is a complete runnable student-project foundation, not a certified enterprise DMS or legal/medical decision system. Advanced capabilities such as robust contradiction resolution, chart/figure visual interpretation, calibrated claim-level faithfulness detection, fully autonomous multi-agent orchestration and browser-native voice capture require further integration and validation. The current graph and contradiction tools are heuristic and require review. The interface does not label these as fully solved. Never rely on automated risk flags as legal advice.

## Run locally
1. Install Python 3.10 or 3.11.
2. Create a virtual environment:
   ```bash
   python -m venv .venv
   # Windows: .venv\\Scripts\\activate
   # macOS/Linux: source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and set `DOCUMIND_ADMIN_PASSWORD` to a unique password of at least 10 characters. Leave no default password in the file.
5. Start:
   ```bash
   streamlit run app.py
   ```
6. On first launch, the `admin` account is provisioned from `DOCUMIND_ADMIN_PASSWORD`; sign in with username `admin` and that password. Additional accounts can be created from the Admin Console. If the database already has an administrator, changing the environment variable does not reset that account password.

## Optional LLM modes
- **Extractive (default):** no API key; returns evidence sentences from retrieved passages.
- **Gemini:** set `DOCUMIND_LLM=gemini` and `GEMINI_API_KEY=...`.
- **Ollama:** install Ollama separately, pull a small model such as `qwen2.5:3b`, set `DOCUMIND_LLM=ollama`, `OLLAMA_MODEL=qwen2.5:3b`. Speed depends on laptop resources. A GPU is not required, but CPU inference can be slow.

## Docker
```bash
cp .env.example .env
# Edit .env and set your password
docker compose up --build
```
Open http://localhost:8501.

## Evaluation file format
One JSON object per line:
```json
{"question":"What is the renewal period?","expected_keywords":["renewal","12 months"]}
```
Optional fields `expected_documents` (or `expected_document`) and `expected_page` enable document recall@k, MRR and citation-page checks. These are ground-truth retrieval checks, not a complete answer-faithfulness benchmark.

## Data and privacy
Documents are stored locally in `data/uploads`, metadata in `data/metadata.json`, and accounts, grants and audit events in `data/documind_security.sqlite3`. Protect the entire data folder and `.env`. Document visibility is enforced in the application retrieval layer. This remains a single-instance student deployment; production use should add HTTPS, hardened session management, database backups, encrypted storage and operational monitoring.

## Troubleshooting
- Scanned/image-only PDF: OCR is attempted for embedded PDF images when Tesseract and Python OCR packages are installed. Install the Tesseract system binary and enable `DOCUMIND_OCR_ENABLED=true`; OCR accuracy depends on image quality and language packs. The current OCR extracts text, not chart semantics.
- Large uploads: synchronous processing is the default. For background processing, enable the background option in Documents and run the Redis/Celery services with Docker Compose.
- Empty retrieval: try terms that appear in the document, or switch to Gemini/Ollama for generation after retrieval.
- Model downloads: Enable semantic retrieval in the Ask page or set `DOCUMIND_SEMANTIC_SEARCH=true`. Sentence Transformers downloads the configured model on first use; the default BM25 path does not require a model download. Embeddings are cached in `data/embedding_cache.sqlite3`.

## Suggested project structure
`app.py` is the Streamlit UI. `documind/` contains storage, retrieval, answer generation, analysis, evaluation, security and monitoring modules.

## Knowledge graph and multi-step research

The Knowledge Graph page builds evidence-linked candidate entities and sentence co-occurrence links from documents visible to the signed-in user. Graph snapshots are stored in `data/knowledge_graph.sqlite3`. Entity extraction is heuristic; co-occurrence must not be interpreted as a verified relationship.

The Multi-step Research page splits compound questions into focused searches, retrieves supporting passages, synthesises an answer, and checks citation document/page references against the retrieved evidence. This is a deterministic specialist workflow rather than a set of autonomous independent agents. The citation check validates references, not the factual entailment of every generated claim.

Research & Analysis also includes line-level text comparison for two selected documents, rule-based candidate contradiction detection, and answer evaluation against reviewed reference answers. These outputs require human review, especially for units, context, semantic equivalence and entailment. The answer-evaluation metrics are lexical/reference checks, not a calibrated faithfulness score.

## Optional background ingestion (Celery + Redis)

Normal synchronous upload remains available without Redis. For background ingestion, install the requirements, configure `DOCUMIND_REDIS_URL`, and start the stack with `docker compose up --build`. The Compose stack starts the Streamlit app, Redis and a Celery worker. In the Documents page, enable **Process in background** before submitting uploads. The worker uses the same shared `data` volume and document access controls. Redis/Celery are self-hostable; no paid service is required.


## Evaluation dataset examples

Retrieval evaluation (`question`, `expected_keywords`, optional document/page fields):

```jsonl
{"question":"What is the payment period?","expected_keywords":["payment period","30 days"],"expected_document":"Policy.pdf","expected_page":3}
```

Answer evaluation requires a reviewed reference answer; optional expected citations are document/page pairs:

```jsonl
{"question":"What is the payment period?","expected_answer":"The payment period is 30 days.","expected_citations":[{"document":"Policy.pdf","page":3}]}
```

The answer metrics are token-overlap and source-reference metrics. They are not a semantic entailment judge and should be used alongside human review.

## Optional voice and visual analysis

Voice controls appear on **Ask DocuMind**. They are optional and run locally: install `requirements-voice.txt` to enable faster-whisper transcription and pyttsx3 speech output. The first Whisper run downloads the configured model (`DOCUMIND_WHISPER_MODEL`, default `tiny`); CPU speed and language accuracy depend on the device and model. The core application works without these packages.

For chart/figure interpretation, choose **Chart and figure understanding (Gemini)** under Research & Analysis. This feature is disabled until the user explicitly consents in the UI, and sends rendered pages of selected PDFs to the configured Gemini service. It is optional and may incur provider usage charges. Verify all extracted chart values and descriptions against the original figure.

### Human-reviewed claim audit

The Evaluation & Monitoring page accepts JSONL claim annotations. Each row contains a `question` and a `claims` array; each claim has `claim`, `verdict` (`supported`, `unsupported` or `uncertain`), and optional `citations` containing `document` and `page`. The report calculates reviewer-label rates and whether cited document/page references were retrieved. This is an annotation workflow, not automatic truth detection or proof of entailment.


## Spreadsheet and presentation ingestion

XLSX files are indexed worksheet by worksheet, with worksheet names included in extracted text and worksheet numbers used as evidence page references. PPTX files are indexed slide by slide; text boxes and slide tables are extracted, and slide numbers are used as evidence page references. Embedded spreadsheet and PowerPoint charts are extracted as structured series names, category labels and values. This is data extraction, not visual interpretation of chart styling, complex combo-chart layouts, diagrams or embedded images; verify values against the original Office file.


### Answer grounding screen

After an answer is generated, Ask DocuMind can show a heuristic grounding screen. It checks whether cited document/page references appear in retrieved passages and measures lexical overlap between each sentence and its cited text. Uncited sentences, unavailable citations and low-overlap sentences are flagged for manual review. Word overlap is not entailment: paraphrases can be missed and matching terms do not prove correctness.


### Workspace backup and restore
Administrators can create a workspace backup and restore it from **Settings**. The ZIP contains uploaded originals, indexed metadata and application databases, with a SHA-256 manifest. SQLite files are snapshotted using SQLite's backup API. Restore validates the manifest, checksums and archive paths before writing. A restore overwrites matching paths; download a fresh backup first, perform restores while the app is in maintenance mode where possible, and restart the app afterwards. Keep backup files encrypted and access-controlled because they contain documents, accounts and audit data.
