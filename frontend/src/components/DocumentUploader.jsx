import { useRef, useState } from "react";
import { AlertCircle, CheckCircle2, FilePlus2, FileText, Image, LoaderCircle, UploadCloud, X } from "lucide-react";

const SUPPORTED_EXTENSIONS = new Set(["pdf", "txt", "docx", "png", "jpg", "jpeg"]);

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function getExtension(filename) {
  return filename.split(".").pop()?.toLowerCase() || "";
}

function fileIcon(file) {
  return ["png", "jpg", "jpeg"].includes(getExtension(file.name)) ? Image : FileText;
}

export default function DocumentUploader({ onUpload, result, uploading }) {
  const inputRef = useRef(null);
  const [files, setFiles] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [validationMessage, setValidationMessage] = useState("");

  function addFiles(fileList) {
    const incoming = Array.from(fileList || []);
    const supported = incoming.filter((file) => SUPPORTED_EXTENSIONS.has(getExtension(file.name)));
    const rejected = incoming.filter((file) => !SUPPORTED_EXTENSIONS.has(getExtension(file.name)));
    setValidationMessage(
      rejected.length
        ? `Unsupported file${rejected.length > 1 ? "s" : ""}: ${rejected.map((file) => file.name).join(", ")}. Choose PDF, DOCX, TXT, PNG, JPG, or JPEG.`
        : "",
    );
    setFiles((current) => {
      const keys = new Set(current.map(fileKey));
      return [...current, ...supported.filter((file) => !keys.has(fileKey(file)))];
    });
  }

  function removeFile(key) {
    setFiles((current) => current.filter((file) => fileKey(file) !== key));
  }

  async function submitFiles() {
    if (uploading || files.length === 0) return;
    const completed = await onUpload(files);
    if (completed) {
      setFiles([]);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <section className={`uploader-card${dragging ? " drag-active" : ""}`} aria-label="Upload documents">
      <input
        ref={inputRef}
        className="file-input-hidden"
        type="file"
        accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
        multiple
        onChange={(event) => {
          addFiles(event.target.files);
          event.target.value = "";
        }}
        aria-label="Choose documents to upload"
      />
      <div
        className="drop-zone"
        onDragEnter={(event) => { event.preventDefault(); setDragging(true); }}
        onDragOver={(event) => event.preventDefault()}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          if (!uploading) addFiles(event.dataTransfer.files);
        }}
      >
        <div className="upload-icon"><UploadCloud size={23} aria-hidden="true" /></div>
        <div className="drop-copy">
          <strong>Drop your files here</strong>
          <span>or <button type="button" className="inline-link" onClick={() => inputRef.current?.click()}>browse files</button> from your device</span>
        </div>
        <span className="upload-formats">PDF · DOCX · TXT · PNG · JPG</span>
      </div>
      <div className="ocr-note">
        <span className="ocr-note-mark"><Image size={14} aria-hidden="true" /></span>
        Scanned PDFs and images are read with local Tesseract OCR. Files stay on your machine.
      </div>

      {validationMessage && (
        <div className="inline-alert" role="alert">
          <AlertCircle size={16} aria-hidden="true" />
          <span>{validationMessage}</span>
        </div>
      )}

      {files.length > 0 && (
        <div className="upload-queue">
          <div className="queue-heading">
            <span>Ready to upload</span>
            <span>{files.length} {files.length === 1 ? "file" : "files"}</span>
          </div>
          <ul className="queue-list">
            {files.map((file) => {
              const Icon = fileIcon(file);
              const key = fileKey(file);
              return (
                <li className="queue-file" key={key}>
                  <span className="file-type-icon"><Icon size={16} aria-hidden="true" /></span>
                  <span className="queue-file-info">
                    <strong title={file.name}>{file.name}</strong>
                    <span>{getExtension(file.name).toUpperCase()} · {formatBytes(file.size)}</span>
                  </span>
                  <button
                    type="button"
                    className="icon-button queue-remove"
                    aria-label={`Remove ${file.name}`}
                    disabled={uploading}
                    onClick={() => removeFile(key)}
                  >
                    <X size={16} aria-hidden="true" />
                  </button>
                </li>
              );
            })}
          </ul>
          <button
            type="button"
            className="button button-primary upload-submit"
            disabled={uploading || files.length === 0}
            onClick={submitFiles}
          >
            {uploading
              ? <><LoaderCircle className="spin" size={17} aria-hidden="true" /> OCR and indexing…</>
              : <><FilePlus2 size={17} aria-hidden="true" /> Upload {files.length === 1 ? "file" : `${files.length} files`}</>}
          </button>
        </div>
      )}

      {result && (result.documents.length > 0 || result.failed.length > 0) && (
        <div className="upload-results" aria-live="polite">
          {result.documents.map((document) => (
            <div className="upload-result success" key={document.document_id}>
              <CheckCircle2 size={16} aria-hidden="true" />
              <span><strong>{document.filename}</strong> indexed · {document.chunks} chunks</span>
            </div>
          ))}
          {result.failed.map((failure, index) => (
            <div className="upload-result failure" key={`${failure.filename}-${index}`}>
              <AlertCircle size={16} aria-hidden="true" />
              <span><strong>{failure.filename}</strong> · {failure.error}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function fileKey(file) {
  return `${file.name}-${file.size}-${file.lastModified}`;
}
