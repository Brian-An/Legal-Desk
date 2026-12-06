import type { Conversation, Message } from "./types";
import { getSourceTitle } from "./sourceTypes";

export function deriveTitle(firstMessage: string): string {
  const cleaned = firstMessage.replace(/\s+/g, " ").trim();
  return cleaned.length > 40 ? cleaned.substring(0, 40) + "..." : cleaned;
}

export function groupConversations(conversations: Conversation[]): {
  pinned: Conversation[];
  recent: Conversation[];
} {
  const saved = conversations
    .filter((conversation) => conversation.messages.length || conversation.pinned || conversation.titleEdited)
    .sort((a, b) => b.updated_at - a.updated_at);
  return {
    pinned: saved.filter((conversation) => conversation.pinned),
    recent: saved.filter((conversation) => !conversation.pinned),
  };
}

export function formatForReport(message: Message): string {
  let text = message.content;
  if (message.answer_paragraphs?.length && message.sources?.length) {
    const numbers = new Map(message.sources.map((source, index) => [source.chunk_id, index + 1]));
    text = message.answer_paragraphs.map(({ text, citations }) => {
      const references = citations.flatMap(({ chunk_id }) => {
        const number = numbers.get(chunk_id);
        return number === undefined ? [] : [`[${number}]`];
      });
      return [text, ...references].join(" ");
    }).join("\n\n");
  }

  if (message.evidence_status === "partial") {
    text = `The available sources only cover part of this question.\n\n${text}`;
  }

  // Strip markdown formatting
  text = text.replace(/\*\*(.*?)\*\*/g, "$1");
  text = text.replace(/\*(.*?)\*/g, "$1");
  text = text.replace(/`(.*?)`/g, "$1");
  text = text.replace(/^#{1,6}\s+/gm, "");
  text = text.replace(/^[-*]\s+/gm, "- ");

  // Append sources
  if (message.sources && message.sources.length > 0) {
    text += "\n\nSources:\n";
    message.sources.forEach((src, i) => {
      text += `${i + 1}. ${getSourceTitle(src)}`;
      if (src.context_header) text += ` (${src.context_header})`;
      if (src.start_page) {
        text += src.end_page && src.end_page > src.start_page
          ? `, pp. ${src.start_page}-${src.end_page}`
          : `, p. ${src.start_page}`;
      }
      text += "\n";
    });
  }

  return text.trim();
}

export function getConfidenceLevel(score: number): "high" | "medium" | "low" {
  if (score > 0.9) return "high";
  if (score > 0.6) return "medium";
  return "low";
}

export function formatConversationForReport(
  conversation: Conversation,
): string {
  const header = [
    "====================================",
    "CASE REFERENCE / REPORT EXPORT",
    "====================================",
    `Conversation: ${conversation.title}`,
    `Date: ${new Date(conversation.created_at).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })}`,
    `Session ID: ${conversation.session_id}`,
    `Total Messages: ${conversation.messages.length}`,
    "------------------------------------",
    "",
  ].join("\n");

  const body = conversation.messages
    .map((msg) => {
      const timestamp = new Date(msg.timestamp).toLocaleString("en-US");
      const role = msg.role === "user" ? "OFFICER QUERY" : "SYSTEM RESPONSE";
      let entry = `[${timestamp}] ${role}:\n${formatForReport(msg)}`;

      if (msg.role === "assistant") {
        if (!msg.evidence_status && msg.confidence_score !== undefined) {
          const level = getConfidenceLevel(msg.confidence_score);
          entry += `\nConfidence: ${(msg.confidence_score * 100).toFixed(0)}% (${level})`;
        }
        if (msg.flags) {
          const activeFlags = Object.entries(msg.flags)
            .filter(([, v]) => v)
            .map(([k]) => k);
          if (activeFlags.length > 0) {
            entry += `\nFlags: ${activeFlags.join(", ")}`;
          }
        }
        if (msg.disclaimer) {
          entry += `\nDisclaimer: ${msg.disclaimer}`;
        }
      }
      return entry;
    })
    .join("\n\n------------------------------------\n\n");

  const footer = [
    "",
    "====================================",
    "END OF EXPORT",
    `Generated: ${new Date().toLocaleString("en-US")}`,
    "This system provides legal information, not formal legal advice.",
    "====================================",
  ].join("\n");

  return `${header}${body}\n${footer}`;
}
