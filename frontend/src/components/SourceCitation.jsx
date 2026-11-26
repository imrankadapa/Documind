import { useState } from "react";
import { ChevronDown, FileText } from "lucide-react";

export default function SourceCitation({ source }) {
  const [expanded, setExpanded] = useState(false);
  const filename = source.filename || "Document source";
  const page = Number.isFinite(Number(source.page)) && source.page
    ? Number(source.page)
    : null;
  const rank = Number.isFinite(Number(source.rank)) && source.rank
    ? Number(source.rank)
    : null;
  const distance = Number.isFinite(Number(source.distance))
    ? Number(source.distance)
    : null;

  return (
    <div className={`source-card${expanded ? " source-expanded" : ""}`}>
      <button
        type="button"
        className="source-card-toggle"
        aria-expanded={expanded}
        onClick={() => setExpanded((open) => !open)}
      >
        <span className="source-file-icon"><FileText size={15} aria-hidden="true" /></span>
        <span className="source-card-copy">
          <strong>{filename}</strong>
          <span>
            {rank ? `Source ${rank}` : "Retrieved source"}
            {page ? ` · Page ${page}` : ""}
            {source.chunk_number ? ` · Chunk ${source.chunk_number}` : ""}
          </span>
        </span>
        <ChevronDown className="source-chevron" size={16} aria-hidden="true" />
      </button>
      {expanded && (
        <div className="source-passage">
          {source.text
            ? <p>{source.text}</p>
            : <p className="source-missing">No passage text was included in this response.</p>}
          {distance !== null && <span className="source-distance">FAISS distance · {distance}</span>}
        </div>
      )}
    </div>
  );
}
