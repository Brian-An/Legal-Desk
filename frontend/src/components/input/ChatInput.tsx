"use client";

import { useRef, useState } from "react";
import { ArrowUp, LoaderCircle } from "lucide-react";

interface ChatInputProps {
  onSend: (query: string) => void;
  isLoading: boolean;
}

export function ChatInput({ onSend, isLoading }: ChatInputProps) {
  const [value, setValue] = useState("");
  const formRef = useRef<HTMLFormElement>(null);

  return (
    <div className="composer">
      <form
        ref={formRef}
        onSubmit={(event) => {
          event.preventDefault();
          const question = value.trim();
          if (!question || isLoading) return;
          onSend(question);
          setValue("");
        }}
      >
        <textarea
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              formRef.current?.requestSubmit();
            }
          }}
          aria-label="Question"
          placeholder="Ask a research question"
          rows={1}
          maxLength={2000}
        />
        <button
          type="submit"
          className="send-button"
          disabled={!value.trim() || isLoading}
          aria-label="Send question"
        >
          {isLoading ? <LoaderCircle size={20} className="loading-icon" aria-hidden="true" /> : <ArrowUp size={21} aria-hidden="true" />}
        </button>
      </form>
    </div>
  );
}
