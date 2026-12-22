# DocuMind — Final Project Technical Report

## 1. Project Summary

DocuMind is a local document-aware question-answering application. It provides a
React/Vite workspace connected to a FastAPI backend. The backend extracts text
from PDF, TXT, DOCX, PNG, JPG, and JPEG documents, creates searchable chunks,
indexes them with Sentence Transformers and FAISS, applies BM25 lexical search,
and combines retrieval results with Reciprocal Rank Fusion (RRF). Local Ollama
generates concise answers from the retrieved passages.

The project keeps FAISS and document search primary, with Neo4j as an optional
graph helper. Answers include source passages, document metadata, citations,
claim-coverage details, verification warnings, and an HEBCE confidence estimate.

## 2. Problem and Objectives

Large document collections are difficult to search manually. A user may need to
review several files, identify relevant passages, compare repeated terms, and
combine information across pages. External document AI services may also expose
private content.

The project objectives are to:

- process multiple common document formats locally;
- apply OCR to scanned pages and images;
- preserve filename, page, chunk, and rank metadata;
- compare BM25 and FAISS retrieval;
- combine ranked candidates with RRF;
- generate source-grounded answers with Ollama;
- show evidence passages for manual verification;
- provide a clear document library and accessible workspace;
- keep Neo4j optional;
- avoid exposing the confidence score as a calibrated correctness probability.

## 3. System Architecture

```text
React/Vite
    -> FastAPI
    -> document extraction / OCR
    -> 800-character chunks
    -> Sentence Transformers embeddings
    -> FAISS dense index
    -> BM25 lexical index
    -> Reciprocal Rank Fusion
    -> local Ollama llama3.2
    -> answer + sources + HEBCE
```

The frontend communicates with FastAPI using Axios. The backend maintains
uploaded files, document metadata, chunk records, and the FAISS vector index.
It also maintains an in-memory BM25 index rebuilt from persisted chunks.

## 4. Implemented Features

### Document Ingestion

- Multiple PDF, TXT, DOCX, PNG, JPG, and JPEG uploads.
- PDF native text extraction with PyMuPDF.
- Tesseract OCR fallback for low-text PDF pages.
- Tesseract OCR for PNG, JPG, and JPEG images.
- DOCX paragraph and table extraction.
- UTF-8 TXT extraction.
- 800-character text chunks.
- Document ID, chunk ID, filename, file type, chunk number, and page metadata.
- Clear processing errors for unsupported or unreadable files.

### Retrieval

- BM25 lexical retrieval.
- FAISS dense retrieval using Sentence Transformer embeddings.
- Hybrid mode that combines both ranking lists.
- Reciprocal Rank Fusion with configurable RRF constant.
- Stable chunk-level deduplication and deterministic ranking.
- Document filtering through repeated document IDs.
- Configurable candidate counts and final result count.

### Answer Generation

- Local Ollama `llama3.2` generation.
- System instructions requiring evidence-grounded answers.
- Passage and filename/page/chunk context in the prompt.
- Source citations in generated answers.
- No second-stage cross-encoder reranker.

### Optional Graph Facts

- Neo4j document, chunk, and entity nodes.
- Simple capitalized entity extraction.
- Optional graph fact lookup for selected documents.
- Graceful disabled/unavailable handling.
- FAISS remains the primary retrieval mechanism.

### Frontend

- Accessible dark workspace.
- Document upload and drag-and-drop interface.
- Document library and document selection.
- Upload success and failure details.
- Chat workspace with suggested prompts.
- Markdown answer rendering without raw HTML.
- Expandable source citations.
- Confidence and claim-coverage panel.
- FastAPI and optional Neo4j connection status.

### Backend Operations

- Document listing and deletion.
- Associated original upload deletion.
- Request count and average duration metrics.
- CORS configuration for local Vite origins.
- Backend health endpoint.
- Structured Ollama and retrieval errors.

## 5. Data and Persistence

| Stored Item | Location |
|---|---|
| Original uploads | `backend/uploads/` |
| Document metadata | `backend/documents.json` |
| Chunk records | `backend/texts.npy` |
| FAISS vectors | `backend/vector.index` |

The BM25 index is reconstructed from stored chunks at process startup and after
index updates. Chat messages exist only in browser memory and are cleared on
reload or when a new chat begins.

## 6. Processing Flow

1. The React interface sends selected files to `/documents/upload`.
2. FastAPI determines the file extension and calls the appropriate extractor.
3. PDF pages use native text or local Tesseract OCR.
4. Extracted text is normalized and split into 800-character chunks.
5. Sentence Transformers creates embeddings for the chunks.
6. FAISS stores dense vectors and BM25 indexes the same chunk text.
7. A question is filtered to the selected document IDs.
8. BM25 and FAISS produce ranked candidate lists.
9. RRF merges and deduplicates the candidates.
10. The top passages are sent to Ollama with optional Neo4j facts.
11. Ollama returns an answer using passage citations.
12. HEBCE evaluates evidence relevance, agreement, claim coverage, and source
    integrity.
13. React displays the answer, sources, graph facts, and confidence details.

## 7. Retrieval Design

### BM25

BM25 provides lexical retrieval using case-folded Unicode word tokens. It is
reconstructed from chunk text and is not serialized as a separate object.

### FAISS

FAISS uses the `SentenceTransformer` embedding model and an `IndexFlatL2`
index. It retrieves dense semantic candidates within the selected documents.

### Reciprocal Rank Fusion

For each ranked list, RRF adds:

```text
1 / (k + rank)
```

The default `k` is 60. Fused candidates are ordered by descending RRF score,
then by chunk ID for deterministic ordering.

### Retrieval Modes

| Mode | Behavior |
|---|---|
| `hybrid` | BM25 and FAISS, combined with RRF |
| `dense` | FAISS only |
| `bm25` | BM25 only |

## 8. HEBCE Confidence Method

HEBCE combines four normalized components:

| Component | Default Weight |
|---|---:|
| Evidence relevance | 45% |
| Retrieval agreement | 25% |
| Evidence coverage | 20% |
| Source integrity | 10% |

Evidence relevance uses normalized RRF or reciprocal-rank values. Retrieval
agreement uses Jaccard agreement between BM25 and FAISS chunk IDs. Evidence
coverage calculates claim support using sentence-level lexical term coverage
and conflict heuristics, excluding source citations from answer claims. This is
not semantic entailment. Source integrity checks document ID, filename, chunk
ID, text, and page metadata.

Display categories are:

- High: 80–100
- Medium: 50–79.99
- Low: below 50

HEBCE is uncalibrated. It is not a probability of factual correctness.

## 9. Backend API

### `GET /health`

Returns backend and Neo4j status.

### `GET /metrics`

Returns total requests, successful requests, error requests, and average
request duration in milliseconds.

### `GET /documents`

Returns the persisted document library.

### `POST /documents/upload`

Accepts multiple files in the multipart `files` field.

### `DELETE /documents/{document_id}`

Deletes document metadata, index records, graph data, and the original stored
upload when it is available.

### `GET /llm`

Requires `query`. Accepts repeated `document_ids` values to scope retrieval.

A successful response contains:

- `answer`;
- `sources`;
- `graph_facts`;
- `confidence`;
- `citations`;
- `warnings`.

Source records retain filename, page, chunk, rank, FAISS distance, BM25 score,
RRF score, and retrieved text.

## 10. Configuration

### OCR

| Variable | Default | Description |
|---|---|---|
| `TESSERACT_CMD` | On `PATH` | Tesseract executable |
| `DOCUMIND_OCR_LANGUAGE` | `eng` | Tesseract language code |
| `DOCUMIND_OCR_DPI` | `200` | PDF render resolution |
| `DOCUMIND_OCR_MIN_TEXT_CHARS` | `20` | Native text threshold |

### Retrieval

| Variable | Default | Description |
|---|---|---|
| `DOCUMIND_RETRIEVAL_MODE` | `hybrid` | Hybrid, dense, or BM25 |
| `DOCUMIND_BM25_CANDIDATES` | `20` | Lexical candidate count |
| `DOCUMIND_FAISS_CANDIDATES` | `20` | Dense candidate count |
| `DOCUMIND_RRF_K` | `60` | RRF constant |
| `DOCUMIND_FINAL_TOP_K` | `5` | Final passage count |

### HEBCE

| Variable | Default |
|---|---:|
| `HEBCE_WEIGHT_E` | `0.45` |
| `HEBCE_WEIGHT_A` | `0.25` |
| `HEBCE_WEIGHT_C` | `0.20` |
| `HEBCE_WEIGHT_S` | `0.10` |
| `HEBCE_HIGH_THRESHOLD` | `80` |
| `HEBCE_MEDIUM_THRESHOLD` | `50` |

### Optional Neo4j

| Variable | Default |
|---|---|
| `NEO4J_URI` | `neo4j://127.0.0.1:7687` |
| `NEO4J_USERNAME` | `neo4j` |
| `NEO4J_PASSWORD` | Empty |
| `NEO4J_DATABASE` | `RAG` |

### Frontend

`VITE_API_BASE_URL` defaults to `http://127.0.0.1:8000`.

## 11. Local Setup

### Backend

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

FastAPI will run at `http://127.0.0.1:8000`. Its documentation is at
`http://127.0.0.1:8000/docs`.

Install Tesseract separately. On Windows, it may need to be placed on `PATH`
or referenced through `TESSERACT_CMD`.

### Frontend

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
npm run build
```

The Vite development URL is normally `http://localhost:5173`.

### Ollama

```powershell
ollama serve
ollama run llama3.2
```

Ollama is required for generated answers, but document upload and indexing do
not require it.

### Optional Neo4j

Set Neo4j URI, username, password, and database variables before starting
FastAPI.

## 12. Security and Privacy

- Document processing can remain local.
- Uploaded files are stored in the backend.
- No authentication or per-user isolation is implemented.
- Document text is treated as untrusted prompt data.
- Raw HTML is disabled in answer rendering.
- The prototype should not be exposed publicly without access controls.
- Neo4j credentials and private document state require environment protection.

## 13. Limitations

- OCR quality depends on scan clarity and language data.
- Local model use depends on available CPU, memory, and disk.
- HEBCE is provisional and uncalibrated.
- Claim support uses lexical overlap instead of semantic entailment.
- BM25 and FAISS ranking may disagree or produce weak passages.
- Browser chat is not persisted.
- Cross-encoder reranking is absent.
- Neo4j is a simple entity helper rather than a complete knowledge graph.
- The system lacks authentication and per-user isolation.
- Document download and rename features are absent.
- Long, complex, or highly tabular documents may require improved chunking.

## 14. Future Work

- Add authentication and access control.
- Persist chat history securely where required.
- Use calibrated confidence with labelled data.
- Add semantic entailment or factual verification.
- Add optional cross-encoder reranking.
- Improve table and page-layout extraction.
- Support database-backed metadata and files.
- Add document preview, rename, and download operations.
- Add Docker deployment and stronger service configuration.
- Improve Neo4j entity and relationship extraction.

## 15. Conclusion

DocuMind combines document extraction, OCR, hybrid retrieval, local language
generation, source citation, optional graph facts, and evidence confidence in a
single local application. It is suitable as a student project and privacy-
focused prototype. Its confidence estimate should be displayed only as a
provisional analysis mechanism, while source passages remain the primary basis
for human verification.
