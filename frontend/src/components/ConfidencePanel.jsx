import { useState } from "react";
import { ChevronDown, ShieldAlert, ShieldCheck } from "lucide-react";

function componentLabel(value) {
  return `${Math.round((Number(value) || 0) * 100)}%`;
}

export default function ConfidencePanel({ confidence, citations = [], warnings = [] }) {
  const [expanded, setExpanded] = useState(false);
  if (!confidence) return null;

  const score = Math.round(Number(confidence.score) || 0);
  const status = confidence.status || "Low";
  const components = confidence.components || {};
  const verification = confidence.verification || {};
  const statusClass = status.toLowerCase();

  return (
    <section className={`confidence-panel confidence-${statusClass}`} aria-label="Answer confidence analysis">
      <button
        type="button"
        className="confidence-summary"
        aria-expanded={expanded}
        onClick={() => setExpanded((open) => !open)}
      >
        <span className="confidence-icon" aria-hidden="true">
          {status === "Low" ? <ShieldAlert size={18} /> : <ShieldCheck size={18} />}
        </span>
        <span className="confidence-copy">
          <strong>{score}/100 · {status} Confidence</strong>
          <span>
            {confidence.calibrated
              ? "Calibrated confidence"
              : "Provisional, uncalibrated estimate"}
          </span>
        </span>
        <span className="confidence-progress" aria-label={`${score}% confidence`}>
          <span style={{ width: `${score}%` }} />
        </span>
        <ChevronDown className={expanded ? "confidence-chevron open" : "confidence-chevron"} size={16} />
      </button>

      {expanded && (
        <div className="confidence-details">
          <div className="confidence-breakdown">
            {[
              ["Evidence relevance", components.evidence_relevance],
              ["Retrieval agreement", components.retrieval_agreement],
              ["Evidence coverage", components.evidence_coverage],
              ["Source integrity", components.source_integrity],
            ].map(([label, value]) => (
              <div className="confidence-metric" key={label}>
                <div>
                  <span>{label}</span>
                  <strong>{componentLabel(value)}</strong>
                </div>
                <div className="confidence-mini-progress">
                  <span style={{ width: componentLabel(value) }} />
                </div>
              </div>
            ))}
          </div>

          <div className="claim-counts" aria-label="Claim verification counts">
            <span><strong>{verification.supported_claims || 0}</strong> Supported</span>
            <span><strong>{verification.partially_supported_claims || 0}</strong> Partial</span>
            <span><strong>{verification.unsupported_claims || 0}</strong> Unsupported</span>
            <span><strong>{verification.conflicting_claims || 0}</strong> Conflicting</span>
          </div>

          {(verification.unsupported || verification.conflicting) && (
            <div className="claim-verification">
              {[...(verification.unsupported || []), ...(verification.conflicting || [])]
                .slice(0, 5)
                .map((claim, index) => (
                  <div className="claim-item" key={`${claim.claim}-${index}`}>
                    <span className={`claim-status claim-${claim.status}`}>
                      {claim.status.replaceAll("_", " ")}
                    </span>
                    <p>{claim.claim}</p>
                  </div>
                ))}
            </div>
          )}

          {citations.length > 0 && (
            <div className="confidence-citations">
              <strong>Available citations</strong>
              {citations.slice(0, 5).map((citation, index) => (
                <span key={`${citation.document_id || citation.filename}-${index}`}>
                  {citation.filename || "Document"}
                  {citation.page ? ` · page ${citation.page}` : ""}
                  {citation.chunk_number ? ` · chunk ${citation.chunk_number}` : ""}
                </span>
              ))}
            </div>
          )}

          {confidence.calibration_note && (
            <p className="calibration-note">{confidence.calibration_note}</p>
          )}

          {warnings.length > 0 && (
            <div className="verification-warnings" role="alert">
              {warnings.map((warning, index) => (
                <span key={`${warning}-${index}`}>{warning}</span>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
