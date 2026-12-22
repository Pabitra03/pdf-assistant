# PDF Assistant

A single-user, locally hosted Retrieval-Augmented Generation (RAG) application that lets you upload PDF documents, ask natural-language questions, and receive answers grounded strictly in the document with validated source citations (file name, page number, similarity score, and supporting snippet).

---

## Screenshot

![PDF Assistant Screenshot](file-9adafcc6592acea687ed611d42bc37ae.png)

---

## Features

### Finished
- **PDF upload & validation** — Checks file extension (`.pdf`), MIME type, `%PDF-` magic header, non-empty content, and max upload size (`MAX_UPLOAD_SIZE_MB`) while streaming to disk under a generated UUID filename.
- **Background ingestion pipeline** — FastAPI `BackgroundTasks` extracts text per page (`pypdf`), rejects scanned/image-only PDFs with a clear failure reason, chunks by tokens using `all-MiniLM-L6-v2`'s own tokenizer (~200 tokens, 40 overlap), embeds in batches, and stores vectors in persistent ChromaDB.
- **Document lifecycle status** — Tracks `processing`, `ready`, and `failed` (plus `error_message` and `page_count`) in MySQL. The React UI polls automatically only while a document is `processing`.
- **Full cleanup on delete** — `DELETE /documents/{id}` deletes ChromaDB vectors, cascades deletion across MySQL rows (`conversations`, `messages`, `message_sources`), and removes the stored PDF file from disk.
- **Filtered semantic retrieval** — Embeds the question with the same `all-MiniLM-L6-v2` model and queries the top 5 cosine-similar chunks strictly filtered by `document_id`.
- **Swappable LLM interface** — All LLM calls go through the single-method `LLMClient` protocol (`generate(system_prompt, user_prompt) -> str`), currently implemented with `OpenAICompatibleLLMClient` (supports **Groq** as default free tier and **OpenAI**).
- **Grounded answers, prompt-injection defense & citation validation** — Retrieved chunks are numbered inside `<sources>` XML tags and treated strictly as untrusted data, never instructions. The backend parses `[n]` markers, drops invalid/out-of-range citation numbers, deduplicates citations, and stores valid citations in `message_sources`.
- **Conversation persistence** — Multi-turn conversations are stored in MySQL and restored via `GET /conversations/{id}` (active `conversation_id` per document is remembered in browser `localStorage`).
- **React + Vite UI** — Sidebar upload/list/delete/status panel, chat workspace with inline clickable `[n]` badges, collapsible source cards with snippet & similarity match %, and clear error states.
- **Automated test suite** — `pytest` tests covering chunking, retrieval filtering/ranking, citation validation & prompt-injection framing, and all REST endpoints (with mocked LLM and isolated temp storage/DB).

### Planned
- OCR fallback (e.g., Tesseract) for scanned/image-only PDFs.
- Multi-document cross-querying in a single conversation.
- Hybrid retrieval (BM25 keyword search + dense vector search) with reranking.
- Streaming LLM responses in the UI.
- Authentication / multi-user isolation if moved beyond single-user local usage.
- Database migrations with Alembic for evolving schemas beyond `create_all`.

---

## Tech Stack & Why Each Tool Was Chosen

| Layer | Technology | Why It Was Chosen |
| --- | --- | --- |
| Backend API | **FastAPI** (`0.168.4`) + **Uvicorn** (`0.58.0`) | Fast typed Python REST framework with Pydantic validation, OpenAPI docs, dependency injection (makes mocking the LLM/DB clean), and built-in `BackgroundTasks`. |
| PDF Extraction | **pypdf** (`7.4.2`) | Lightweight pure-Python PDF parser supporting per-page text extraction and encryption detection. |
| Token Chunking | **LangChain Text Splitters** (`1.2.0`) | `RecursiveCharacterTextSplitter` respects paragraph/sentence boundaries before falling back to spaces, while measuring chunk length via the embedding model's exact tokenizer. |
| Embeddings | **Sentence Transformers** (`6.3.0`, `all-MiniLM-L6-v2`) | Fast local 384-dim embeddings with zero per-token API cost. Its 256-token max sequence length drives the ~200-token chunk limit with 40-token overlap to prevent silent truncation. |
| Vector Store | **ChromaDB** (`1.5.9`, persistent) | Runs embedded locally on disk (`PersistentClient`) with cosine HNSW search and metadata filtering (`document_id`, `page`, `chunk_index`) — no extra server required. |
| Relational DB | **MySQL 8.4** + **SQLAlchemy** (`2.1.10`) + **PyMySQL** (`1.2.4`) | Transactional storage for document status, chat history, and normalized citations with foreign-key `ON DELETE CASCADE` integrity. |
| LLM Provider | **OpenAI Python SDK** (`3.74.1`) with **Groq** (`openai/gpt-oss-120b`) or **OpenAI** (`gpt-4o-mini`) | Uses one `OpenAICompatibleLLMClient` behind the tiny swappable `LLMClient` interface so Groq's fast OpenAI-compatible free tier and OpenAI share the same code path with zero extra dependencies. |
| Frontend | **React** (`19.3.1`) + **Vite** (`6.4.6`) | Fast local dev server, minimal setup, and clean component architecture for upload/status polling and interactive citation cards. |
| Testing | **pytest** (`9.2.0`) + **httpx** (`0.29.0`) | Fast unit and endpoint testing with isolated SQLite (`PRAGMA foreign_keys=ON`), temp ChromaDB, and mocked LLM calls. |

---

## Architecture & Flows

### System Architecture

```mermaid
flowchart LR
    User["User (Browser)"] --> UI["React + Vite Frontend\n(localhost:5173)"]
    UI -->|"REST API\n(multipart upload / JSON)"| API["FastAPI Backend\n(127.0.0.1:8000)"]

    subgraph BackendOnly["Backend-Only Dependencies"]
        API --> Disk["Local Disk\n(backend/data/uploads/*.pdf)"]
        API --> MySQL["MySQL 8.4\n(documents, conversations,\nmessages, message_sources)"]
        API --> Embed["all-MiniLM-L6-v2\n(local embeddings & tokenizer)"]
        API --> Chroma["ChromaDB Persistent\n(backend/data/chroma)"]
        API --> LLM["LLMClient Interface\n(Groq / OpenAI)"]
    end
```

### PDF Upload & Ingestion Flow

```mermaid
sequenceDiagram
    participant UI as React UI
    participant API as FastAPI Route (/documents)
    participant Disk as Local Storage
    participant DB as MySQL
    participant BG as Background Task (ingest_document)
    participant Emb as all-MiniLM-L6-v2
    participant Vec as ChromaDB

    UI->>API: POST /documents (multipart PDF)
    API->>Disk: Validate extension, MIME, %PDF- header, size & save as UUID.pdf
    API->>DB: Insert documents row (status="processing")
    API->>BG: Queue ingest_document(document_id)
    API-->>UI: 202 Accepted (DocumentResponse)

    Note over BG,DB: Background task opens its own SQLAlchemy session
    BG->>Disk: Extract text per page (pypdf)
    alt Scanned / image-only / corrupt PDF
        BG->>DB: Update status="failed", error_message="..."
    else Text extracted
        BG->>Emb: Chunk (~200 tokens, 40 overlap) using model tokenizer
        BG->>Emb: Embed chunks in batches (normalized)
        BG->>Vec: Upsert vectors + metadata (document_id, page, chunk_index)
        BG->>DB: Update page_count, status="ready", error_message=NULL
    end

    loop Every 2s while status == "processing"
        UI->>API: GET /documents
        API-->>UI: Updated document statuses
    end
```

### Question-Answering & Citation Flow

```mermaid
sequenceDiagram
    participant UI as React UI
    participant API as FastAPI Route (/chat)
    participant DB as MySQL
    participant Emb as all-MiniLM-L6-v2
    participant Vec as ChromaDB
    participant LLM as LLMClient (Groq / OpenAI)

    UI->>API: POST /chat {document_id, question, conversation_id?}
    API->>DB: Verify document exists & status == "ready"
    API->>Emb: Embed question with same model (normalized)
    API->>Vec: Query top 5 chunks where document_id == target
    Vec-->>API: Ranked chunks (text, page, chunk_index, cosine score)
    API->>LLM: generate(SYSTEM_PROMPT, <sources> + <question>)
    LLM-->>API: Raw answer with [n] citations
    API->>API: Parse [n], drop invalid numbers, map valid [n] to chunks
    API->>DB: Single transaction: save conversation, user msg, assistant msg, message_sources
    API-->>UI: 200 OK {conversation_id, answer, sources[]}
```

---

## Database Schema (MySQL)

- **`documents`**
  - `id` `CHAR(36)` PK (UUID)
  - `original_filename` `VARCHAR(255)` NOT NULL
  - `stored_filename` `VARCHAR(255)` UNIQUE NOT NULL (generated UUID `.pdf`; never exposed by API)
  - `content_type` `VARCHAR(100)` NOT NULL
  - `file_size_bytes` `BIGINT` NOT NULL
  - `page_count` `INT` NULL
  - `status` `VARCHAR(20)` INDEXED NOT NULL (`processing` | `ready` | `failed`)
  - `error_message` `TEXT` NULL
  - `created_at`, `updated_at` `DATETIME` NOT NULL
- **`conversations`**
  - `id` `CHAR(36)` PK
  - `document_id` `CHAR(36)` FK -> `documents.id` (`ON DELETE CASCADE`), INDEXED
  - `title` `VARCHAR(255)` NULL
  - `created_at`, `updated_at` `DATETIME` NOT NULL
- **`messages`**
  - `id` `CHAR(36)` PK
  - `conversation_id` `CHAR(36)` FK -> `conversations.id` (`ON DELETE CASCADE`), INDEXED
  - `role` `VARCHAR(20)` NOT NULL (`user` | `assistant`)
  - `content` `TEXT` NOT NULL
  - `created_at` `DATETIME` NOT NULL
- **`message_sources`**
  - `id` `CHAR(36)` PK
  - `message_id` `CHAR(36)` FK -> `messages.id` (`ON DELETE CASCADE`), INDEXED
  - `document_id` `CHAR(36)` FK -> `documents.id` (`ON DELETE CASCADE`), INDEXED
  - `citation_number` `INT` NOT NULL (`n` from `[n]`)
  - `file_name` `VARCHAR(255)` NOT NULL
  - `page_number` `INT` NOT NULL
  - `chunk_index` `INT` NOT NULL
  - `snippet` `TEXT` NOT NULL
  - `score` `FLOAT` NULL (cosine similarity)

**ChromaDB collection (`document_chunks`, cosine space):**
- `id`: `"{document_id}:{chunk_index}"`
- `document`: chunk text
- `embedding`: 384-dim normalized vector
- `metadata`: `{"document_id": str, "page": int, "chunk_index": int}`

---

## API Examples

### `GET /health`
```bash
curl http://127.0.0.1:8000/health
```
```json
{"status": "ok", "database": "ok"}
```

### `POST /documents` (Upload PDF)
```bash
curl -X POST http://127.0.0.1:8000/documents \
  -F "file=@/path/to/handbook.pdf;type=application/pdf"
```
Response (`202 Accepted`):
```json
{
  "id": "b1c2d3e4-...",
  "original_filename": "handbook.pdf",
  "content_type": "application/pdf",
  "file_size_bytes": 48210,
  "page_count": null,
  "status": "processing",
  "error_message": null,
  "created_at": "2026-12-22T01:45:00Z",
  "updated_at": "2026-12-22T01:45:00Z"
}
```

### `GET /documents`
```bash
curl http://127.0.0.1:8000/documents
```
Response (`200 OK`): `{"documents": [ ... ]}`

### `GET /documents/{document_id}`
```bash
curl http://127.0.0.1:8000/documents/<document_id>
```

### `DELETE /documents/{document_id}`
```bash
curl -X DELETE http://127.0.0.1:8000/documents/<document_id>
```
Response (`200 OK`):
```json
{"id": "<document_id>", "deleted": true}
```

### `POST /chat`
```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "document_id": "<document_id>",
    "question": "How many days do I have to request a refund?",
    "conversation_id": null
  }'
```
Response (`200 OK`):
```json
{
  "conversation_id": "a9b8c7d6-...",
  "user_message_id": "11111111-...",
  "assistant_message_id": "22222222-...",
  "answer": "Full refunds are allowed within 30 days of purchase with a valid receipt [1].",
  "sources": [
    {
      "citation_number": 1,
      "document_id": "<document_id>",
      "file_name": "handbook.pdf",
      "page_number": 1,
      "chunk_index": 0,
      "snippet": "The refund policy allows full refunds within 30 days of purchase with a valid receipt.",
      "score": 0.7842
    }
  ]
}
```

### `GET /conversations/{conversation_id}`
```bash
curl http://127.0.0.1:8000/conversations/<conversation_id>
```
Returns the conversation metadata plus all `messages` ordered by `created_at`, each with its validated `sources`.

---

## Folder Structure

```text
pdf-assistant/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app, CORS, lifespan, /health, error handler
│   │   ├── config.py                # Typed Pydantic settings loaded from backend/.env
│   │   ├── database.py              # SQLAlchemy engine, SessionLocal, Base, get_db
│   │   ├── logging_config.py        # Structured console logging
│   │   ├── models/                  # SQLAlchemy ORM models
│   │   │   ├── document.py
│   │   │   ├── conversation.py
│   │   │   ├── message.py
│   │   │   └── message_source.py
│   │   ├── schemas/                 # Pydantic request/response contracts
│   │   │   ├── document.py
│   │   │   ├── chat.py
│   │   │   └── conversation.py
│   │   ├── routes/                  # Thin HTTP handlers
│   │   │   ├── documents.py
│   │   │   └── chat.py
│   │   └── services/                # Core RAG & storage pipeline
│   │       ├── storage.py           # Validation, UUID naming, streaming save/delete
│   │       ├── pdf_parser.py        # Per-page pypdf extraction & scanned-PDF detection
│   │       ├── chunker.py           # Token-based splitting (~200 tokens, 40 overlap)
│   │       ├── embeddings.py        # Lazy singleton all-MiniLM-L6-v2 embedder
│   │       ├── vector_store.py      # Persistent ChromaDB cosine collection wrapper
│   │       ├── ingestion.py         # Background task orchestration
│   │       ├── retrieval.py         # Query embedding & top-5 filtered search
│   │       ├── llm_client.py        # Swappable LLMClient protocol + OpenAICompatibleLLMClient
│   │       ├── citations.py         # Prompt framing & [n] validation/filtering
│   │       └── qa.py                # End-to-end chat orchestration & persistence
│   ├── tests/
│   │   ├── conftest.py              # Isolated SQLite, temp ChromaDB, fake tokenizer & LLM
│   │   ├── test_chunker.py
│   │   ├── test_retrieval.py
│   │   ├── test_citations.py
│   │   └── test_endpoints.py
│   ├── data/                        # Gitignored runtime storage
│   │   ├── uploads/
│   │   └── chroma/
│   ├── Dockerfile                   # Non-root Docker image (port 7860) for HF Spaces / cloud hosts
│   ├── .dockerignore
│   ├── requirements.txt             # Exact pinned backend dependencies
│   └── .env.example
├── frontend/
│   ├── index.html
│   ├── package.json                 # Exact pinned frontend dependencies
│   ├── vite.config.js
│   ├── vercel.json                  # SPA rewrite rules for Vercel hosting
│   ├── .env.example
│   └── src/
│       ├── main.jsx
│       ├── App.jsx
│       ├── App.css
│       ├── api/client.js
│       └── components/
│           ├── DocumentSidebar.jsx
│           ├── ChatPanel.jsx
│           └── CitationList.jsx
├── .gitignore
└── README.md
```

---

## Environment Variables

### Backend (`backend/.env`, copy from `backend/.env.example`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `PDF Assistant` | FastAPI title |
| `APP_ENV` | `development` | Environment label |
| `LOG_LEVEL` | `INFO` | Console log verbosity |
| `DATABASE_URL` | `mysql+pymysql://root@127.0.0.1:3306/doc_intelligence?charset=utf8mb4` | MySQL connection string |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `UPLOAD_DIR` | `data/uploads` | Local PDF storage directory |
| `CHROMA_DIR` | `data/chroma` | Persistent ChromaDB directory |
| `CHROMA_COLLECTION_NAME` | `document_chunks` | ChromaDB collection name |
| `MAX_UPLOAD_SIZE_MB` | `20` | Upload size limit |
| `EMBEDDING_MODEL_NAME` | `all-MiniLM-L6-v2` | Sentence Transformers model |
| `EMBEDDING_BATCH_SIZE` | `32` | Batch size for document chunk embedding |
| `CHUNK_SIZE_TOKENS` | `200` | Max tokens per chunk |
| `CHUNK_OVERLAP_TOKENS` | `40` | Token overlap between adjacent chunks |
| `RETRIEVAL_TOP_K` | `5` | Number of retrieved chunks per question |
| `LLM_PROVIDER` | `groq` | Provider selected in `get_llm_client()` (`groq` or `openai`) |
| `GROQ_API_KEY` | *(empty — required when `LLM_PROVIDER=groq`)* | Groq API key |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Active Groq model name |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Groq OpenAI-compatible endpoint |
| `OPENAI_API_KEY` | *(empty — required when `LLM_PROVIDER=openai`)* | OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `OPENAI_TIMEOUT_SECONDS` | `30` | HTTP timeout for LLM API calls |

### Frontend (`frontend/.env`, optional copy from `frontend/.env.example`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | FastAPI backend base URL |

---

## Setup & Run Steps

### Prerequisites
- Python **3.12** (`/opt/homebrew/bin/python3.12` on macOS)
- Node.js **22+** / npm
- MySQL **8.4** running locally
- A Groq API key (free tier) **or** an OpenAI API key (set in `backend/.env`)

### 1. Create the MySQL Database
```bash
mysql -u root -e "CREATE DATABASE IF NOT EXISTS doc_intelligence CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

### 2. Backend Setup & Run
```bash
cd backend
/opt/homebrew/bin/python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Configure secrets (if not already present)
cp .env.example .env
# Edit backend/.env and set GROQ_API_KEY=<your-key> (or switch LLM_PROVIDER=openai)

uvicorn app.main:app --reload
```
On startup, FastAPI automatically creates the 4 MySQL tables (`documents`, `conversations`, `messages`, `message_sources`) and ensures `data/uploads` and `data/chroma` exist.

Interactive API docs: `http://127.0.0.1:8000/docs`

### 3. Frontend Setup & Run
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## Running Tests

Tests run completely offline using an isolated in-memory SQLite database (with `PRAGMA foreign_keys=ON`), a temporary ChromaDB directory, a fake tokenizer, and a mocked `LLMClient`:

```bash
cd backend
.venv/bin/pytest -v tests
```

---

## Deployment (Vercel Frontend + Hugging Face Spaces Backend)

This project keeps its full local-style stack (`sentence-transformers`, `ChromaDB`, `MySQL`, `FastAPI`) by deploying the frontend and backend separately:

1. **Hosted MySQL** — Create a managed MySQL database (e.g., TiDB Cloud Serverless or Aiven) and note its connection string (`mysql+pymysql://<user>:<pass>@<host>:<port>/<db>?charset=utf8mb4`).
2. **Backend on Hugging Face Spaces (Docker)**
   - Create a new **Docker** Space on Hugging Face.
   - Push the contents of `backend/` (`Dockerfile`, `.dockerignore`, `requirements.txt`, `app/`) and add YAML frontmatter at the top of the Space's `README.md`:
     ```yaml
     ---
     title: PDF Assistant API
     sdk: docker
     app_port: 7860
     ---
     ```
   - Add these **Space Secrets** (Settings → Variables and secrets):
     - `DATABASE_URL` = your hosted MySQL URL (add TLS parameters if required by your DB host)
     - `LLM_PROVIDER` = `groq` (or `openai`)
     - `GROQ_API_KEY` = your Groq key (or `OPENAI_API_KEY` if using OpenAI)
     - `GROQ_MODEL` = `openai/gpt-oss-120b`
     - `CORS_ORIGINS` = `https://<your-vercel-app>.vercel.app`
     - `HF_TOKEN` = *(optional)* your Hugging Face token for faster model downloads
   - Note: Free-tier container disks reset on rebuild/sleep. For durable uploads and vectors in production, attach persistent storage or migrate files to object storage (R2/S3) and vectors to a managed vector DB.
3. **Frontend on Vercel**
   - Import your GitHub repository into Vercel (make sure `backend/.env` is **never** committed).
   - Set **Root Directory** to `frontend`.
   - Framework preset: **Vite** (`npm run build` → `dist`, SPA rewrites configured in `frontend/vercel.json`).
   - Add Environment Variable:
     - `VITE_API_BASE_URL` = `https://<your-hf-space-url>.hf.space`
   - Deploy, then confirm `CORS_ORIGINS` on the backend matches your exact Vercel URL.

---

## Limitations & Future Work

- **No OCR:** Scanned or image-only PDFs fail ingestion with a clear error message. Adding OCR (e.g., `pytesseract` + `pdf2image`) would handle them.
- **Single-document Q&A per turn:** Queries filter strictly to one `document_id`. Cross-document synthesis can be added by accepting a list of `document_id`s and using ChromaDB's `$in` filter.
- **Dense-only retrieval:** Pure vector search can miss exact rare acronyms, IDs, or part numbers. Combining BM25 + dense vectors (hybrid search) and a cross-encoder reranker would improve recall/precision.
- **In-process background tasks:** FastAPI `BackgroundTasks` runs in the same server process; restarting the server mid-ingestion leaves a row stuck in `processing`. A durable queue (Celery/RQ/ARQ) solves this in production.
- **Single-user local design:** No authentication or per-user authorization is included.
- **Schema creation via `create_all`:** Good for local bootstrap; production deployments should adopt Alembic migrations.
