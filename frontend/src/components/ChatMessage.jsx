import { useState } from "react";
import { Check, Copy, Sparkles } from "lucide-react";
import ReactMarkdown from "react-markdown";
import SourceCitation from "./SourceCitation.jsx";
import ConfidencePanel from "./ConfidencePanel.jsx";

export default function ChatMessage({ message }) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");

  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText(message.text);
      setCopied(true);
      setCopyError("");
    } catch {
      setCopyError("Clipboard access is unavailable in this browser context.");
    }
  }

  return (
    <article
      className={`message-row ${message.role}${message.isError ? " message-error" : ""}`}
    >
      {message.role === "assistant" && (
        <div className="message-avatar"><Sparkles size={15} aria-hidden="true" /></div>
      )}
      <div className="message-body">
        <div className="message-label">{message.role === "user" ? "You" : "DocuMind"}</div>
        <div className="message-content">
          {message.role === "assistant" ? (
            <ReactMarkdown
              components={{
                a: ({ children, ...props }) => (
                  <a {...props} target="_blank" rel="noreferrer">{children}</a>
                ),
                img: () => null,
              }}
            >
              {message.text}
            </ReactMarkdown>
          ) : message.text}
        </div>
        {message.role === "assistant" && !message.isError && (
          <div className="message-actions">
            <button type="button" className="copy-answer-button" onClick={copyAnswer}>
              {copied
                ? <><Check size={13} aria-hidden="true" /> Copied</>
                : <><Copy size={13} aria-hidden="true" /> Copy answer</>}
            </button>
            {copyError && <span role="alert">{copyError}</span>}
          </div>
        )}
        {message.sources?.length > 0 && (
          <div className="sources-section">
            <div className="sources-heading">
              <span>Sources</span>
              <span className="sources-count">{message.sources.length}</span>
            </div>
            {message.sources.map((source, index) => (
              <SourceCitation
                key={`${source.document_id || source.filename || "source"}-${source.rank || index}`}
                source={source}
              />
            ))}
          </div>
        )}
        {message.graphFacts?.length > 0 && (
          <div className="graph-facts">
            <span className="graph-facts-label">Related graph facts</span>
            {message.graphFacts.map((fact, index) => (
              <span key={`${fact.name}-${index}`}>
                {fact.name}{fact.filename ? ` · ${fact.filename}` : ""}
                {fact.page ? ` · page ${fact.page}` : ""}
              </span>
            ))}
          </div>
        )}
        {message.role === "assistant" && !message.isError && message.confidence && (
          <ConfidencePanel
            confidence={message.confidence}
            citations={message.citations || []}
            warnings={message.warnings || []}
          />
        )}
      </div>
    </article>
  );
}
