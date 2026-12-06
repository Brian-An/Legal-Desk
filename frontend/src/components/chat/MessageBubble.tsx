"use client";

import { AlertCircle } from "lucide-react";
import type { Message } from "@/lib/types";
import { CitationCard } from "./CitationCard";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { InlineCitation } from "./InlineCitation";
import { FlagBanner } from "./FlagBanner";
import { ExportButton } from "./ExportButton";

interface MessageBubbleProps {
  message: Message;
  query?: string;
  onRetry?: () => void;
}

export function MessageBubble({ message, query, onRetry }: MessageBubbleProps) {
  const time = new Date(message.timestamp).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  if (message.role === "user") {
    return (
      <article className="user-message" aria-label="Your question">
        <div className="message-meta">You <time>{time}</time></div>
        <div className="question-bubble">{message.content}</div>
      </article>
    );
  }

  if (message.failed) {
    return (
      <div className="request-error">
        <AlertCircle size={20} aria-hidden="true" />
        <p role="alert">{message.content}</p>
        {onRetry && <button type="button" onClick={onRetry} className="utility-button">Retry</button>}
      </div>
    );
  }

  const { disclaimer, sources, answer_paragraphs: paragraphs, evidence_status: evidenceStatus } = message;
  const sourcesById = new Map(sources?.map((source, index) => [source.chunk_id, { source, number: index + 1 }]));
  const showEvidenceNotice = evidenceStatus === "partial";
  const flags = message.flags && evidenceStatus
    ? { ...message.flags, LOW_CONFIDENCE: false }
    : message.flags;
  const content = disclaimer && message.content.endsWith(disclaimer)
    ? message.content.slice(0, -disclaimer.length).trimEnd()
    : message.content;

  return (
    <article className="assistant-message" aria-label="Research answer">
      <header className="answer-header">
        <h2>Research answer</h2>
        <time>{time}</time>
      </header>
      {flags && <FlagBanner flags={flags} />}
      {showEvidenceNotice && (
        <p className="evidence-notice">The available sources only cover part of this question.</p>
      )}
      <div className="answer-content">
        {paragraphs?.length
          ? paragraphs.map(({ text, citations }) => (
            <p key={JSON.stringify([text, citations])}>
              {text}
              {citations.map(({ chunk_id, quote }) => {
                const match = sourcesById.get(chunk_id);
                return match && (
                  <InlineCitation key={JSON.stringify([chunk_id, quote])} {...match} quote={quote} query={query} />
                );
              })}
            </p>
          ))
          : content}
      </div>
      {sources && sources.length > 0 && (
        <section className="answer-sources">
          <div className="answer-sources-header">
            <h3>{paragraphs?.length ? "Sources cited" : "Retrieved sources"}</h3>
            {!evidenceStatus && message.confidence_score !== undefined && <ConfidenceBadge score={message.confidence_score} />}
          </div>
          <div className="source-list">
            {sources.map((source, index) => (
              <CitationCard key={source.chunk_id || JSON.stringify([source.source_file, source.title, source.context_header, source.document])} source={source} query={query} number={paragraphs?.length ? index + 1 : undefined} />
            ))}
          </div>
        </section>
      )}
      <footer className="answer-footer">
        <ExportButton message={message} />
        {disclaimer && <p>{disclaimer}</p>}
      </footer>
    </article>
  );
}
