import os
import re

_SOURCE_CITATION_RE = re.compile(
    r"\[\s*source\s+\d+[^\]]*\]|\(\s*source\s+\d+[^)]*\)",
    re.IGNORECASE,
)


def _setting(name, default):
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _weights():
    weights = {
        "evidence_relevance": _setting("HEBCE_WEIGHT_E", 0.45),
        "retrieval_agreement": _setting("HEBCE_WEIGHT_A", 0.25),
        "evidence_coverage": _setting("HEBCE_WEIGHT_C", 0.20),
        "source_integrity": _setting("HEBCE_WEIGHT_S", 0.10),
    }
    total = sum(weights.values())
    if total <= 0:
        return {"evidence_relevance": 0.45, "retrieval_agreement": 0.25,
                "evidence_coverage": 0.20, "source_integrity": 0.10}
    return {name: value / total for name, value in weights.items()}


def evidence_relevance(records):
    if not records:
        return 0.0

    rrf_scores = [
        float(item["rrf_score"])
        for item in records
        if item.get("rrf_score") is not None
    ]
    if rrf_scores:
        maximum = max(rrf_scores)
        if maximum > 0:
            return max(0.0, min(1.0,
                sum(score / maximum for score in rrf_scores) / len(rrf_scores)))

    ranks = [float(item.get("rank", index + 1))
             for index, item in enumerate(records)]
    return sum(1.0 / rank for rank in ranks) / len(ranks)


def retrieval_agreement(bm25_chunk_ids, faiss_chunk_ids, top_k=None):
    bm25_ids = list(bm25_chunk_ids or [])
    faiss_ids = list(faiss_chunk_ids or [])
    if top_k is not None:
        bm25_ids = bm25_ids[:top_k]
        faiss_ids = faiss_ids[:top_k]
    bm25 = set(str(item) for item in bm25_ids if item)
    faiss = set(str(item) for item in faiss_ids if item)
    union = bm25 | faiss
    if not union:
        return 0.0
    return len(bm25 & faiss) / len(union)


def source_integrity(records):
    if not records:
        return 0.0

    scores = []
    for source in records:
        score = 0.0
        if source.get("document_id"):
            score += 0.20
        if source.get("filename"):
            score += 0.20
        if source.get("chunk_id"):
            score += 0.20
        if isinstance(source.get("text"), str) and source["text"].strip():
            score += 0.20
        page = source.get("page")
        if isinstance(page, (int, float)) and page > 0:
            score += 0.20
        scores.append(min(1.0, score))
    return sum(scores) / len(scores)


def extract_claims(answer):
    text = _SOURCE_CITATION_RE.sub("", str(answer or ""))
    pieces = re.split(r"(?<=[.!?])\s+|\n+", text)
    claims = []
    seen = set()
    for piece in pieces:
        claim = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", piece).strip()
        words = re.findall(r"\b[\w-]+\b", claim)
        if len(words) < 2:
            continue
        key = claim.casefold()
        if key not in seen:
            seen.add(key)
            claims.append(claim)
    return claims


def _claim_terms(claim):
    words = re.findall(r"[a-z0-9]+", claim.casefold())
    return set(word for word in words if len(word) >= 4)


def _negation_terms(text):
    return bool(re.search(
        r"\b(no|not|never|neither|cannot|does not|do not|without|isn't|aren't)\b",
        text.casefold(),
    ))


def classify_claim(claim, evidence_records):
    claim_terms = _claim_terms(claim)
    if not claim_terms or not evidence_records:
        return "unsupported", None, 0.0

    best = None
    best_sentence = None
    best_overlap = 0.0
    for source in evidence_records:
        evidence = str(source.get("text", ""))
        sentences = re.split(r"(?<=[.!?])\s+|\n+", evidence)
        for sentence in sentences:
            evidence_terms = _claim_terms(sentence)
            overlap = (
                len(claim_terms & evidence_terms) / len(claim_terms)
                if claim_terms
                else 0.0
            )
            if overlap > best_overlap:
                best_overlap = overlap
                best = source
                best_sentence = sentence

    if best is None or best_sentence is None:
        return "unsupported", None, 0.0

    conflicting = (
        _negation_terms(claim) != _negation_terms(best_sentence)
        and best_overlap >= 0.08
    )
    if conflicting:
        return "conflicting", best, best_overlap
    if best_overlap >= 0.80:
        return "supported", best, best_overlap
    if best_overlap >= 0.40:
        return "partially_supported", best, best_overlap
    return "unsupported", best, best_overlap


def verify_claims(answer, evidence_records):
    claims = extract_claims(answer)
    supported = []
    partially_supported = []
    unsupported = []
    conflicting = []

    for claim in claims:
        status, source, overlap = classify_claim(claim, evidence_records)
        item = {
            "claim": claim,
            "status": status,
            "evidence_overlap": round(overlap, 4),
            "source": None,
        }
        if source:
            item["source"] = {
                "document_id": source.get("document_id"),
                "filename": source.get("filename"),
                "page": source.get("page"),
                "chunk_id": source.get("chunk_id"),
                "chunk_number": source.get("chunk_number"),
                "rank": source.get("rank"),
            }

        if status == "supported":
            supported.append(item)
        elif status == "partially_supported":
            partially_supported.append(item)
        elif status == "conflicting":
            conflicting.append(item)
        else:
            unsupported.append(item)

    total = len(claims)
    coverage = (
        (len(supported) + (0.5 * len(partially_supported))) / total
        if total
        else 0.0
    )
    coverage = coverage * (1.0 - (0.25 * len(conflicting) / max(total, 1)))
    coverage = max(0.0, min(1.0, coverage))
    return {
        "coverage": coverage,
        "supported": supported,
        "partially_supported": partially_supported,
        "unsupported": unsupported,
        "conflicting": conflicting,
    }


def _status(score):
    if score >= _setting("HEBCE_HIGH_THRESHOLD", 80.0):
        return "High"
    if score >= _setting("HEBCE_MEDIUM_THRESHOLD", 50.0):
        return "Medium"
    return "Low"


def evaluate_confidence(answer, sources, bm25_chunk_ids=None,
                        faiss_chunk_ids=None):
    records = sources or []
    e = evidence_relevance(records)
    a = retrieval_agreement(
        bm25_chunk_ids,
        faiss_chunk_ids,
        top_k=len(records),
    )
    verification = verify_claims(answer, records)
    c = verification["coverage"]
    s = source_integrity(records)

    weights = _weights()
    score = 100 * (
        weights["evidence_relevance"] * e
        + weights["retrieval_agreement"] * a
        + weights["evidence_coverage"] * c
        + weights["source_integrity"] * s
    )
    score = round(max(0.0, min(100.0, score)), 2)

    warnings = []
    if not records:
        warnings.append("No usable supporting passages were retrieved.")
    if verification["unsupported"]:
        warnings.append(
            f"{len(verification['unsupported'])} answer claim(s) were not supported "
            "by the retrieved passages."
        )
    if verification["conflicting"]:
        warnings.append(
            f"{len(verification['conflicting'])} answer claim(s) conflict with "
            "or may contradict retrieved evidence."
        )
    if verification["partially_supported"]:
        warnings.append(
            f"{len(verification['partially_supported'])} claim(s) are only partially "
            "supported by retrieved evidence."
        )
    if score < _setting("HEBCE_MEDIUM_THRESHOLD", 50.0):
        warnings.append("Insufficient evidence: verify the answer against the source documents.")

    calibrated = False
    return {
        "score": score,
        "status": _status(score),
        "calibrated": calibrated,
        "calibration_status": "uncalibrated",
        "calibration_note": (
            "Evidence relevance is a normalized RRF/rank signal, not a calibrated "
            "probability. No labelled calibration dataset is configured."
        ),
        "components": {
            "evidence_relevance": round(max(0.0, min(1.0, e)), 4),
            "retrieval_agreement": round(max(0.0, min(1.0, a)), 4),
            "evidence_coverage": round(max(0.0, min(1.0, c)), 4),
            "source_integrity": round(max(0.0, min(1.0, s)), 4),
        },
        "weights": {name: round(value, 4) for name, value in weights.items()},
        "verification": {
            "supported_claims": len(verification["supported"]),
            "partially_supported_claims": len(verification["partially_supported"]),
            "unsupported_claims": len(verification["unsupported"]),
            "conflicting_claims": len(verification["conflicting"]),
            "supported": verification["supported"],
            "partially_supported": verification["partially_supported"],
            "unsupported": verification["unsupported"],
            "conflicting": verification["conflicting"],
        },
        "warnings": warnings,
    }
