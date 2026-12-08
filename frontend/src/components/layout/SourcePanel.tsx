"use client";

import { useEffect, useRef } from "react";
import { BookOpen, ExternalLink, FileText, X } from "lucide-react";
import { useUIStore } from "@/store/uiStore";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { highlightKeywords } from "@/lib/highlight";
import { getSourceTitle, getSourceType } from "@/lib/sourceTypes";
import type { SourceInfo } from "@/lib/types";
import { OverlayDialog } from "./OverlayDialog";

export function SourcePanel() {
  const source = useUIStore((s) => s.activeSource);
  const query = useUIStore((s) => s.activeQuery);
  const quote = useUIStore((s) => s.activeQuote);
  const onClose = useUIStore((s) => s.closeSourcePanel);
  const isDesktop = useMediaQuery("(min-width: 1024px)");

  if (!source) return null;

  const content = (
    <SourceContent
      key={JSON.stringify([source.chunk_id, quote])}
      source={source}
      query={query}
      quote={quote}
      onClose={onClose}
    />
  );
  if (!isDesktop) {
    return (
      <OverlayDialog className="source-sheet" label="Source details" onClose={onClose}>
        <div className="source-panel">{content}</div>
      </OverlayDialog>
    );
  }

  return <DesktopSourcePanel onClose={onClose}>{content}</DesktopSourcePanel>;
}

function DesktopSourcePanel({ onClose, children }: { onClose: () => void; children: React.ReactNode }) {
  const panelRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const opener = document.activeElement;
    panelRef.current?.querySelector("button")?.focus({ preventScroll: true });

    return () => {
      if (opener instanceof HTMLElement) opener.focus({ preventScroll: true });
    };
  }, []);

  return (
    <aside
      ref={panelRef}
      className="source-panel desktop-source-panel"
      aria-label="Source details"
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
    >
      {children}
    </aside>
  );
}

interface SourceContentProps {
  source: SourceInfo;
  query: string | null;
  quote: string | null;
  onClose: () => void;
}

function SourceContent({ source, query, quote, onClose }: SourceContentProps) {
  const { icon: Icon, label } = getSourceType(source.source_type);
  const startPage = source.start_page;
  const endPage = source.end_page;
  const pageRange = startPage && (endPage && endPage > startPage
    ? `Pages ${startPage}-${endPage}`
    : `Page ${startPage}`);
  const quoteOffset = quote ? source.document.indexOf(quote) : -1;

  return (
    <>
      <header className="source-panel-header">
        <BookOpen size={18} aria-hidden="true" />
        <h2>Source details</h2>
        <button type="button" className="icon-button" aria-label="Close source details" onClick={onClose}>
          <X size={20} aria-hidden="true" />
        </button>
      </header>
      <div className="source-panel-body">
        <div className="source-type"><Icon size={16} aria-hidden="true" /> {label}</div>
        <h3>{getSourceTitle(source)}</h3>
        {source.context_header && <p className="source-section">{source.context_header}</p>}
        {source.publisher_url && (
          <a className="publisher-link" href={source.publisher_url} target="_blank" rel="noopener noreferrer">
            Official text <ExternalLink size={14} aria-hidden="true" />
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
        {pageRange && <p className="source-section">{pageRange}</p>}
        {quote && quoteOffset >= 0 ? (
          <section className="source-excerpt">
            <h4>Cited passage</h4>
            <blockquote className="cited-passage">{quote}</blockquote>
            <details className="source-context">
              <summary>Read surrounding text</summary>
              <blockquote>
                {source.document.slice(0, quoteOffset)}
                <mark className="keyword-highlight">{quote}</mark>
                {source.document.slice(quoteOffset + quote.length)}
              </blockquote>
            </details>
          </section>
        ) : source.document && (
          <section className="source-excerpt">
            <h4>Document excerpt</h4>
            <blockquote>{highlightKeywords(source.document, query)}</blockquote>
          </section>
        )}
        <dl className="source-metadata">
          {source.source_file && (
            <div>
              <dt>Source file</dt>
              <dd><FileText size={15} aria-hidden="true" /> {source.source_file.split(/[/\\]/).pop()}</dd>
            </div>
          )}
          {source.statute_numbers && <div><dt>Statutes</dt><dd>{source.statute_numbers}</dd></div>}
          {source.case_citations && <div><dt>Case citations</dt><dd>{source.case_citations}</dd></div>}
        </dl>
      </div>
    </>
  );
}
