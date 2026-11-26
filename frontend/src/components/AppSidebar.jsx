import {
  BookOpen,
  Check,
  ChevronRight,
  FileText,
  Layers3,
  MessageSquareText,
  Plus,
  Sparkles,
  X,
} from "lucide-react";

export default function AppSidebar({
  activeView,
  backendStatus,
  documents,
  mobileOpen,
  neo4jStatus,
  onClose,
  onNewChat,
  onNavigate,
  onToggleDocument,
  selectedIds,
}) {
  return (
    <aside className={`app-sidebar${mobileOpen ? " sidebar-open" : ""}`}>
      <div className="sidebar-brand">
        <div className="brand-mark"><Sparkles size={19} aria-hidden="true" /></div>
        <div>
          <span className="brand-name">DocuMind</span>
          <span className="brand-caption">DOCUMENT INTELLIGENCE</span>
        </div>
        <button
          type="button"
          className="icon-button sidebar-close"
          aria-label="Close navigation menu"
          onClick={onClose}
        >
          <X size={18} aria-hidden="true" />
        </button>
      </div>

      <button type="button" className="new-chat-button" onClick={onNewChat}>
        <Plus size={17} aria-hidden="true" />
        <span>New question</span>
        <span className="shortcut-key">↵</span>
      </button>

      <nav className="primary-nav" aria-label="Main navigation">
        <span className="sidebar-section-label">WORKSPACE</span>
        <button
          type="button"
          className={`nav-item${activeView === "workspace" ? " active" : ""}`}
          aria-current={activeView === "workspace" ? "page" : undefined}
          onClick={() => onNavigate("workspace")}
        >
          <MessageSquareText size={17} aria-hidden="true" />
          <span>Ask documents</span>
          <ChevronRight className="nav-chevron" size={15} aria-hidden="true" />
        </button>
        <button
          type="button"
          className={`nav-item${activeView === "documents" ? " active" : ""}`}
          aria-current={activeView === "documents" ? "page" : undefined}
          onClick={() => onNavigate("documents")}
        >
          <BookOpen size={17} aria-hidden="true" />
          <span>Document library</span>
          <span className="nav-count">{documents.length}</span>
        </button>
      </nav>

      <div className="sidebar-documents">
        <div className="sidebar-section-heading">
          <span className="sidebar-section-label">DOCUMENT LIBRARY</span>
          {documents.length > 0 && (
            <button type="button" className="text-button" onClick={() => onNavigate("documents")}>
              View all
            </button>
          )}
        </div>
        {documents.length === 0 ? (
          <p className="sidebar-empty">Your uploaded files will appear here.</p>
        ) : (
          <ul className="sidebar-document-list">
            {documents.map((document) => {
              const selected = selectedIds.includes(document.document_id);
              return (
                <li key={document.document_id}>
                  <button
                    type="button"
                    className={`sidebar-document${selected ? " selected" : ""}`}
                    onClick={() => onToggleDocument(document.document_id)}
                    aria-pressed={selected}
                    title={`${selected ? "Remove from" : "Add to"} question scope: ${document.filename}`}
                  >
                    <span className="sidebar-file-icon"><FileText size={15} aria-hidden="true" /></span>
                    <span className="sidebar-file-name">{document.filename}</span>
                    <span className={`selection-check${selected ? " checked" : ""}`}>
                      {selected && <Check size={12} aria-hidden="true" />}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="sidebar-footer">
        <div className="local-ai-card">
          <div className="local-ai-icon"><Layers3 size={16} aria-hidden="true" /></div>
          <div className="local-ai-copy">
            <strong>Local services</strong>
            <span>
              {backendStatus === "online"
                ? `FastAPI connected · ${neo4jStatus === "connected"
                  ? "Neo4j connected"
                  : neo4jStatus === "disabled"
                    ? "Neo4j optional"
                    : neo4jStatus === "unavailable"
                      ? "Neo4j unavailable"
                      : "graph status unknown"}`
                : backendStatus === "checking" ? "Checking FastAPI…" : "FastAPI connection needed"}
            </span>
          </div>
          <span className={`status-dot ${backendStatus}`} />
        </div>
        <p className="sidebar-session-note">Chat stays in this tab; documents persist in the local backend.</p>
      </div>
    </aside>
  );
}
