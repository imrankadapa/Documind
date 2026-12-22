# DocuMind Project Documentation

> **Current source of truth:** [final_project.md](./final_project.md) covers
> implemented features, API behavior, and HEBCE limitations. This file remains
> a concise system and setup overview.

DocuMind is a local document-question-answering application. The React/Vite
frontend sends files and questions to a shared FastAPI backend. The backend
extracts text (using local Tesseract OCR when needed), indexes chunks with
Sentence Transformers and FAISS, combines dense and BM25 retrieval with
Reciprocal Rank Fusion, and uses local Ollama to
generate grounded answers with source metadata.

## Project structure

```text
DocuMind/
├── backend/
│   ├── main.py
│   ├── embedding_model.py
│   ├── graph_service.py
│   ├── requirements.txt
│   ├── services/document_service.py
│   ├── services/confidence_service.py
│   ├── tests/test_document_ocr.py
│   ├── tests/test_hybrid_retrieval.py
│   ├── tests/test_confidence.py
│   ├── tests/test_api_workflows.py
│   ├── uploads/
│   ├── documents.json
│   ├── texts.npy
│   └── vector.index
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── services/api.js
│   │   ├── main.jsx
│   │   └── style.css
│   ├── .env.example
│   └── package.json
├── README.md
├── PROJECT_DOCUMENTATION.md
└── final_project.md
```

`uploads/`, `documents.json`, `texts.npy`, and `vector.index` are generated or
updated by the backend and should not be edited manually.

## Processing flow

1. The frontend submits one or more files as multipart data using the `files`
   field.
2. FastAPI accepts PDF, TXT, DOCX, PNG, JPG, and JPEG extensions.
3. PDF pages use native text when it meets the configured threshold; otherwise
   each low-text page is rendered by PyMuPDF and passed to local Tesseract OCR.
   Image files use Tesseract directly. TXT and DOCX retain their existing
   extractors.
4. Extracted text is normalized, chunked, embedded, and indexed using the
   existing FAISS path. Stable chunk ID, document ID, original filename, file
   type, chunk number, and available page number are retained. The same stored
   chunks are the source for lexical BM25 retrieval.
5. `/llm` runs BM25 and FAISS candidate retrieval (20 each by default) on the
   selected documents. Reciprocal Rank Fusion adds `1 / (k + rank)` for each
   result list (default `k=60`), deduplicates by chunk ID, and orders the fused
   candidates deterministically.
6. The top five fused passages and their metadata are sent to the local Ollama
   `llama3.2` model. No second-stage reranking model is used.
7. The answer returns with source passages and filename/page/chunk/rank data,
   plus optional `bm25_score`, `distance`, and `rrf_score` diagnostics. The
   React UI renders answer Markdown without enabling raw HTML.

BM25 is reconstructed from the stored chunk records at process startup and
cached in memory. A successful upload, reindex, or service-level document
removal from the index rebuilds FAISS and BM25 under a shared lock. The
service-level removal helper does not delete the original upload file.
This avoids unsafe BM25 object serialization and keeps the lexical corpus
aligned with the active chunk store.
The API delete route also removes the associated original upload when its
stored path is known.

Chat messages shown by the UI are held in browser memory only. Uploaded document
metadata and original files persist in the backend. The API provides document
listing and deletion endpoints, while rename and download endpoints are not yet
implemented.

## Backend API

### `GET /health`

Returns the backend and optional Neo4j status, for example:

```json
{"backend": "ok", "neo4j": "disabled"}
```

### `GET /metrics`

Returns total requests, successful requests, error requests, and average
request duration in milliseconds.

### `POST /documents/upload`

Accepts multiple files under the multipart field `files`. Returns:

```json
{
  "message": "Uploaded 1 file(s)",
  "documents": [
    {
      "document_id": "generated-id",
      "filename": "report.pdf",
      "file_type": "pdf",
      "chunks": 4
    }
  ],
  "failed": []
}
```

Each failed file includes its filename and a useful processing error. OCR is
performed locally; missing Tesseract does not result in a false successful
empty document.

### `GET /llm`

Requires `query` and accepts repeated `document_ids` values to scope retrieval.
The response contains `answer`, `sources`, and `graph_facts`. Source records may
include filename, page, chunk number, rank, FAISS distance, BM25 score, RRF
score, and retrieved text. Existing response keys are retained.

The response is extended with `confidence`, `citations`, and `warnings`.
`confidence` contains the overall score and status, calibration status,
normalized component scores, claim verification counts and details. The engine
combines evidence relevance (45%), retrieval agreement (25%), evidence coverage
(20%), and source integrity (10%). Weights and thresholds are configurable
through `HEBCE_WEIGHT_*`, `HEBCE_HIGH_THRESHOLD`, and
`HEBCE_MEDIUM_THRESHOLD`.

The score is an uncalibrated heuristic: evidence relevance is a normalized
RRF/rank signal, and claim support is sentence-level lexical term coverage
rather than semantic entailment. Source citations are excluded from answer
claims. It is not a calibrated probability. No Cross-Encoder reranker is used.
Retrieval agreement compares each retriever's top candidates, limited to the
number of passages supplied to the answer model, so unused candidates do not
lower confidence.

## Configuration and installation

### Python backend

From the repository root, create/activate a virtual environment as desired and
install backend packages:

```powershell
Set-Location .\backend
python -m pip install -r requirements.txt
```

The backend needs Python packages in `backend/requirements.txt`, including
FastAPI, PyMuPDF, `pytesseract`, Pillow, Sentence Transformers, `rank-bm25`,
FAISS, Ollama, and the Neo4j driver.

### Tesseract executable

`pytesseract` is a wrapper; install the Tesseract OCR program separately.

- **Windows:** install Tesseract with the
  [UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki) and
  add `tesseract.exe` to `PATH`. If needed, set `TESSERACT_CMD` to its full
  executable path in the same terminal before starting FastAPI.
- **Debian/Ubuntu Linux:**

  ```bash
  sudo apt update
  sudo apt install tesseract-ocr tesseract-ocr-eng
  ```

  Tesseract should be available on `PATH`; otherwise set `TESSERACT_CMD`.

PyMuPDF renders PDF pages, so no Poppler or separate PDF renderer is required.
Install Tesseract language data for any non-English language selected.

| Environment variable | Default | Description |
|---|---|---|
| `TESSERACT_CMD` | Executable on `PATH` | Local Tesseract executable |
| `DOCUMIND_OCR_LANGUAGE` | `eng` | Tesseract language code |
| `DOCUMIND_OCR_DPI` | `200` | PDF OCR render DPI (72–600) |
| `DOCUMIND_OCR_MIN_TEXT_CHARS` | `20` | Minimum native PDF page text length before OCR |
| `DOCUMIND_RETRIEVAL_MODE` | `hybrid` | `hybrid`, `dense`, or `bm25` |
| `DOCUMIND_BM25_CANDIDATES` | `20` | Maximum BM25 candidates |
| `DOCUMIND_FAISS_CANDIDATES` | `20` | Maximum FAISS candidates |
| `DOCUMIND_RRF_K` | `60` | Reciprocal Rank Fusion constant |
| `DOCUMIND_FINAL_TOP_K` | `5` | Final chunks passed to Ollama |
| `HEBCE_WEIGHT_E` | `0.45` | Evidence relevance weight |
| `HEBCE_WEIGHT_A` | `0.25` | Retrieval agreement weight |
| `HEBCE_WEIGHT_C` | `0.20` | Evidence coverage weight |
| `HEBCE_WEIGHT_S` | `0.10` | Source integrity weight |
| `HEBCE_HIGH_THRESHOLD` | `80` | High-confidence display threshold |
| `HEBCE_MEDIUM_THRESHOLD` | `50` | Medium-confidence display threshold |

The embedding model uses Sentence Transformers and is loaded locally. First
use may require downloading the embedding model; after it is cached, set
`HF_HUB_OFFLINE=1` to prevent model-hub access.

Compare retrieval stages on the same indexed documents by restarting FastAPI
with `DOCUMIND_RETRIEVAL_MODE=bm25`, `dense`, or `hybrid`. The checked-in small
test corpus validates rankings and computes standard top-K metrics with mocked
embeddings; it is not evidence of improved accuracy on real corpora.

### React/Vite frontend

The frontend reads the backend base URL from `VITE_API_BASE_URL`. Copy the
example file and adjust the URL only if needed:

```powershell
Set-Location .\frontend
Copy-Item .env.example .env
npm install
npm run dev
```

The default is `http://127.0.0.1:8000`. Build the production bundle with
`npm run build`; preview it with `npm run preview`.

### Start FastAPI

In another terminal:

```powershell
Set-Location .\backend
python -m uvicorn main:app --reload
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`).
FastAPI interactive docs are at `http://127.0.0.1:8000/docs`.

Ollama is a separate local service required for generated answers:

```powershell
ollama serve
ollama run llama3.2
```

Neo4j is optional. Configure `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`,
and `NEO4J_DATABASE` before starting FastAPI if using the graph helper.

## Validation

Run backend OCR/ingestion regression tests from the repository root:

```powershell
python -m pytest backend/tests -q
python -m compileall -q backend
```

The automated OCR tests mock Tesseract and hybrid retrieval tests mock
embedding inference, so they do not require Tesseract or model downloads.
For a real local OCR smoke test, upload a scanned PDF or image after setting
up Tesseract.

Build the frontend:

```powershell
Set-Location .\frontend
npm run build
```

## Current limitations

- Browser chat/document state is not persisted across refreshes.
- OCR quality depends on scan clarity, Tesseract language data, and DPI.
- HEBCE is implemented but remains heuristic and uncalibrated. Its claim
  verifier uses lexical overlap and does not guarantee factual correctness.
- Cross-Encoder reranking is not used; the pipeline uses BM25, FAISS, and RRF.
- The toy retrieval evaluation is for regression coverage only; no
  representative-corpus retrieval or answer-quality results are included.
- Neo4j provides optional simple entity facts, not full relationship
  extraction.
- There is no authentication or per-user data isolation; do not expose this
  student prototype publicly without adding appropriate access controls.
