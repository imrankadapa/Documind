import { useEffect, useRef, useState } from "react";
import { ArrowDownToLine, ArrowUpRight, FileText, LoaderCircle, Send, Sparkles } from "lucide-react";
import ChatMessage from "./ChatMessage.jsx";

const suggestions = [
  "Summarize the key points",
  "Find important dates or figures",
  "What should I know from these files?",
];

export default function ChatWorkspace({
  documents,
  messages,
  onAsk,
  onOpenDocuments,
  selectedDocuments,
}) {
  const [question, setQuestion] = useState("");
  const [thinking, setThinking] = useState(false);
  const [scopedDocumentsOpen, setScopedDocumentsOpen] = useState(false);
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, thinking]);

  async function submitQuestion(text = question) {
    const cleanQuestion = text.trim();
    if (!cleanQuestion || thinking || selectedDocuments.length === 0) return;
    setQuestion("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
    setThinking(true);
    try {
      await onAsk(cleanQuestion);
    } finally {
      setThinking(false);
    }
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submitQuestion();
    }
  }

  return (
    <section className="chat-page" aria-label="Document questions and answers">
      <div className="chat-context">
        <div className="context-icon"><FileText size={17} aria-hidden="true" /></div>
        <div className="context-copy">
          <strong>{selectedDocuments.length} of {documents.length} documents selected</strong>
          <span>Answers are grounded in the selected files.</span>
        </div>
        <button
          type="button"
          className="context-button"
          aria-expanded={scopedDocumentsOpen}
          onClick={() => setScopedDocumentsOpen((open) => !open)}
        >
          {scopedDocumentsOpen ? "Hide files" : "Review files"}
          <ArrowDownToLine className={scopedDocumentsOpen ? "rotate-icon" : ""} size={15} aria-hidden="true" />
        </button>
        <button type="button" className="text-button context-library-link" onClick={onOpenDocuments}>
          Library <ArrowUpRight size={14} aria-hidden="true" />
        </button>
      </div>
      {scopedDocumentsOpen && (
        <div className="scoped-documents" aria-label="Documents in question scope">
          {selectedDocuments.length === 0
            ? <span>No documents selected. Choose files from the library.</span>
            : selectedDocuments.map((document) => (
              <span className="scope-chip" key={document.document_id}>
                <FileText size={13} aria-hidden="true" /> {document.filename}
              </span>
            ))}
        </div>
      )}

      <div className="conversation">
        {messages.length === 0 ? (
          <div className="conversation-empty">
            <div className="assistant-orb"><Sparkles size={22} aria-hidden="true" /></div>
            <p className="eyebrow">DOCUMENT Q&amp;A</p>
            <h2>What would you like to know?</h2>
            <p className="empty-description">
              Ask a question across your selected documents. Answers include passages to help you verify the source.
            </p>
            <div className="suggestion-list">
              {suggestions.map((suggestion) => (
                <button
                  type="button"
                  className="suggestion-chip"
                  key={suggestion}
                  disabled={thinking || selectedDocuments.length === 0}
                  onClick={() => submitQuestion(suggestion)}
                >
                  {suggestion}
                  <ArrowUpRight size={14} aria-hidden="true" />
                </button>
              ))}
            </div>
            {selectedDocuments.length === 0 && (
              <p className="selection-reminder">Select at least one document in the library to ask a question.</p>
            )}
          </div>
        ) : (
          <div className="message-list" aria-live="polite">
            {messages.map((message) => (
              <ChatMessage message={message} key={message.id} />
            ))}
            {thinking && (
              <div className="message-row assistant thinking-row" role="status" aria-label="Searching documents and generating an answer">
                <div className="message-avatar"><Sparkles size={15} aria-hidden="true" /></div>
                <div className="message-body">
                  <div className="message-label">DocuMind</div>
                  <div className="thinking-state">
                    <LoaderCircle className="spin" size={16} aria-hidden="true" />
                    Searching selected files and preparing an answer…
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      <form
        className="question-composer"
        onSubmit={(event) => { event.preventDefault(); submitQuestion(); }}
      >
        <label className="sr-only" htmlFor="question-input">Ask a question about selected documents</label>
        <textarea
          id="question-input"
          ref={textareaRef}
          value={question}
          rows={1}
          maxLength={4000}
          placeholder={selectedDocuments.length ? "Ask a question about your documents…" : "Select a document to get started…"}
          disabled={thinking || selectedDocuments.length === 0}
          onChange={(event) => {
            setQuestion(event.target.value);
            event.target.style.height = "auto";
            event.target.style.height = `${Math.min(event.target.scrollHeight, 160)}px`;
          }}
          onKeyDown={handleKeyDown}
        />
        <button
          type="submit"
          className="send-button"
          aria-label="Send question"
          disabled={thinking || selectedDocuments.length === 0 || !question.trim()}
          title="Send question (Enter)"
        >
          {thinking
            ? <LoaderCircle className="spin" size={17} aria-hidden="true" />
            : <Send size={17} aria-hidden="true" />}
        </button>
        <div className="composer-meta">
          <span><Sparkles size={12} aria-hidden="true" /> Local answer generation · Conversation stays in this tab</span>
          <span>Enter to send · Shift + Enter for a new line</span>
        </div>
      </form>
    </section>
  );
}
