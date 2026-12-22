# DocuMind

DocuMind is a local document Q&A workspace. Its React/Vite frontend uses a
FastAPI backend to extract and index files, combine BM25 and FAISS retrieval
with Reciprocal Rank Fusion (RRF), and generate answers through local Ollama.
Neo4j is an optional helper.

```text
React/Vite -> FastAPI -> PDF/TXT/DOCX extraction + local OCR
           -> chunking -> Sentence Transformers -> FAISS
           -> BM25 + dense candidates -> RRF -> Ollama
```

## Project structure

```text
DocuMind/
├── backend/       # FastAPI, OCR/document ingestion, FAISS, Ollama, Neo4j
│   ├── services/  # Retrieval and confidence scoring
│   └── tests/     # Backend behavior checks
├── frontend/      # React/Vite DocuMind workspace
│   └── src/
├── README.md
├── PROJECT_DOCUMENTATION.md
└── final_project.md # Capstone and IEEE-paper technical reference
```

## Supported documents

| File type | Processing |
|---|---|
| PDF | Native text per page; local Tesseract fallback for low-text/scanned pages |
| TXT | UTF-8 text extraction |
| DOCX | Paragraph and table extraction |
| PNG, JPG, JPEG | Local Tesseract OCR |

OCR results use the same chunking, Sentence Transformer embeddings, FAISS
index, retrieval, and source citation pipeline as normal text. PDF page
numbers are preserved. BM25 is reconstructed from stored chunks at startup or
after an index update; it is not separately pickled or persisted. PyMuPDF
renders PDF pages, so Poppler is not required.

## Install and configure

### 1. Backend Python packages

From the repository root:

```powershell
Set-Location .\backend
python -m pip install -r requirements.txt
```

### 2. Install local Tesseract

`pytesseract` is a Python wrapper; Tesseract itself must also be installed.

**Windows:** install Tesseract using the
[UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki) and
ensure `tesseract.exe` is on `PATH`. If it is installed outside `PATH`, set
the executable before launching FastAPI:

```powershell
$env:TESSERACT_CMD = "C:\path\to\tesseract.exe"
```

**Debian/Ubuntu Linux:**

```bash
sudo apt update
sudo apt install tesseract-ocr tesseract-ocr-eng
```

Tesseract should be available on `PATH`. Otherwise configure it with:

```bash
export TESSERACT_CMD="$(command -v tesseract)"
```

Install language data for any non-English language you configure.

Optional OCR settings:

| Environment variable | Default | Description |
|---|---|---|
| `TESSERACT_CMD` | Tesseract on `PATH` | Local Tesseract executable |
| `DOCUMIND_OCR_LANGUAGE` | `eng` | Tesseract language code |
| `DOCUMIND_OCR_DPI` | `200` | PDF render resolution (72–600 DPI) |
| `DOCUMIND_OCR_MIN_TEXT_CHARS` | `20` | Minimum native PDF text length before using OCR |

Retrieval options:

| Environment variable | Default | Description |
|---|---|---|
| `DOCUMIND_RETRIEVAL_MODE` | `hybrid` | `hybrid`, `dense`, or `bm25` |
| `DOCUMIND_BM25_CANDIDATES` | `20` | Maximum lexical candidates |
| `DOCUMIND_FAISS_CANDIDATES` | `20` | Maximum dense candidates |
| `DOCUMIND_RRF_K` | `60` | RRF constant; each ranked list adds `1 / (k + rank)` |
| `DOCUMIND_FINAL_TOP_K` | `5` | Passages sent to Ollama |

BM25 and FAISS rankings are combined with RRF. There is no Cross-Encoder
reranking stage. HEBCE uses normalized RRF/rank signals for provisional
evidence relevance; these are not calibrated correctness probabilities.

### 3. Start FastAPI

From the repository root:

```powershell
Set-Location .\backend
python -m uvicorn main:app --reload
```

FastAPI runs at `http://127.0.0.1:8000`; interactive API docs are at
`http://127.0.0.1:8000/docs`.
The embedding model loads the first time a document is indexed or a dense
search runs, rather than while the server is importing. That first operation
can take longer while the model is downloaded and initialized.

### 4. Start the React/Vite frontend

In another terminal:

```powershell
Set-Location .\frontend
Copy-Item .env.example .env
npm install
npm run dev
```

`VITE_API_BASE_URL` in `.env` defaults to `http://127.0.0.1:8000`. Set it to
the FastAPI URL if the backend runs elsewhere. Create a production bundle with
`npm run build`; use `npm run preview` to preview it locally.

### 5. Start Ollama for answers

Ollama is a local service; it is not required for document upload/indexing but
is required to generate Q&A responses:

```powershell
ollama serve
ollama run llama3.2
```

### Optional Neo4j

FAISS remains the primary retrieval path. To enable the optional graph helper,
set `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, and `NEO4J_DATABASE`
before starting FastAPI. The `/health` endpoint reports the backend and graph
status.

## Frontend behavior

- Upload multiple PDF, TXT, DOCX, PNG, JPG, or JPEG files through the shared
  `POST /documents/upload` endpoint.
- Scanned PDFs/images are OCRed locally; the UI reports per-file successes and
  failures returned by the backend.
- Select which uploaded documents are included in Q&A requests.
- Answers include expandable source passages and available filename/page
  metadata.
- Chat messages live in browser memory only. Uploaded documents and metadata are
  persisted by the backend and can be listed or deleted through the API.

## Tests

Run offline backend regression tests from the repository root:

```powershell
python -m pytest backend/tests -q
python -m compileall -q backend
```

OCR unit tests mock Tesseract, so the automated test suite does not require the
system executable. The app itself does require Tesseract when an upload needs
OCR.

The tests use fake embeddings and a mocked Ollama boundary to check BM25,
FAISS, RRF, source preservation, confidence behavior, and API workflows. They
do not require Ollama or model downloads, and they are not evidence of answer
quality on a real corpus.
For manual comparisons, run the same query and selected documents with
`DOCUMIND_RETRIEVAL_MODE=bm25`, `dense`, and `hybrid`.
These tests verify implementation behavior and do not claim a retrieval
quality improvement on real document collections.

Build the frontend:

```powershell
Set-Location .\frontend
npm run build
```

See [final_project.md](./final_project.md) for the complete implementation,
API, and confidence method. [PROJECT_DOCUMENTATION.md](./PROJECT_DOCUMENTATION.md)
is a short documentation index.

## Request metrics

`GET /metrics` returns request counts, success/error counts, and average
request duration in milliseconds.

## Hybrid evidence confidence

`GET /llm` also returns a structured `confidence` object:

- evidence relevance from provisional normalized RRF/rank signals,
- BM25/FAISS Jaccard agreement over each retriever's top candidates, limited
  to the number of passages passed to the answer model,
- claim-by-claim evidence coverage,
- source and passage traceability integrity,
- supported, partial, unsupported, and conflicting claims,
- citations and verification warnings.

HEBCE is currently uncalibrated; no labelled calibration dataset is
configured. The display categories and component weights are configured with
`HEBCE_HIGH_THRESHOLD`, `HEBCE_MEDIUM_THRESHOLD`, `HEBCE_WEIGHT_E`,
`HEBCE_WEIGHT_A`, `HEBCE_WEIGHT_C`, and `HEBCE_WEIGHT_S`. The initial
weights are 45%, 25%, 20%, and 10%.

## Limitations

- No user accounts, authentication, or per-user data isolation.
- Uploaded file originals are kept in the backend upload directory; the API
  supports listing and deletion, but has no download or rename endpoint.
- OCR quality depends on scan clarity, installed language data, and DPI.
- HEBCE is a provisional heuristic, not a calibrated correctness probability.
- Cross-Encoder reranking is not used; retrieval uses BM25, FAISS, and RRF.
- Evaluation metrics on the research paper's legal/medical corpus have not
  been independently reproduced.
#   d o c u m i n d  
 