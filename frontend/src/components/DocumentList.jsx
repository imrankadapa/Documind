import { useMemo, useState } from "react";
import { Check, FileText, Image, Search, Trash2 } from "lucide-react";

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return null;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DocumentList({ documents, onToggleDocument, onDelete, selectedIds }) {
  const [search, setSearch] = useState("");
  const filteredDocuments = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return documents;
    return documents.filter((document) => (
      document.filename.toLowerCase().includes(term)
      || document.file_type.toLowerCase().includes(term)
    ));
  }, [documents, search]);

  if (documents.length === 0) {
    return (
      <div className="library-empty">
        <div className="library-empty-icon"><FileText size={23} aria-hidden="true" /></div>
        <h2>No documents in the library</h2>
        <p>Upload files above to index them and ask questions about their contents.</p>
      </div>
    );
  }

  return (
    <section className="library-panel" aria-label="Uploaded documents">
      <div className="library-toolbar">
        <div>
          <h2>Uploaded files</h2>
          <p>{documents.length} indexed {documents.length === 1 ? "document" : "documents"} in the library</p>
        </div>
        <label className="library-search">
          <Search size={16} aria-hidden="true" />
          <span className="sr-only">Filter documents by name or type</span>
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search documents"
          />
        </label>
      </div>
      {filteredDocuments.length === 0 ? (
        <p className="no-filter-results">No files match “{search}”.</p>
      ) : (
        <ul className="library-list">
          {filteredDocuments.map((document) => {
            const selected = selectedIds.includes(document.document_id);
            const isImage = ["png", "jpg", "jpeg"].includes(document.file_type);
            const Icon = isImage ? Image : FileText;
            return (
              <li key={document.document_id}>
                <div className={`library-document-row${selected ? " is-selected" : ""}`}>
                  <button
                    type="button"
                    className={`library-document${selected ? " is-selected" : ""}`}
                    onClick={() => onToggleDocument(document.document_id)}
                    aria-pressed={selected}
                  >
                    <span className="library-file-icon"><Icon size={19} aria-hidden="true" /></span>
                    <span className="library-document-main">
                      <strong title={document.filename}>{document.filename}</strong>
                      <span>
                        {document.file_type.toUpperCase()}
                        {formatBytes(document.size) && ` · ${formatBytes(document.size)}`}
                        {Number.isFinite(document.chunks) && ` · ${document.chunks} chunks`}
                      </span>
                    </span>
                    <span className={`library-selected${selected ? " checked" : ""}`}>
                      {selected ? <><Check size={14} aria-hidden="true" /> In question scope</> : "Add to question scope"}
                    </span>
                  </button>
                  <button
                    type="button"
                    className="icon-button library-delete"
                    aria-label={`Delete ${document.filename}`}
                    title="Delete document"
                    onClick={() => onDelete(document.document_id)}
                  >
                    <Trash2 size={16} aria-hidden="true" />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      <p className="library-footnote">
        Documents are persisted by the local backend until explicitly deleted.
      </p>
    </section>
  );
}
