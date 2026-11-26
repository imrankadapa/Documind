import hashlib
import json
import logging
import os
import re
import threading
import uuid
from pathlib import Path

import faiss
import fitz
import numpy as np
import pytesseract
from PIL import Image, UnidentifiedImageError
from docx import Document
from rank_bm25 import BM25Okapi

from embedding_model import load_embedding_model

logger = logging.getLogger(__name__)
model = None
_model_lock = threading.Lock()
BACKEND = Path(__file__).resolve().parents[1]
TEXT_FILE = BACKEND / "texts.npy"
INDEX_FILE = BACKEND / "vector.index"
INFO_FILE = BACKEND / "documents.json"
_index_lock = threading.RLock()
_bm25_index = None
_bm25_chunks = []
_bm25_tokenized = []


class OCRProcessingError(ValueError):
    """Raised when local OCR cannot be configured or completed."""


class RetrievalError(RuntimeError):
    """Raised when retrieval configuration or ranking fails."""


def _get_model():
    global model
    if model is None:
        with _model_lock:
            if model is None:
                logger.info("Loading sentence-transformer embedding model.")
                model = load_embedding_model()
                logger.info("Sentence-transformer embedding model loaded.")
    return model


def normalize_text(text):
    return re.sub(r"\s+", " ", text).strip()


def split_text(text, size=800):
    text = normalize_text(text)
    chunks = []
    for start in range(0, len(text), size):
        chunk = text[start:start + size]
        if chunk.strip():
            chunks.append(chunk)
    return chunks


def _ocr_settings():
    try:
        dpi = int(os.getenv("DOCUMIND_OCR_DPI", "200"))
    except ValueError as error:
        raise OCRProcessingError("DOCUMIND_OCR_DPI must be an integer.") from error

    if not 72 <= dpi <= 600:
        raise OCRProcessingError("DOCUMIND_OCR_DPI must be between 72 and 600.")

    return dpi, _ocr_language()


def _minimum_text_chars():
    try:
        min_text_chars = int(os.getenv("DOCUMIND_OCR_MIN_TEXT_CHARS", "20"))
    except ValueError as error:
        raise OCRProcessingError(
            "DOCUMIND_OCR_MIN_TEXT_CHARS must be an integer."
        ) from error
    if min_text_chars < 1:
        raise OCRProcessingError("DOCUMIND_OCR_MIN_TEXT_CHARS must be at least 1.")
    return min_text_chars


def _ocr_language():
    language = os.getenv("DOCUMIND_OCR_LANGUAGE", "eng").strip()
    if not language:
        raise OCRProcessingError("DOCUMIND_OCR_LANGUAGE cannot be empty.")
    return language


def _ocr_image(image, language):
    tesseract_cmd = os.getenv("TESSERACT_CMD")
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    try:
        return normalize_text(pytesseract.image_to_string(image, lang=language))
    except pytesseract.TesseractNotFoundError as error:
        logger.exception("Tesseract executable is unavailable")
        raise OCRProcessingError(
            "Tesseract OCR was not found. Install the Tesseract engine or set "
            "TESSERACT_CMD to its executable."
        ) from error
    except pytesseract.TesseractError as error:
        logger.exception("Tesseract OCR failed")
        raise OCRProcessingError(
            f"Tesseract OCR failed: {error}. Check that the selected language "
            f"'{language}' is installed."
        ) from error


def txt_extract(path):
    text = normalize_text(path.read_text(encoding="utf-8-sig"))
    return [{"text": text}] if text else []


def pdf_extract(path):
    pages = []
    min_text_chars = _minimum_text_chars()
    ocr_settings = None

    with fitz.open(str(path)) as pdf:
        for number, page in enumerate(pdf, 1):
            native_text = normalize_text(page.get_text())
            if len(native_text) >= min_text_chars:
                pages.append({"text": native_text, "page": number})
                continue

            if ocr_settings is None:
                ocr_settings = _ocr_settings()
            dpi, language = ocr_settings
            pixmap = page.get_pixmap(dpi=dpi, alpha=False)
            image = Image.frombytes(
                "RGB",
                (pixmap.width, pixmap.height),
                pixmap.samples,
            )
            try:
                ocr_text = normalize_text(_ocr_image(image, language))
            except OCRProcessingError as error:
                raise OCRProcessingError(
                    f"Could not OCR PDF page {number}: {error}"
                ) from error
            finally:
                image.close()

            text = ocr_text or native_text
            if text:
                pages.append({"text": text, "page": number})
    return pages


def image_extract(path):
    language = _ocr_language()
    try:
        with Image.open(path) as source:
            image = source.convert("RGB")
    except (OSError, UnidentifiedImageError) as error:
        raise ValueError(f"Could not read image file: {error}") from error

    try:
        text = _ocr_image(image, language)
    finally:
        image.close()
    return [{"text": text, "page": 1}] if text else []


def doc_extract(path):
    document = Document(str(path))
    parts = [
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    ]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    text = normalize_text("\n".join(parts))
    return [{"text": text}] if text else []


def load_texts():
    with _index_lock:
        if not TEXT_FILE.exists():
            return []
        return np.load(TEXT_FILE, allow_pickle=True).tolist()


def save_texts(texts):
    global _bm25_index, _bm25_chunks, _bm25_tokenized
    with _index_lock:
        unique_texts = []
        seen_chunk_ids = set()
        for source in texts:
            item = dict(source)
            item["chunk_id"] = _chunk_id(item)
            if item["chunk_id"] in seen_chunk_ids:
                continue
            seen_chunk_ids.add(item["chunk_id"])
            unique_texts.append(item)
        texts = unique_texts

        if texts:
            embeddings = _get_model().encode(
                [item["text"] for item in texts]
            ).astype("float32")
            dimension = embeddings.shape[1]
            index = faiss.IndexFlatL2(dimension)
            index.add(embeddings)
        else:
            dimension = (
                faiss.read_index(str(INDEX_FILE)).d
                if INDEX_FILE.exists()
                else _get_model().get_sentence_embedding_dimension()
            )
            index = faiss.IndexFlatL2(dimension)

        faiss.write_index(index, str(INDEX_FILE))
        np.save(TEXT_FILE, np.array(texts, dtype=object))
        _bm25_index = None
        _bm25_chunks = []
        _bm25_tokenized = []
        _ensure_bm25(texts)


def save_document(pages, filename, file_type, stored_file=None, size=None):
    document_id = uuid.uuid4().hex
    chunks = []
    chunk_number = 0

    for page in pages:
        for text in split_text(page["text"]):
            chunk_number += 1
            chunks.append({
                "text": text,
                "document_id": document_id,
                "chunk_id": f"{document_id}:{chunk_number}",
                "filename": filename,
                "file_type": file_type,
                "chunk_number": chunk_number,
                **({"page": page["page"]} if "page" in page else {}),
            })

    if not chunks:
        raise ValueError("The document does not contain readable text.")

    with _index_lock:
        save_texts(load_texts() + chunks)
        info = {
            "document_id": document_id,
            "filename": filename,
            "file_type": file_type,
            "chunks": len(chunks),
        }
        if stored_file:
            info["stored_file"] = stored_file
        if size is not None:
            info["size"] = size
        documents = (
            json.loads(INFO_FILE.read_text(encoding="utf-8"))
            if INFO_FILE.exists()
            else []
        )
        documents.append(info)
        INFO_FILE.write_text(json.dumps(documents, indent=2), encoding="utf-8")
    return info


def _tokenize(text):
    return re.findall(r"\w+", str(text).casefold(), flags=re.UNICODE)


def _chunk_id(item):
    chunk_id = item.get("chunk_id")
    if chunk_id:
        return str(chunk_id)
    if item.get("document_id") is not None and item.get("chunk_number") is not None:
        return f"{item['document_id']}:{item['chunk_number']}"
    identity = json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _positive_int_setting(name, default):
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as error:
        raise RetrievalError(f"{name} must be a positive integer.") from error
    if value < 1:
        raise RetrievalError(f"{name} must be a positive integer.")
    return value


def _retrieval_settings():
    mode = os.getenv("DOCUMIND_RETRIEVAL_MODE", "hybrid").strip().lower()
    if mode not in {"hybrid", "dense", "bm25"}:
        raise RetrievalError(
            "DOCUMIND_RETRIEVAL_MODE must be hybrid, dense, or bm25."
        )
    return {
        "mode": mode,
        "bm25_candidates": _positive_int_setting("DOCUMIND_BM25_CANDIDATES", 20),
        "faiss_candidates": _positive_int_setting("DOCUMIND_FAISS_CANDIDATES", 20),
        "rrf_k": _positive_int_setting("DOCUMIND_RRF_K", 60),
        "final_top_k": _positive_int_setting("DOCUMIND_FINAL_TOP_K", 5),
    }


def _ensure_bm25(texts):
    global _bm25_index, _bm25_chunks, _bm25_tokenized
    if _bm25_index is not None:
        return _bm25_index, _bm25_chunks

    chunks = []
    corpus = []
    seen = set()
    for source in texts:
        item = dict(source)
        chunk_id = _chunk_id(item)
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        tokens = _tokenize(item.get("text", ""))
        if tokens:
            item["chunk_id"] = chunk_id
            chunks.append(item)
            corpus.append(tokens)

    _bm25_chunks = chunks
    _bm25_tokenized = corpus
    _bm25_index = BM25Okapi(corpus) if corpus else False
    return _bm25_index, _bm25_chunks


def _bm25_retrieve(question, texts, wanted, candidate_count):
    tokens = _tokenize(question)
    if not tokens:
        return []
    bm25, chunks = _ensure_bm25(texts)
    if not bm25:
        return []
    scores = bm25.get_scores(tokens)
    query_tokens = set(tokens)
    ranked = []
    for score, item, document_tokens in zip(scores, chunks, _bm25_tokenized):
        if wanted and item.get("document_id") not in wanted:
            continue
        if not query_tokens.intersection(document_tokens):
            continue
        ranked.append((float(score), item))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["chunk_id"]))
    results = []
    for rank, (score, source) in enumerate(ranked[:candidate_count], 1):
        item = dict(source)
        item["bm25_rank"] = rank
        item["bm25_score"] = round(score, 6)
        results.append(item)
    return results


def _faiss_retrieve(question, texts, wanted, candidate_count):
    if not texts or not INDEX_FILE.exists():
        return []
    index = faiss.read_index(str(INDEX_FILE))
    total = min(index.ntotal, len(texts))
    if total < 1:
        return []
    vector = _get_model().encode([question]).astype("float32")
    search_count = total if wanted else min(candidate_count, total)
    distances, positions = index.search(vector, search_count)
    results = []
    for distance, position in zip(distances[0], positions[0]):
        if position < 0 or position >= len(texts):
            continue
        source = dict(texts[position])
        if wanted and source.get("document_id") not in wanted:
            continue
        source["chunk_id"] = _chunk_id(source)
        source["faiss_rank"] = len(results) + 1
        source["distance"] = round(float(distance), 4)
        results.append(source)
        if len(results) == candidate_count:
            break
    return results


def reciprocal_rank_fusion(ranked_lists, k=60):
    fused = {}
    for ranked_list in ranked_lists:
        seen_in_list = set()
        for rank, source in enumerate(ranked_list, 1):
            chunk_id = _chunk_id(source)
            if chunk_id in seen_in_list:
                continue
            seen_in_list.add(chunk_id)
            if chunk_id not in fused:
                item = dict(source)
                item["chunk_id"] = chunk_id
                item["rrf_score"] = 0.0
                fused[chunk_id] = item
            else:
                for key, value in source.items():
                    fused[chunk_id].setdefault(key, value)
            fused[chunk_id]["rrf_score"] += 1.0 / (k + rank)
    return sorted(
        fused.values(),
        key=lambda item: (-item["rrf_score"], item["chunk_id"]),
    )


def search_documents(question, document_ids=None, count=None, include_details=False):
    question = str(question or "").strip()
    if not question or not _tokenize(question):
        return []

    settings = _retrieval_settings()
    final_top_k = settings["final_top_k"] if count is None else count
    if final_top_k < 1:
        raise RetrievalError("The final retrieval count must be positive.")
    wanted = set(document_ids or [])

    with _index_lock:
        texts = load_texts()
        if not texts:
            return []
        bm25_results = (
            _bm25_retrieve(
                question,
                texts,
                wanted,
                settings["bm25_candidates"],
            )
            if settings["mode"] in {"hybrid", "bm25"}
            else []
        )

        dense_results = (
            _faiss_retrieve(
                question,
                texts,
                wanted,
                settings["faiss_candidates"],
            )
            if settings["mode"] in {"hybrid", "dense"} and INDEX_FILE.exists()
            else []
        )

    ranked_lists = []
    if settings["mode"] in {"hybrid", "bm25"}:
        ranked_lists.append(bm25_results)
    if settings["mode"] in {"hybrid", "dense"}:
        ranked_lists.append(dense_results)
    fused = reciprocal_rank_fusion(ranked_lists, settings["rrf_k"])
    results = fused[:final_top_k]
    for rank, item in enumerate(results, 1):
        item["rank"] = rank
        location = item.get("filename", "document")
        if item.get("page"):
            location += f", page {item['page']}"
        location += f", chunk {item.get('chunk_number', '?')}"
        item["citation"] = f"[Source {rank}] {location}"

    logger.info(
        "Document retrieval complete mode=%s bm25=%d faiss=%d fused=%d "
        "final=%d",
        settings["mode"],
        len(bm25_results),
        len(dense_results),
        len(fused),
        len(results),
    )
    if include_details:
        return {
            "results": results,
            "bm25_chunk_ids": [
                item.get("chunk_id") for item in bm25_results
            ],
            "faiss_chunk_ids": [
                item.get("chunk_id") for item in dense_results
            ],
        }
    return results


def remove_document(document_id):
    """Remove a document's chunks from the persisted retrieval index."""
    with _index_lock:
        texts = load_texts()
        remaining = [
            item for item in texts if item.get("document_id") != document_id
        ]
        if len(remaining) == len(texts):
            return False
        save_texts(remaining)
        if INFO_FILE.exists():
            documents = json.loads(INFO_FILE.read_text(encoding="utf-8"))
            documents = [
                item for item in documents
                if item.get("document_id") != document_id
            ]
            INFO_FILE.write_text(json.dumps(documents, indent=2), encoding="utf-8")
        return True


def list_documents():
    """Load persistent document metadata for the library."""
    with _index_lock:
        if not INFO_FILE.exists():
            return []
        documents = json.loads(INFO_FILE.read_text(encoding="utf-8"))
        return sorted(documents, key=lambda item: item["filename"].casefold())
