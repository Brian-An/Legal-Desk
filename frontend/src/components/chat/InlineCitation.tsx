"use client";

import type { SourceInfo } from "@/lib/types";
import { getSourceTitle } from "@/lib/sourceTypes";
import { useUIStore } from "@/store/uiStore";

interface InlineCitationProps {
  number: number;
  source: SourceInfo;
  quote: string;
  query?: string;
}

export function InlineCitation({ number, source, quote, query }: InlineCitationProps) {
  const openSourcePanel = useUIStore((state) => state.openSourcePanel);
  const isOpen = useUIStore((state) => state.activeSource === source && state.activeQuote === quote);
  const label = [getSourceTitle(source), source.context_header].filter(Boolean).join(", ");

  return (
    <button
      type="button"
      className="inline-citation"
      aria-label={`Source ${number}: ${label}`}
      aria-expanded={isOpen}
      onClick={() => openSourcePanel(source, query, quote)}
    >
      {number}
    </button>
  );
}
