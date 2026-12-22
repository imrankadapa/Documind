import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from services.confidence_service import (
    classify_claim,
    evaluate_confidence,
    extract_claims,
    retrieval_agreement,
    source_integrity,
)


def source(text, document_id="doc-1", filename="report.pdf", page=3,
           chunk_id="doc-1:1", rrf_score=None):
    item = {
        "document_id": document_id,
        "filename": filename,
        "page": page,
        "chunk_id": chunk_id,
        "chunk_number": 1,
        "rank": 1,
        "text": text,
    }
    if rrf_score is not None:
        item["rrf_score"] = rrf_score
    return item


def test_both_retrievers_agree_by_unique_chunk_id():
    assert retrieval_agreement(["a", "b", "c"], ["b", "c", "d"]) == 2 / 4


def test_different_retriever_results_have_zero_agreement():
    assert retrieval_agreement(["a", "b"], ["c", "d"]) == 0.0


def test_confidence_agreement_ignores_candidates_outside_answer_context():
    records = [
        source("The project started in January.", chunk_id="doc-1:1",
               rrf_score=1 / 61),
        source("The project budget is five million dollars.",
               document_id="doc-2", filename="budget.pdf", page=8,
               chunk_id="doc-2:1", rrf_score=1 / 62),
    ]
    answer = (
        "The project started in January. "
        "The project budget is five million dollars."
    )
    bm25_ids = ["doc-1:1", "doc-2:1"] + [f"bm25:{i}" for i in range(18)]
    faiss_ids = ["doc-1:1", "doc-2:1"] + [f"faiss:{i}" for i in range(18)]

    result = evaluate_confidence(answer, records, bm25_ids, faiss_ids)

    assert result["verification"]["supported_claims"] == 2
    assert result["components"]["retrieval_agreement"] == 1.0
    assert result["score"] > 95


def test_supported_claim_maps_to_source_citation():
    records = [source("The contract total is 42 dollars and is due on Friday.")]
    verification = evaluate_confidence(
        "The contract total is 42 dollars and it is due on Friday.",
        records,
        ["doc-1:1"],
        ["doc-1:1"],
    )
    claim = verification["verification"]["supported"][0]
    assert claim["source"]["filename"] == "report.pdf"
    assert claim["source"]["page"] == 3


def test_short_claims_with_source_citations_match_long_evidence_chunks():
    passage = "A general introduction to machine learning. " * 12
    passage += "Customer segmentation, anomaly detection, topic modeling."
    records = [source(passage)]
    answer = (
        "- Customer segmentation (Source 2: ML_Machine_Learning.docx, chunk 8)\n"
        "- Anomaly detection (Source 2: ML_Machine_Learning.docx, chunk 8)\n"
        "- Topic modeling (Source 2: ML_Machine_Learning.docx, chunk 8)"
    )

    verification = evaluate_confidence(
        answer,
        records,
        ["doc-1:1"],
        ["doc-1:1"],
    )

    assert verification["verification"]["supported_claims"] == 3
    assert verification["verification"]["unsupported_claims"] == 0
    assert [item["claim"] for item in verification["verification"]["supported"]] == [
        "Customer segmentation",
        "Anomaly detection",
        "Topic modeling",
    ]
    assert verification["components"]["evidence_coverage"] == 1.0


def test_relevant_but_nonmatching_evidence_marks_claim_unsupported():
    records = [source("The office opens at 9 AM.")]
    verification = evaluate_confidence(
        "The annual revenue increased to fifty million dollars.",
        records,
        ["a"],
        ["b"],
    )
    assert verification["verification"]["unsupported_claims"] == 1
    assert verification["components"]["evidence_coverage"] < 0.5


def test_contradictory_claim_is_classified_as_conflicting():
    records = [source("The policy allows remote work for all employees.")]
    status, _, _ = classify_claim(
        "The policy does not allow remote work for employees.",
        records,
    )
    assert status == "conflicting"


def test_missing_page_metadata_is_still_partially_traceable():
    records = [source("A valid extracted passage.", page=None)]
    assert source_integrity(records) == 0.8


def test_no_retrieved_evidence_is_safe_and_low():
    verification = evaluate_confidence(
        "Unsupported answer text that has no source evidence.",
        [],
        [],
        [],
    )
    assert verification["score"] == 0.0
    assert verification["status"] == "Low"
    assert verification["calibrated"] is False
    assert "No usable supporting passages" in verification["warnings"][0]


def test_multiple_documents_support_multiple_claims():
    records = [
        source("The project started in January."),
        source("The project budget is five million dollars.", document_id="doc-2",
               filename="budget.pdf", page=8, chunk_id="doc-2:1"),
    ]
    verification = evaluate_confidence(
        "The project started in January. The project budget is five million dollars.",
        records,
        ["doc-1:1", "doc-2:1"],
        ["doc-1:1", "doc-2:1"],
    )
    supported = verification["verification"]["supported"]
    assert verification["verification"]["supported_claims"] == 2
    assert {item["source"]["filename"] for item in supported} == {
        "report.pdf",
        "budget.pdf",
    }


def test_confidence_score_matches_weighted_components():
    result = evaluate_confidence(
        "The office opens at 9 AM.",
        [source("The office opens at 9 AM.", rrf_score=0.02)],
        ["doc-1:1"],
        ["doc-1:1"],
    )
    components = result["components"]
    expected = 100 * (
        0.45 * components["evidence_relevance"]
        + 0.25 * components["retrieval_agreement"]
        + 0.20 * components["evidence_coverage"]
        + 0.10 * components["source_integrity"]
    )

    assert result["score"] == pytest.approx(expected, abs=0.02)
    assert all(0 <= value <= 1 for value in components.values())


def test_uncalibrated_relevance_is_explicitly_reported():
    verification = evaluate_confidence(
        "The report says revenue increased this quarter.",
        [source("Revenue increased this quarter.", rrf_score=0.02)],
        [],
        [],
    )
    assert verification["calibrated"] is False
    assert verification["calibration_status"] == "uncalibrated"
    assert "not a calibrated probability" in verification["calibration_note"]


def test_claim_extraction_ignores_short_source_labels():
    assert extract_claims("Summary.\n- The budget is five million dollars.") == [
        "The budget is five million dollars.",
    ]
