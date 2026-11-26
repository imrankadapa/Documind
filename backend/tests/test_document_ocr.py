import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import fitz
import numpy as np
import pytest
from PIL import Image

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

embedding_stub = ModuleType("embedding_model")
embedding_stub.load_embedding_model = lambda: None
sys.modules["embedding_model"] = embedding_stub

import main
from services import document_service


class FakeEmbeddingModel:
    def encode(self, texts):
        return np.tile(np.array([[1.0, 0.0]], dtype="float32"), (len(texts), 1))


@pytest.fixture(autouse=True)
def embedding_model_stub(monkeypatch):
    monkeypatch.setattr(document_service, "model", FakeEmbeddingModel())


def create_pdf(path, page_texts):
    pdf = fitz.open()
    for text in page_texts:
        page = pdf.new_page()
        if text:
            page.insert_text((72, 72), text)
    pdf.save(path)
    pdf.close()
    return path


def test_text_pdf_uses_native_extraction_without_ocr(tmp_path, monkeypatch):
    path = create_pdf(tmp_path / "digital.pdf", ["Native PDF text that is long enough to skip OCR."])
    ocr = Mock(side_effect=AssertionError("OCR should not run"))
    monkeypatch.setattr(document_service, "_ocr_image", ocr)

    pages = document_service.pdf_extract(path)

    assert pages == [{
        "text": "Native PDF text that is long enough to skip OCR.",
        "page": 1,
    }]
    ocr.assert_not_called()


def test_scanned_pdf_uses_ocr_and_preserves_page_number(tmp_path, monkeypatch):
    path = create_pdf(tmp_path / "scan.pdf", [""])
    monkeypatch.setattr(
        document_service,
        "_ocr_image",
        lambda image, language: "  Scanned   invoice total is 42 dollars. ",
    )

    assert document_service.pdf_extract(path) == [{
        "text": "Scanned invoice total is 42 dollars.",
        "page": 1,
    }]


def test_short_ocr_result_is_kept_for_sparse_scanned_pages(tmp_path, monkeypatch):
    path = create_pdf(tmp_path / "sparse-scan.pdf", [""])
    monkeypatch.setattr(document_service, "_ocr_image", lambda image, language: "42")

    assert document_service.pdf_extract(path) == [{"text": "42", "page": 1}]


def test_mixed_pdf_uses_native_text_and_ocr_only_for_scanned_pages(tmp_path, monkeypatch):
    path = create_pdf(
        tmp_path / "mixed.pdf",
        ["This digitally generated page has readable native text.", ""],
    )
    ocr = Mock(return_value="OCR text from the scanned second page.")
    monkeypatch.setattr(document_service, "_ocr_image", ocr)

    pages = document_service.pdf_extract(path)

    assert pages == [
        {
            "text": "This digitally generated page has readable native text.",
            "page": 1,
        },
        {"text": "OCR text from the scanned second page.", "page": 2},
    ]
    ocr.assert_called_once()


def test_image_upload_uses_ocr_and_normalizes_output(tmp_path, monkeypatch):
    path = tmp_path / "receipt.png"
    Image.new("RGB", (20, 20), "white").save(path)
    monkeypatch.setattr(
        document_service,
        "_ocr_image",
        lambda image, language: document_service.normalize_text(" OCR   receipt text "),
    )

    assert document_service.image_extract(path) == [{
        "text": "OCR receipt text",
        "page": 1,
    }]


def test_empty_pdf_page_is_skipped_when_ocr_finds_no_text(tmp_path, monkeypatch):
    path = create_pdf(tmp_path / "empty-page.pdf", [""])
    monkeypatch.setattr(document_service, "_ocr_image", lambda image, language: "")

    assert document_service.pdf_extract(path) == []


def test_unreadable_image_has_a_clear_error(tmp_path):
    path = tmp_path / "broken.jpg"
    path.write_bytes(b"not an image")

    with pytest.raises(ValueError, match="Could not read image file"):
        document_service.image_extract(path)


def test_pdf_ocr_error_identifies_page_and_remediation(tmp_path, monkeypatch):
    path = create_pdf(tmp_path / "scan.pdf", [""])

    def fail_ocr(image, language):
        raise document_service.OCRProcessingError(
            "Tesseract OCR was not found. Install the Tesseract engine."
        )

    monkeypatch.setattr(document_service, "_ocr_image", fail_ocr)

    with pytest.raises(
        document_service.OCRProcessingError,
        match="Could not OCR PDF page 1: Tesseract OCR was not found",
    ):
        document_service.pdf_extract(path)


def test_missing_tesseract_error_has_installation_guidance(monkeypatch):
    monkeypatch.setattr(
        document_service.pytesseract,
        "image_to_string",
        Mock(side_effect=document_service.pytesseract.TesseractNotFoundError()),
    )

    with pytest.raises(
        document_service.OCRProcessingError,
        match="Install the Tesseract engine or set TESSERACT_CMD",
    ):
        document_service._ocr_image(Image.new("RGB", (10, 10)), "eng")


def test_ocr_metadata_survives_faiss_retrieval_and_llm_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(document_service, "TEXT_FILE", tmp_path / "texts.npy")
    monkeypatch.setattr(document_service, "INDEX_FILE", tmp_path / "vector.index")
    monkeypatch.setattr(document_service, "INFO_FILE", tmp_path / "documents.json")

    info = document_service.save_document(
        [{"text": "OCR scanned page contains invoice total 42 dollars.", "page": 3}],
        "invoice-scan.pdf",
        "pdf",
    )
    retrieved = document_service.search_documents("invoice total")
    assert retrieved[0]["document_id"] == info["document_id"]
    assert retrieved[0]["page"] == 3
    assert retrieved[0]["citation"] == "[Source 1] invoice-scan.pdf, page 3, chunk 1"

    client = Mock()
    client.chat.return_value = {"message": {"content": "The total is 42 dollars [Source 1]."}}
    monkeypatch.setattr(main, "ollama_client", client)
    monkeypatch.setattr(main, "search_documents", document_service.search_documents)
    monkeypatch.setattr(main, "search_graph", lambda query, document_ids: [])

    response = main.llm(query="invoice total", document_ids=[])

    assert response["sources"][0]["page"] == 3
    assert response["sources"][0]["filename"] == "invoice-scan.pdf"
    assert "OCR scanned page contains invoice total 42 dollars." in client.chat.call_args.kwargs[
        "messages"
    ][1]["content"]


def test_existing_txt_and_docx_extraction_remain_supported(tmp_path):
    txt_path = tmp_path / "notes.txt"
    txt_path.write_text("  Existing TXT   content. ", encoding="utf-8")
    assert document_service.txt_extract(txt_path) == [{"text": "Existing TXT content."}]

    docx_path = tmp_path / "notes.docx"
    from docx import Document

    document = Document()
    document.add_paragraph("Existing DOCX paragraph.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Table"
    table.cell(0, 1).text = "content"
    document.save(docx_path)
    assert document_service.doc_extract(docx_path) == [{
        "text": "Existing DOCX paragraph. Table | content",
    }]


def test_upload_endpoint_accepts_images_and_existing_text_files(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(document_service, "TEXT_FILE", tmp_path / "texts.npy")
    monkeypatch.setattr(document_service, "INDEX_FILE", tmp_path / "vector.index")
    monkeypatch.setattr(document_service, "INFO_FILE", tmp_path / "documents.json")
    monkeypatch.setattr(main, "save_graph_document", lambda info, pages: None)
    monkeypatch.setattr(document_service, "_ocr_image", lambda image, language: "Image OCR text.")
    image_path = tmp_path / "upload.png"
    Image.new("RGB", (20, 20), "white").save(image_path)

    with TestClient(main.app) as client:
        response = client.post(
            "/documents/upload",
            files=[
                ("files", ("receipt.png", image_path.read_bytes(), "image/png")),
                ("files", ("notes.txt", b"Existing uploaded text content.", "text/plain")),
            ],
        )

    assert response.status_code == 200
    result = response.json()
    assert [document["filename"] for document in result["documents"]] == [
        "receipt.png",
        "notes.txt",
    ]
    assert result["failed"] == []


def test_document_list_and_delete(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(document_service, "TEXT_FILE", tmp_path / "texts.npy")
    monkeypatch.setattr(document_service, "INDEX_FILE", tmp_path / "vector.index")
    monkeypatch.setattr(document_service, "INFO_FILE", tmp_path / "documents.json")
    monkeypatch.setattr(main, "remove_graph_document", lambda document_id: None)

    info = document_service.save_document(
        [{"text": "Persistent document text.", "page": 1}],
        "persistent.txt",
        "txt",
        stored_file="persistent-upload.txt",
        size=24,
    )
    (tmp_path / "uploads").mkdir()
    (tmp_path / "uploads" / "persistent-upload.txt").write_text("test", encoding="utf-8")

    with TestClient(main.app) as client:
        list_response = client.get("/documents")
        delete_response = client.delete(f"/documents/{info['document_id']}")
        missing_response = client.delete(f"/documents/{info['document_id']}")

    assert list_response.status_code == 200
    assert list_response.json()["documents"][0]["filename"] == "persistent.txt"
    assert delete_response.status_code == 200
    assert delete_response.json()["document_id"] == info["document_id"]
    assert missing_response.status_code == 404
    assert not (tmp_path / "uploads" / "persistent-upload.txt").exists()


def test_delete_removes_a_legacy_upload_matched_by_exact_filename(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(document_service, "TEXT_FILE", tmp_path / "texts.npy")
    monkeypatch.setattr(document_service, "INDEX_FILE", tmp_path / "vector.index")
    monkeypatch.setattr(document_service, "INFO_FILE", tmp_path / "documents.json")
    monkeypatch.setattr(main, "remove_graph_document", lambda document_id: None)

    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "legacy.pdf").write_bytes(b"%PDF-test")
    info = document_service.save_document(
        [{"text": "Legacy text.", "page": 1}],
        "legacy.pdf",
        "pdf",
    )

    with TestClient(main.app) as client:
        delete = client.delete(f"/documents/{info['document_id']}")

    assert delete.status_code == 200
    assert not (uploads / "legacy.pdf").exists()
