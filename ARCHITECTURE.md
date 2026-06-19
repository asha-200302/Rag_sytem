# EduGuideAI Architecture

## RAG Pipeline Overview

```mermaid
flowchart TD
    A[User Browser] -->|Upload/Query| B[Flask API (`app.py`)]
    B --> C{Request Type}
    C -->|Upload| D[Document Ingestion]
    C -->|Workflow| E[Retrieval + Prompt]
    D --> D1[Accept PDF/TXT]
    D1 --> D2[Parse content]
    D2 --> D3[Chunk text + metadata]
    D3 --> F[Document Store (`document_store.py`)]
    E --> E1[Input validation / guardrails]
    E1 --> E2[Fetch all chunks]
    E2 --> E3[Top-k retrieval (`retrieval.py`)]
    E3 --> E4[Rerank candidates]
    E4 --> E5[Build prompt with context]
    E5 --> G[LLM generation (`llm.py`)]
    G --> H[Reply or fallback]
    H --> I[Response JSON to frontend]
    F --> E2
    G -->|failure| J[Fallback to raw chunks]
    E1 -->|injection detected| K[Reject request]
```

## Component Breakdown

- **Frontend (`index.html`, `script.js`)**
  - Upload documents and trigger workflow queries.
  - Displays results, sources, raw fallback content, and status messages.

- **Flask API (`app.py`)**
  - Handles `/upload`, `/documents`, `/delete-document`, `/workflow`, and static file routes.
  - Enforces allowed file types and query validation.
  - Calls document ingestion, retrieval, prompt building, and LLM generation.

- **Document Store (`document_store.py`)**
  - Ingests PDFs and text files.
  - Splits document content into chunks with metadata such as `doc_name`, `page_number`, `chunk_index`, and `text`.
  - Stores documents and chunks in memory or persistent structures accessible by retrieval.

- **Retrieval Pipeline (`retrieval.py`)**
  - `top_chunks(query, chunks, top_k)` performs similarity search over chunks.
  - `rerank(query, candidates, top_k)` refines top candidates.
  - `build_prompt(query, selected, workflow_type)` assembles the prompt for the LLM.
  - `check_injection(query)` protects against prompt injection or unsafe queries.

- **LLM Interface (`llm.py`)**
  - Loads `GOOGLE_API_KEY` from environment / `.env`.
  - Creates the generative model lazily and supports fallback model names.
  - `safe_generate()` returns a generated reply when possible.
  - If generation fails, it returns `fallback: True` plus raw extracted chunks.

## Guardrails and Fallbacks

- **Guardrails**
  - File type validation: only `.pdf` and `.txt` are accepted.
  - Query validation: empty queries are rejected.
  - Injection check: suspicious input is blocked in `check_injection()`.
  - Model availability: `has_model()` only passes if `GOOGLE_API_KEY` exists.

- **Fallback mechanism**
  - If the LLM call fails, the API still returns `success: true` with a warning.
  - It includes raw retrieved chunks as the fallback answer.
  - This prevents the workflow from failing silently and preserves retrieval value.

## Prompt Workflow

1. User submits a query.
2. The backend retrieves the most relevant chunks from uploaded documents.
3. The prompt builder injects the query and selected context into a prompt template.
4. The model generates a reply based on retrieved evidence.
5. If generation fails, the system returns raw evidence and error details.

## Key Files

- `app.py` — request orchestration and endpoint handling.
- `document_store.py` — ingestion and chunk index management.
- `retrieval.py` — retrieval, reranking, prompt construction, safety checks.
- `llm.py` — environment loading, model invocation, response normalization, fallback.
- `script.js` — browser-side workflow, status handling, and debug display.
