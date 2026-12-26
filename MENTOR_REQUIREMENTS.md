# Mentor PDF (Project 5) traceability
Status "code" means written but not run end to end.

| Requirement | Status |
|---|---|
| PDF and Word ingestion, multiple documents | code |
| Chunking (sentence-aware, own code rather than NLTK) | code |
| Embeddings bge-small, FAISS + BM25 hybrid | code |
| Gemini / Ollama / local Mistral (llama.cpp) | code, no model tested |
| Custom RAG pipeline (no LangChain) | code |
| Citations with document and page (Word uses segment numbers) | partial |
| Conversation context | code, simple heuristic |
| Out-of-scope refusal | heuristic, zero hallucination not proven |
| HyDE, cross-encoder reranking, agentic workflow | code; agents are deterministic |
| Voice input and spoken answers | code, optional packages |
| Celery + Redis, Docker, CPU/RAM monitoring | code |
| Streamlit upload, chat, history | code |
| AWS EC2 + S3 | guide and code, not deployed |
| AWS Lambda processing | not implemented |
| Latency under 5 s, retrieval accuracy over 90% | not measured |
