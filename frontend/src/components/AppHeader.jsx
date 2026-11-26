import { Activity, Menu, RefreshCw, Upload } from "lucide-react";

const pageCopy = {
  workspace: {
    title: "Workspace",
    description: "Ask questions grounded in your documents.",
  },
  documents: {
    title: "Document library",
    description: "Manage the files persisted by the local backend.",
  },
};

export default function AppHeader({
  activeView,
  backendStatus,
  documentCount,
  onMenuClick,
  onUploadClick,
  onRefresh,
}) {
  const copy = pageCopy[activeView];
  const statusLabel = {
    checking: "Checking API",
    online: "API connected",
    offline: "API unavailable",
  }[backendStatus];

  return (
    <header className="app-header">
      <button
        type="button"
        className="icon-button mobile-menu-button"
        aria-label="Open navigation menu"
        onClick={onMenuClick}
      >
        <Menu size={20} aria-hidden="true" />
      </button>
      <div className="header-title">
        <h1>{copy.title}</h1>
        <p>{copy.description}</p>
      </div>
      <div className="header-actions">
        <div className="header-doc-count">
          <span className="count-number">{documentCount}</span>
          <span>{documentCount === 1 ? "document" : "documents"} in library</span>
        </div>
        <button
          type="button"
          className="button header-upload-button"
          aria-label="Upload files"
          title="Upload files"
          onClick={onUploadClick}
        >
          <Upload size={15} aria-hidden="true" />
          <span>Upload files</span>
        </button>
        <button
          type="button"
          className={`connection-status status-${backendStatus}`}
          onClick={onRefresh}
          aria-label={`${statusLabel}. Check connection again`}
          title="Check FastAPI connection"
        >
          {backendStatus === "checking"
            ? <RefreshCw className="spin" size={15} aria-hidden="true" />
            : <Activity size={15} aria-hidden="true" />}
          <span>{statusLabel}</span>
        </button>
      </div>
    </header>
  );
}
