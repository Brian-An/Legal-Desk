"use client";

import { ChevronRight } from "lucide-react";
import { useUIStore } from "@/store/uiStore";
import { getSourceTitle, getSourceType } from "@/lib/sourceTypes";
import type { SourceInfo } from "@/lib/types";

export function CitationCard({ source, query, number }: { source: SourceInfo; query?: string; number?: number }) {
  const openSourcePanel = useUIStore((s) => s.openSourcePanel);
  const isOpen = useUIStore((s) => s.activeSource === source && !s.activeQuote);
  const { icon: Icon, label } = getSourceType(source.source_type);
  const detail = source.citation || source.context_header || source.statute_numbers || source.case_citations;

  return (
    <button type="button" className="source-card" aria-expanded={isOpen} onClick={() => openSourcePanel(source, query)}>
      <span className="source-card-icon" aria-hidden="true">{number ?? <Icon size={16} />}</span>
      <span className="source-card-content">
        <span className="source-card-type">{label}</span>
        <span className="source-card-title">{getSourceTitle(source)}</span>
        {detail && <span className="source-card-detail">{detail}</span>}
      </span>
      <ChevronRight size={18} aria-hidden="true" className="source-card-chevron" />
    </button>
  );
}
