import React, { useEffect, useMemo, useState } from "react";
import ReactDOM from "react-dom/client";
import { AlertCircle, Plus, RefreshCw, X } from "lucide-react";
import AppHeader from "./components/AppHeader.jsx";
import AppSidebar from "./components/AppSidebar.jsx";
import ChatWorkspace from "./components/ChatWorkspace.jsx";
import DocumentList from "./components/DocumentList.jsx";
import DocumentUploader from "./components/DocumentUploader.jsx";
import { api } from "./services/api.js";
import "./style.css";

function App() {
  const [documents, setDocuments] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [messages, setMessages] = useState([]);
  const [activeView, setActiveView] = useState("workspace");
  const [backendStatus, setBackendStatus] = useState("checking");
  const [neo4jStatus, setNeo4jStatus] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [notice, setNotice] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [showUploader, setShowUploader] = useState(false);

  const selectedDocuments = useMemo(
    () => documents.filter((document) => selectedIds.includes(document.document_id)),
    [documents, selectedIds],
  );

  async function checkBackend() {
    setBackendStatus("checking");
    try {
      const [response, documentsResponse] = await Promise.all([
        api.get("/health"),
        api.listDocuments(),
      ]);
      setBackendStatus(response.data.backend === "ok" ? "online" : "offline");
      setNeo4jStatus(response.data.neo4j || null);
      const persistedDocuments = documentsResponse.data.documents || [];
      setDocuments(persistedDocuments);
      setSelectedIds((current) => {
        const available = new Set(persistedDocuments.map((document) => document.document_id));
        const retained = current.filter((documentId) => available.has(documentId));
        return retained.length ? retained : persistedDocuments.map((document) => document.document_id);
      });
    } catch {
      setBackendStatus("offline");
      setNeo4jStatus(null);
    }
  }

  useEffect(() => {
    checkBackend();
  }, []);

  function toggleDocument(documentId) {
    setSelectedIds((current) => (
      current.includes(documentId)
        ? current.filter((id) => id !== documentId)
        : [...current, documentId]
    ));
  }

  async function uploadFiles(files) {
    if (uploading || !files.length) return;
    setUploading(true);
    setUploadResult(null);
    setNotice("");

    try {
      const response = await api.uploadDocuments(files);
      const uploaded = (response.data.documents || []).map((document) => ({
        ...document,
        size: files.find((file) => file.name === document.filename)?.size,
      }));
      const failed = response.data.failed || [];
      setDocuments((current) => [...current, ...uploaded]);
      setSelectedIds((current) => [
        ...new Set([...current, ...uploaded.map((document) => document.document_id)]),
      ]);
      setUploadResult({
        documents: uploaded,
        failed,
      });
      if (failed.length) {
        setNotice(`Some files could not be processed: ${failed.map((failure) => `${failure.filename}: ${failure.error}`).join("; ")}`);
      }
      return true;
    } catch (error) {
      setNotice(api.getErrorMessage(error, "Upload failed. Check that FastAPI is running."));
      return false;
    } finally {
      setUploading(false);
    }
  }

  async function askQuestion(question) {
    const cleanQuestion = question.trim();
    if (!cleanQuestion || !selectedDocuments.length) return;

    setNotice("");
    setMessages((current) => [...current, {
      id: createId(),
      role: "user",
      text: cleanQuestion,
    }]);

    try {
      const response = await api.askQuestion(
        cleanQuestion,
        selectedDocuments.map((document) => document.document_id),
      );
      setMessages((current) => [...current, {
        id: createId(),
        role: "assistant",
        text: response.data.answer || "The backend returned an empty answer.",
        sources: response.data.sources || [],
        graphFacts: response.data.graph_facts || [],
        confidence: response.data.confidence || null,
        citations: response.data.citations || [],
        warnings: response.data.warnings || [],
      }]);
    } catch (error) {
      const message = api.getErrorMessage(
        error,
        "Could not get an answer. Check the FastAPI and Ollama services, then try again.",
      );
      setMessages((current) => [...current, {
        id: createId(),
        role: "assistant",
        text: message,
        isError: true,
      }]);
    }
  }

  async function deleteDocument(documentId) {
    try {
      await api.deleteDocument(documentId);
      setDocuments((current) => current.filter((document) => document.document_id !== documentId));
      setSelectedIds((current) => current.filter((id) => id !== documentId));
      setNotice("Document deleted.");
    } catch (error) {
      setNotice(api.getErrorMessage(error, "Could not delete the document."));
    }
  }

  function openUploader() {
    setActiveView("documents");
    setShowUploader(true);
    setMobileMenuOpen(false);
    setNotice("");
  }

  function startNewChat() {
    setMessages([]);
    setNotice("");
    setActiveView("workspace");
    setShowUploader(false);
    setMobileMenuOpen(false);
  }

  function navigate(view) {
    setActiveView(view);
    setMobileMenuOpen(false);
    setNotice("");
  }

  return (
    <div className="app-shell">
      {mobileMenuOpen && (
        <button
          className="sidebar-backdrop"
          type="button"
          aria-label="Close navigation menu"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}
      <AppSidebar
        activeView={activeView}
        backendStatus={backendStatus}
        documents={documents}
        mobileOpen={mobileMenuOpen}
        neo4jStatus={neo4jStatus}
        onClose={() => setMobileMenuOpen(false)}
        onNewChat={startNewChat}
        onNavigate={navigate}
        onToggleDocument={toggleDocument}
        selectedIds={selectedIds}
      />

      <main className="main-shell">
        <AppHeader
          activeView={activeView}
          backendStatus={backendStatus}
          documentCount={documents.length}
          onMenuClick={() => setMobileMenuOpen(true)}
          onUploadClick={openUploader}
          onRefresh={checkBackend}
        />

        {notice && (
          <div className="notice-banner" role="alert">
            <AlertCircle size={17} aria-hidden="true" />
            <span>{notice}</span>
            <button type="button" aria-label="Dismiss message" onClick={() => setNotice("")}>
              <X size={16} aria-hidden="true" />
            </button>
          </div>
        )}

        <div className="page-content">
          {activeView === "documents" ? (
            <section className="library-page" aria-labelledby="library-title">
              <div className="page-intro">
                <div>
                  <p className="eyebrow">YOUR COLLECTION</p>
                  <h1 id="library-title">Documents</h1>
                  <p className="page-description">
                    Choose which indexed files DocuMind should use for your next answer.
                  </p>
                </div>
                <button
                  type="button"
                  className="button button-primary"
                  onClick={() => setShowUploader((open) => !open)}
                >
                  <Plus size={17} aria-hidden="true" />
                  Add documents
                </button>
              </div>
              {showUploader && (
                <DocumentUploader
                  onUpload={uploadFiles}
                  result={uploadResult}
                  uploading={uploading}
                />
              )}
              <DocumentList
                documents={documents}
                onToggleDocument={toggleDocument}
                onDelete={deleteDocument}
                selectedIds={selectedIds}
              />
            </section>
          ) : documents.length === 0 ? (
            <section className="welcome-page" aria-labelledby="welcome-title">
              <div className="welcome-copy">
                <p className="eyebrow">PRIVATE BY DESIGN · LOCAL DOCUMENT AI</p>
                <h1 id="welcome-title">Your documents,<br />ready to answer.</h1>
                <p>
                  Upload reports, notes, or scanned files. Ask questions and get
                  grounded answers with source passages you can verify.
                </p>
                <div className="welcome-points">
                  <span><span className="point-dot" /> Search across your selected documents</span>
                  <span><span className="point-dot" /> Scanned pages processed with local OCR</span>
                </div>
              </div>
              <DocumentUploader
                onUpload={uploadFiles}
                result={uploadResult}
                uploading={uploading}
              />
              <div className="welcome-footnote">
                PDF, DOCX, TXT, PNG, JPG, and JPEG · Files are processed by your local backend
              </div>
            </section>
          ) : (
            <ChatWorkspace
              documents={documents}
              messages={messages}
              onAsk={askQuestion}
              onOpenDocuments={() => navigate("documents")}
              selectedDocuments={selectedDocuments}
            />
          )}
        </div>
        {backendStatus === "offline" && (
          <div className="offline-hint">
            <span>FastAPI is not reachable.</span>
            <button type="button" onClick={checkBackend}>
              <RefreshCw size={14} aria-hidden="true" /> Retry connection
            </button>
          </div>
        )}
      </main>
    </div>
  );
}

function createId() {
  return globalThis.crypto?.randomUUID?.()
    || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

if (import.meta.hot) {
  import.meta.hot.dispose(() => root.unmount());
}
