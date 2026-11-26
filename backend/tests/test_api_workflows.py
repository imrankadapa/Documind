import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

embedding_stub = ModuleType("embedding_model")
embedding_stub.load_embedding_model = lambda: None
sys.modules.setdefault("embedding_model", embedding_stub)

import main
from services import document_service


class FakeEmbeddingModel:
    def encode(self, texts):
        return np.tile(
            np.asarray([[1.0, 0.0]], dtype="float32"),
            (len(texts), 1),
        )


@pytest.fixture
def api_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(document_service, "TEXT_FILE", tmp_path / "texts.npy")
    monkeypatch.setattr(document_service, "INDEX_FILE", tmp_path / "vector.index")
    monkeypatch.setattr(document_service, "INFO_FILE", tmp_path / "documents.json")
    monkeypatch.setattr(document_service, "model", FakeEmbeddingModel())
    monkeypatch.setattr(document_service, "_bm25_index", None)
    monkeypatch.setattr(document_service, "_bm25_chunks", [])
    monkeypatch.setattr(document_service, "_bm25_tokenized", [])
    monkeypatch.setattr(main, "save_graph_document", lambda info, pages: None)
    monkeypatch.setattr(main, "remove_graph_document", lambda document_id: None)
    monkeypatch.setattr(main, "search_graph", lambda query, document_ids: [])
    monkeypatch.setenv("DOCUMIND_RETRIEVAL_MODE", "hybrid")
    monkeypatch.setenv("DOCUMIND_BM25_CANDIDATES", "20")
    monkeypatch.setenv("DOCUMIND_FAISS_CANDIDATES", "20")
    monkeypatch.setenv("DOCUMIND_RRF_K", "60")
    monkeypatch.setenv("DOCUMIND_FINAL_TOP_K", "5")
    return tmp_path


def test_upload_query_citations_confidence_and_delete_workflow(
    api_environment,
    monkeypatch,
):
    ollama_client = Mock()
    ollama_client.chat.return_value = {
        "message": {"content": "The project deadline is 30 June 2027."},
    }
    monkeypatch.setattr(main, "ollama_client", ollama_client)

    with TestClient(main.app) as client:
        uploaded = client.post(
            "/documents/upload",
            files=[
                (
                    "files",
                    (
                        "schedule.txt",
                        b"The project deadline is 30 June 2027.",
                        "text/plain",
                    ),
                ),
            ],
        )
        assert uploaded.status_code == 200
        document = uploaded.json()["documents"][0]

        listed = client.get("/documents")
        assert [item["document_id"] for item in listed.json()["documents"]] == [
            document["document_id"],
        ]

        answer = client.get(
            "/llm",
            params={
                "query": "What is the project deadline?",
                "document_ids": document["document_id"],
            },
        )
        assert answer.status_code == 200
        payload = answer.json()
        assert payload["answer"] == "The project deadline is 30 June 2027."
        assert payload["citations"][0]["filename"] == "schedule.txt"
        assert payload["citations"][0]["document_id"] == document["document_id"]
        assert payload["confidence"]["calibrated"] is False
        assert payload["confidence"]["verification"]["supported_claims"] == 1

        deleted = client.delete(f"/documents/{document['document_id']}")
        assert deleted.status_code == 200
        assert client.get("/documents").json()["documents"] == []

    assert document_service.load_texts() == []
    assert not list((api_environment / "uploads").iterdir())


def test_unsupported_upload_is_reported_without_persisting_document(
    api_environment,
    monkeypatch,
):
    monkeypatch.setattr(main, "ollama_client", Mock())

    with TestClient(main.app) as client:
        response = client.post(
            "/documents/upload",
            files=[("files", ("notes.csv", b"a,b\n1,2\n", "text/csv"))],
        )

    assert response.status_code == 200
    assert response.json()["documents"] == []
    assert response.json()["failed"][0]["filename"] == "notes.csv"
    assert "Supported files are" in response.json()["failed"][0]["error"]
    assert document_service.load_texts() == []


def test_ollama_connection_failure_is_returned_as_service_unavailable(
    api_environment,
    monkeypatch,
):
    document_service.save_document(
        [{"text": "The project deadline is 30 June 2027."}],
        "schedule.txt",
        "txt",
    )
    ollama_client = Mock()
    ollama_client.chat.side_effect = httpx.ConnectError("Ollama is unavailable")
    monkeypatch.setattr(main, "ollama_client", ollama_client)

    with TestClient(main.app) as client:
        response = client.get(
            "/llm",
            params={"query": "What is the project deadline?"},
        )

    assert response.status_code == 503
    assert "Ollama is not running" in response.json()["detail"]
