export type AssistantStatus = "ok" | "no_evidence" | "unsupported" | "unavailable";

export interface AssistantCitation {
  n: number | "caso";
  source_code: string;
  title: string;
  section?: string | null;
  fragment?: string | null;
  url?: string | null;
  official: boolean;
  label?: string | null;
  official_sources?: { source_code: string; title: string; url: string | null }[];
  chunk_id?: number;
  sources?: string[];
}

export interface AssistantSource {
  origin: "consulta_territorial" | "corpus_normativo";
  codes: string[];
  name: string;
  url: string | null;
  source_version_id: number | null;
  display_code?: string | null;
  version?: string | null;
}

export interface AssistantResponse {
  status: AssistantStatus;
  answer: string;
  citations: AssistantCitation[];
  sources: AssistantSource[];
  warnings: string[];
  model: string | null;
  query_run_id: string | null;
  parent_query_run_id: string;
  retry_after_seconds?: number;
  trace: { persistence_status: string; latency_ms: number };
  request_id: string;
  generated_at: string;
}

export interface BackendErrorBody {
  error: {
    code: string;
    message: string;
    request_id: string;
    details?: Record<string, unknown>;
  };
}