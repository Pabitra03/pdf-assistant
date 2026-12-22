import { useEffect, useRef, useState } from "react";
import CitationList from "./CitationList.jsx";

function renderAnswerWithCitations(text, validNumbers, onCitationClick) {
  const validSet = new Set(validNumbers);
  const parts = text.split(/(\[\d+\])/g);

  return parts.map((part, index) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (match) {
      const num = Number(match[1]);
      if (validSet.has(num)) {
        return (
          <button
            key={index}
            type="button"
            className="inline-citation"
            onClick={() => onCitationClick(num)}
            title={`View source [${num}]`}
          >
            [{num}]
          </button>
        );
      }
    }
    return <span key={index}>{part}</span>;
  });
}

function MenuIcon() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <line x1="3" y1="6" x2="21" y2="6" />
      <line x1="3" y1="12" x2="21" y2="12" />
      <line x1="3" y1="18" x2="21" y2="18" />
    </svg>
  );
}

export default function ChatPanel({
  document,
  messages,
  sending,
  loadingHistory,
  chatError,
  uploading,
  sidebarOpen,
  onToggleSidebar,
  onUpload,
  onSendQuestion,
  onNewChat,
}) {
  const [question, setQuestion] = useState("");
  const [highlighted, setHighlighted] = useState({});
  const [expandSignals, setExpandSignals] = useState({});
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);
  const emptyUploadRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
  }, [question]);

  function handleSubmit(event) {
    event.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || sending || !document || document.status !== "ready") {
      return;
    }
    onSendQuestion(trimmed);
    setQuestion("");
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      handleSubmit(event);
    }
  }

  function handleCitationClick(messageId, citationNumber) {
    setExpandSignals((prev) => ({
      ...prev,
      [messageId]: (prev[messageId] || 0) + 1,
    }));
    setHighlighted((prev) => ({
      ...prev,
      [messageId]: prev[messageId] === citationNumber ? null : citationNumber,
    }));
  }

  function handleEmptyUploadChange(event) {
    const file = event.target.files?.[0];
    if (file) {
      onUpload(file);
    }
    event.target.value = "";
  }

  if (!document) {
    return (
      <main className="chat-panel">
        <header className="chat-header mobile-only-header">
          <button
            type="button"
            className="icon-btn menu-btn"
            onClick={onToggleSidebar}
            aria-label="Open documents menu"
            aria-controls="documents-sidebar"
            aria-expanded={sidebarOpen}
          >
            <MenuIcon />
          </button>
          <span className="mobile-header-title">PDF Assistant</span>
        </header>

        <div className="empty-main">
          <div className="empty-state">
            <h2>Ask questions from your PDFs</h2>
            <p>
              Upload a text-based PDF to index its pages and get direct answers
              with page-level citations.
            </p>
            <input
              ref={emptyUploadRef}
              type="file"
              accept=".pdf,application/pdf"
              className="visually-hidden"
              onChange={handleEmptyUploadChange}
            />
            <div className="empty-actions">
              <button
                type="button"
                className="upload-button empty-upload-btn"
                onClick={() => emptyUploadRef.current?.click()}
                disabled={uploading}
              >
                {uploading ? "Uploading..." : "Upload PDF"}
              </button>
              <button
                type="button"
                className="secondary-btn mobile-open-docs-btn"
                onClick={onToggleSidebar}
              >
                View documents
              </button>
            </div>
          </div>
        </div>
      </main>
    );
  }

  const isReady = document.status === "ready";

  return (
    <main className="chat-panel">
      <header className="chat-header">
        <div className="chat-header-left">
          <button
            type="button"
            className="icon-btn menu-btn"
            onClick={onToggleSidebar}
            aria-label="Open documents menu"
            aria-controls="documents-sidebar"
            aria-expanded={sidebarOpen}
          >
            <MenuIcon />
          </button>

          <div className="chat-header-info">
            <h2 title={document.original_filename}>{document.original_filename}</h2>
            <div className="chat-header-meta">
              <span className={`status-badge status-${document.status}`}>
                {document.status === "processing" && (
                  <span className="pulse-dot" aria-hidden="true" />
                )}
                {document.status}
              </span>
              {document.page_count != null && (
                <span className="header-meta">{document.page_count} pages</span>
              )}
            </div>
          </div>
        </div>

        {messages.length > 0 && (
          <button type="button" className="secondary-btn new-chat-btn" onClick={onNewChat}>
            New chat
          </button>
        )}
      </header>

      <div className="messages-container">
        <div className="messages-inner">
          {document.status === "processing" && (
            <div className="banner banner-info">
              Extracting text, chunking, and generating embeddings in the
              background. You can ask questions once status changes to{" "}
              <strong>ready</strong>.
            </div>
          )}

          {document.status === "failed" && (
            <div className="banner banner-error">
              Ingestion failed: {document.error_message || "Unknown error."}
            </div>
          )}

          {loadingHistory ? (
            <div className="empty-chat">Loading conversation history...</div>
          ) : messages.length === 0 && isReady ? (
            <div className="empty-chat">
              <h3>Document is ready</h3>
              <p>
                Ask a question about{" "}
                <strong>{document.original_filename}</strong>. Answers use only
                retrieved passages and include source citations.
              </p>
            </div>
          ) : (
            <div className="messages-list">
              {messages.map((msg) => (
                <article
                  key={msg.id}
                  className={`message-row message-${msg.role}`}
                >
                  <div className="message-bubble">
                    <div className="message-role">
                      {msg.role === "user" ? "You" : "Assistant"}
                    </div>
                    <div className="message-content">
                      {msg.role === "assistant"
                        ? renderAnswerWithCitations(
                            msg.content,
                            (msg.sources || []).map((s) => s.citation_number),
                            (num) => handleCitationClick(msg.id, num)
                          )
                        : msg.content}
                    </div>
                    {msg.role === "assistant" && (
                      <CitationList
                        sources={msg.sources}
                        activeCitationKey={highlighted[msg.id] ?? null}
                        forceExpandSignal={expandSignals[msg.id] || 0}
                      />
                    )}
                  </div>
                </article>
              ))}

              {sending && (
                <article className="message-row message-assistant">
                  <div className="message-bubble thinking-bubble">
                    <div className="message-role">Assistant</div>
                    <div className="message-content">
                      Searching document and generating answer...
                    </div>
                  </div>
                </article>
              )}
            </div>
          )}

          {chatError && <div className="banner banner-error">{chatError}</div>}
          <div ref={messagesEndRef} />
        </div>
      </div>

      <form className="chat-composer" onSubmit={handleSubmit}>
        <div className="composer-inner">
          <textarea
            ref={textareaRef}
            rows={1}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              isReady
                ? "Ask a question about this document..."
                : `Waiting for document (${document.status})...`
            }
            disabled={!isReady || sending}
          />
          <button
            type="submit"
            className="send-button"
            disabled={!isReady || sending || !question.trim()}
          >
            {sending ? "Sending" : "Send"}
          </button>
        </div>
      </form>
    </main>
  );
}
