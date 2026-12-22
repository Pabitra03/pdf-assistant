import { useEffect, useRef, useState } from "react";

export default function CitationList({
  sources,
  activeCitationKey,
  forceExpandSignal,
}) {
  const [expanded, setExpanded] = useState(true);
  const cardRefs = useRef({});

  useEffect(() => {
    if (forceExpandSignal > 0) {
      setExpanded(true);
    }
  }, [forceExpandSignal]);

  useEffect(() => {
    if (activeCitationKey != null && expanded) {
      const target = cardRefs.current[activeCitationKey];
      target?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [activeCitationKey, expanded]);

  if (!sources || sources.length === 0) {
    return null;
  }

  return (
    <div className="citations">
      <button
        type="button"
        className="citations-toggle"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
      >
        <span>Sources ({sources.length})</span>
        <svg
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={`chevron-icon ${expanded ? "expanded" : ""}`}
          aria-hidden="true"
        >
          <polyline points="9 18 15 12 9 6" />
        </svg>
      </button>

      {expanded && (
        <div className="citations-grid">
          {sources.map((source) => {
            const key = `${source.citation_number}-${source.chunk_index}`;
            const isActive = activeCitationKey === source.citation_number;
            return (
              <div
                key={key}
                ref={(el) => {
                  cardRefs.current[source.citation_number] = el;
                }}
                className={`citation-card ${isActive ? "citation-active" : ""}`}
              >
                <div className="citation-header">
                  <span className="citation-num">[{source.citation_number}]</span>
                  <span className="citation-file" title={source.file_name}>
                    {source.file_name}
                  </span>
                  <span className="citation-page">Page {source.page_number}</span>
                  {typeof source.score === "number" && (
                    <span className="citation-score" title="Cosine similarity score">
                      {(source.score * 100).toFixed(0)}% match
                    </span>
                  )}
                </div>
                <p className="citation-snippet">{source.snippet}</p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
