// ============================================================
// API Types (mirror backend Pydantic models)
// ============================================================

export interface SourceInfo {
  title: string;
  source_file: string;
  context_header: string;
  relevance: string;
  source_type: string;
  document: string;
  score: number;
  chunk_id: string;
  statute_numbers: string;
  case_citations: string;
  start_page?: number;
  end_page?: number;
  // Set on a provision the query cites by number.
  citation?: string;
  publisher_url?: string;
}

export interface PassageCitation {
  chunk_id: string;
  quote: string;
}

export interface AnswerParagraph {
  text: string;
  citations: PassageCitation[];
}

export type EvidenceStatus = "supported" | "partial" | "insufficient";

export interface ResponseFlags {
  LOW_CONFIDENCE: boolean;
  OUTDATED_POSSIBLE: boolean;
  JURISDICTION_NOTE: boolean;
  USE_OF_FORCE_CAUTION: boolean;
}

export interface ChatRequest {
  query: string;
  session_id?: string;
}

// A provision an exact citation resolved to; its text is the answer.
export interface ProvisionInfo {
  citation: string;
  provision_id: string;
  heading: string;
  jurisdiction: string;
  as_of: string;
  publisher_url?: string | null;
}

export interface ChatResponse {
  answer: string;
  sources: SourceInfo[];
  answer_paragraphs?: AnswerParagraph[];
  evidence_status?: EvidenceStatus | null;
  confidence_score: number;
  flags: ResponseFlags;
  disclaimer: string;
  provision?: ProvisionInfo | null;
}

export interface SearchRequest {
  query: string;
  n_results: number;
}

export interface SearchResult {
  id: string;
  document: string;
  metadata: Record<string, unknown>;
  score: number;
}

export interface SearchResponse {
  results: SearchResult[];
  enhanced_query: Record<string, unknown>;
}

// ============================================================
// Application Types
// ============================================================

export type MessageRole = "user" | "assistant";

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  timestamp: number;
  failed?: boolean;
  sources?: SourceInfo[];
  answer_paragraphs?: AnswerParagraph[];
  evidence_status?: EvidenceStatus | null;
  confidence_score?: number;
  flags?: ResponseFlags;
  disclaimer?: string;
  provision?: ProvisionInfo | null;
}

export interface Conversation {
  id: string;
  title: string;
  pinned?: boolean;
  titleEdited?: boolean;
  messages: Message[];
  session_id: string;
  created_at: number;
  updated_at: number;
}

export interface QuickAction {
  id: string;
  label: string;
  query: string;
  icon: string;
  description: string;
}
