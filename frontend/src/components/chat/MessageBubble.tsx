"use client";

import { AlertCircle } from "lucide-react";
import type { AnswerParagraph, Message, ProvisionInfo, SourceInfo } from "@/lib/types";
import { CitationCard } from "./CitationCard";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { InlineCitation } from "./InlineCitation";
import { FlagBanner } from "./FlagBanner";
import { ExportButton } from "./ExportButton";
import { PublisherLink } from "./PublisherLink";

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

  return <AssistantMessage message={message} time={time} query={query} />;
}

function AssistantMessage({ message, time, query }: Pick<MessageBubbleProps, "message" | "query"> & { time: string }) {
  const { disclaimer, sources, evidence_status: evidenceStatus, provision } = message;
  const flags = message.flags && evidenceStatus
    ? { ...message.flags, LOW_CONFIDENCE: false }
    : message.flags;
  return (
    <article className="assistant-message" aria-label="Research answer">
      <header className="answer-header">
        <h2>{provision ? "Statute text" : "Research answer"}</h2>
        <time>{time}</time>
      </header>
      {provision && <ProvisionHeader provision={provision} />}
      {flags && <FlagBanner flags={flags} />}
      {evidenceStatus === "partial" && (
        <p className="evidence-notice">The available sources only cover part of this question.</p>
      )}
      <AnswerBody message={message} query={query} />
      {sources && sources.length > 0 && <AnswerSources message={message} sources={sources} query={query} />}
      <footer className="answer-footer">
        <ExportButton message={message} />
        {disclaimer && <p>{disclaimer}</p>}
      </footer>
    </article>
  );
}

function AnswerBody({ message, query }: Pick<MessageBubbleProps, "message" | "query">) {
  const { disclaimer, sources, answer_paragraphs: paragraphs, provision } = message;
  const content = disclaimer && message.content.endsWith(disclaimer)
    ? message.content.slice(0, -disclaimer.length).trimEnd()
    : message.content;

  return (
    <div className={provision ? "answer-content provision-text" : "answer-content"}>
      {paragraphs?.length
        ? <AnswerParagraphs paragraphs={paragraphs} sources={sources ?? []} verbatim={Boolean(provision)} query={query} />
        : content}
    </div>
  );
}

function ProvisionHeader({ provision }: { provision: ProvisionInfo }) {
  return (
    <div className="provision-header">
      <p className="provision-citation">{provision.citation}</p>
      <p className="provision-scope">In force on {provision.as_of}</p>
      {provision.publisher_url && <PublisherLink href={provision.publisher_url} />}
    </div>
  );
}

interface AnswerParagraphsProps {
  paragraphs: AnswerParagraph[];
  sources: SourceInfo[];
  // The paragraphs are a provision's verbatim text, not a generated answer.
  verbatim: boolean;
  query?: string;
}

function AnswerParagraphs({ paragraphs, sources, verbatim, query }: AnswerParagraphsProps) {
  const sourcesById = new Map(sources.map((source, index) => [source.chunk_id, { source, number: index + 1 }]));
  return paragraphs.map(({ text, citations }) => (
    <p key={JSON.stringify([text, citations])}>
      {verbatim ? <ProvisionText text={text} /> : text}
      {citations.map(({ chunk_id, quote }) => {
        const match = sourcesById.get(chunk_id);
        return match && (
          <InlineCitation key={JSON.stringify([chunk_id, quote])} {...match} quote={quote} query={query} />
        );
      })}
    </p>
  ));
}

function AnswerSources({ message, sources, query }: { message: Message; sources: SourceInfo[]; query?: string }) {
  const cited = Boolean(message.answer_paragraphs?.length);
  return (
    <section className="answer-sources">
      <div className="answer-sources-header">
        <h3>{cited ? "Sources cited" : "Retrieved sources"}</h3>
        {!message.evidence_status && message.confidence_score !== undefined && <ConfidenceBadge score={message.confidence_score} />}
      </div>
      <div className="source-list">
        {sources.map((source, index) => (
          <CitationCard key={source.chunk_id || JSON.stringify([source.source_file, source.title, source.context_header, source.document])} source={source} query={query} number={cited ? index + 1 : undefined} />
        ))}
      </div>
    </section>
  );
}

const GAP = "\n[...]\n";

// A provision's verbatim text reflows like the cited passage in the source
// panel, since its line breaks come from the publisher's page layout. Each
// "[...]" stays on its own line to show where text is left out.
function ProvisionText({ text }: { text: string }) {
  return text.split(GAP).map((piece, index) => (
    <span key={index} className="provision-piece">
      {index > 0 && <span className="provision-gap">[...]</span>}
      {piece}
    </span>
  ));
}
