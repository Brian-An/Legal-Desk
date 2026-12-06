"use client";

import { LoaderCircle } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Message } from "@/lib/types";
import { MessageBubble } from "./MessageBubble";

interface ChatStreamProps {
  messages: Message[];
  isLoading: boolean;
  onRetry: (question: string, failedMessageId: string) => void;
}

export function ChatStream({ messages, isLoading, onRetry }: ChatStreamProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const latestMessage = messages.at(-1);

  useEffect(() => {
    const viewport = scrollRef.current;
    const latest = viewport?.firstElementChild?.lastElementChild;
    if (!viewport || !latest) return;

    const bounds = latest.getBoundingClientRect();
    const readFromTop = !isLoading && latestMessage?.role === "assistant" &&
      !latestMessage.failed && bounds.height > viewport.clientHeight;

    viewport.scrollTop = readFromTop
      ? viewport.scrollTop + bounds.top - viewport.getBoundingClientRect().top
      : viewport.scrollHeight;
  }, [latestMessage, isLoading]);

  let latestQuestion: string | undefined;
  const entries = [];
  for (const [index, message] of messages.entries()) {
    if (message.role === "user") latestQuestion = message.content;
    const query = latestQuestion;
    const canRetry = message.failed && query && index === messages.length - 1 && !isLoading;
    entries.push(
      <MessageBubble
        key={message.id}
        message={message}
        query={query}
        onRetry={canRetry ? () => onRetry(query, message.id) : undefined}
      />,
    );
  }

  return (
    <div ref={scrollRef} className="chat-scroll" role="log" aria-label="Messages">
      <div className="chat-stream">
        {entries}
        {isLoading && (
          <div className="chat-loading" role="status">
            <LoaderCircle className="loading-icon" size={20} aria-hidden="true" />
            Searching sources…
          </div>
        )}
      </div>
    </div>
  );
}
