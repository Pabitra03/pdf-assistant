import { useRef } from "react";

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DocumentSidebar({
  documents,
  selectedDocumentId,
  uploading,
  uploadError,
  isOpen,
  onClose,
  onSelect,
  onUpload,
  onDelete,
}) {
  const fileInputRef = useRef(null);

  function handleFileChange(event) {
    const file = event.target.files?.[0];
    if (file) {
      onUpload(file);
    }
    // Reset so selecting the same filename again still triggers onChange.
    event.target.value = "";
  }

  return (
    <>
      <div
        className={`sidebar-backdrop ${isOpen ? "open" : ""}`}
        aria-hidden={!isOpen}
        onClick={onClose}
      />

      <aside
        id="documents-sidebar"
        className={`sidebar ${isOpen ? "open" : ""}`}
        aria-label="Documents"
      >
        <div className="sidebar-header">
          <div className="brand-row">
            <div className="brand">
              <span className="brand-mark" aria-hidden="true">
                PA
              </span>
              <div>
                <h1>PDF Assistant</h1>
                <p className="brand-subtitle">Local document Q&amp;A</p>
              </div>
            </div>

            <button
              type="button"
              className="icon-btn sidebar-close-btn"
              onClick={onClose}
              aria-label="Close documents menu"
            >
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
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="visually-hidden"
            onChange={handleFileChange}
          />
          <button
            type="button"
            className="upload-button"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
            <span>{uploading ? "Uploading..." : "Upload PDF"}</span>
          </button>

          {uploadError && <div className="inline-error">{uploadError}</div>}
        </div>

        <div className="doc-list-section">
          <div className="section-label">Documents ({documents.length})</div>

          {documents.length === 0 ? (
            <div className="empty-sidebar">
              Upload a text-based PDF to extract pages, index chunks, and ask
              grounded questions.
            </div>
          ) : (
            <ul className="doc-list">
              {documents.map((doc) => {
                const isSelected = doc.id === selectedDocumentId;
                return (
                  <li
                    key={doc.id}
                    className={`doc-item ${isSelected ? "selected" : ""}`}
                  >
                    <button
                      type="button"
                      className="doc-select-btn"
                      onClick={() => onSelect(doc.id)}
                    >
                      <div className="doc-name" title={doc.original_filename}>
                        {doc.original_filename}
                      </div>
                      <div className="doc-meta">
                        <span className={`status-badge status-${doc.status}`}>
                          {doc.status === "processing" && (
                            <span className="pulse-dot" aria-hidden="true" />
                          )}
                          {doc.status}
                        </span>
                        <span>{formatFileSize(doc.file_size_bytes)}</span>
                        {doc.page_count != null && <span>{doc.page_count}p</span>}
                      </div>
                      {doc.status === "failed" && doc.error_message && (
                        <div className="doc-error-text">{doc.error_message}</div>
                      )}
                    </button>
                    <button
                      type="button"
                      className="icon-btn doc-delete-btn"
                      aria-label={`Delete ${doc.original_filename}`}
                      title="Delete document"
                      onClick={() => onDelete(doc)}
                    >
                      <svg
                        width="15"
                        height="15"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                      >
                        <polyline points="3 6 5 6 21 6" />
                        <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                        <path d="M10 11v6" />
                        <path d="M14 11v6" />
                        <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
                      </svg>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </aside>
    </>
  );
}
