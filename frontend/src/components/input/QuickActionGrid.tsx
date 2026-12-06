"use client";

import { useState } from "react";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import { QUICK_ACTIONS } from "@/lib/constants";

const INITIAL_TOPICS = 3;

export function QuickActionGrid({ onAction }: { onAction: (query: string) => void }) {
  const [showAll, setShowAll] = useState(false);
  const topics = showAll ? QUICK_ACTIONS : QUICK_ACTIONS.slice(0, INITIAL_TOPICS);

  return (
    <section className="quick-actions field-mode-hide" aria-label="Suggested questions">
      <div className="suggestion-list" id="topic-options">
        {topics.map(({ id, label, query }) => (
          <button type="button" className="suggestion" key={id} onClick={() => onAction(query)}>
            <ArrowUpRight size={14} aria-hidden="true" />
            <span>{label}</span>
          </button>
        ))}
      </div>
      <button
        type="button"
        className="topic-disclosure"
        aria-expanded={showAll}
        aria-controls="topic-options"
        onClick={() => setShowAll((open) => !open)}
      >
        {showAll ? "Fewer suggestions" : "More suggestions"}
        <ChevronDown size={14} aria-hidden="true" />
      </button>
    </section>
  );
}
