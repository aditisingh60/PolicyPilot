export type ModuleReadinessStatus = "ready" | "stage_2_scaffolded" | "misconfigured";

export type ChunkingStrategy = "fixed_size" | "sentence_window" | "section_aware";
export type RetrievalMode = "semantic" | "filtered_semantic" | "hybrid";
export type ConfidenceLevel = "high" | "medium" | "low" | "none";

export interface ModuleStatus {
  name: string;
  status: ModuleReadinessStatus;
  description: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  app_name: string;
  version: string;
  environment: string;
  stage: string;
  timestamp: string;
  gemini_configured: boolean;
  evaluation_dataset_loaded: boolean;
  evaluation_question_count: number;
  modules: ModuleStatus[];
}

export interface DocumentMetadata {
  document_id: string;
  document_name: string;
  filename: string;
  title: string | null;
  source_url: string | null;
  total_pages: number | null;
  page_count: number | null;
  file_size_bytes: number;
  status: "reference" | "uploaded" | "processing" | "indexed" | "ocr_required" | "failed";
  chunk_count: number;
  chunking_strategy: ChunkingStrategy | null;
  uploaded_at: string | null;
}

export interface DocumentListResponse {
  documents: DocumentMetadata[];
  total: number;
}

export interface DocumentUploadResponse {
  document: DocumentMetadata;
  chunk_count: number;
  empty_pages: number[];
  message: string;
}

export interface DocumentStatusResponse {
  document_id: string;
  document_name: string;
  status: string;
  total_pages: number | null;
  chunk_count: number;
  vectors_in_store: number;
  chunking_strategy: ChunkingStrategy | null;
  uploaded_at: string | null;
}

export interface DocumentDeleteResponse {
  document_id: string;
  deleted_vectors: number;
  deleted_file: boolean;
  message: string;
}

export interface DocumentChunk {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_number: number;
  section_heading: string;
  paragraph_number: number;
  chunking_strategy: ChunkingStrategy;
  original_text: string;
  text: string;
  token_estimate: number;
}

export interface Citation {
  document_id: string | null;
  document_name: string;
  page_number: number;
  section: string;
  paragraph_number: number;
  chunk_id: string;
  source_text: string;
  paragraph: string | null;
  paragraph_index: number | null;
  relevance_score: number | null;
}

export interface ChatRequest {
  question: string;
  session_id?: string | null;
  document_ids?: string[] | null;
  top_k: number;
  chunking_strategy: ChunkingStrategy;
  retrieval_mode: RetrievalMode;
  section_filter?: string | null;
  page_numbers?: number[] | null;
}

export interface ChatResponse {
  answer: string;
  citations: Citation[];
  confidence: ConfidenceLevel;
  found_in_documents: boolean;
  session_id: string;
  question: string;
  retrieval_mode: RetrievalMode;
  chunking_strategy: ChunkingStrategy;
  model: string;
  latency_ms: number | null;
}

export interface StoredTurn {
  citations?: Citation[];
  search_only?: boolean;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
}

export interface ChatSessionSummary {
  session_id: string;
  document_ids: string[];
  turn_count: number;
  title: string;
  updated_at: string | null;
  turns: StoredTurn[];
}

export type QuestionType =
  | "direct_factual"
  | "multi_paragraph"
  | "conditional_exception"
  | "numerical"
  | "unanswerable";

export interface EvaluationQuestion {
  question_id: string;
  question: string;
  expected_answer: string;
  expected_source_page: number | null;
  expected_section: string;
  relevant_source_paragraph: string;
  question_type: QuestionType;
}

export interface EvaluationSummaryResponse {
  dataset_name: string;
  document_title: string;
  document_filename: string;
  source_url: string;
  total_pages: number;
  total_questions: number;
  breakdown_by_type: Record<string, number>;
  questions: EvaluationQuestion[];
}

export interface StrategyBenchmarkRow {
  chunking_strategy: ChunkingStrategy;
  recall_at_3: number;
  recall_at_5: number;
  mrr: number;
  avg_chunks_retrieved: number;
  chunk_count_per_document: number;
  avg_chunk_size_tokens: number;
  avg_chunk_size_chars: number;
  answerable_questions_evaluated: number;
  total_questions: number;
  hits_at_3: number;
  hits_at_5: number;
}

export interface RetrievalModeBenchmarkRow {
  retrieval_mode: RetrievalMode;
  chunking_strategy: ChunkingStrategy;
  recall_at_3: number;
  recall_at_5: number;
  mrr: number;
  hits_at_3: number;
  hits_at_5: number;
  answerable_questions_evaluated: number;
}

export interface ChunkingBenchmarkPayload {
  benchmark_name: string;
  generated_at_utc: string;
  document_filename: string;
  document_title: string;
  total_pages: number;
  embedding_model: string;
  top_k: number;
  total_questions: number;
  answerable_questions: number;
  unanswerable_questions: number;
  strategies: StrategyBenchmarkRow[];
}

export interface RetrievalComparisonPayload {
  benchmark_name: string;
  generated_at_utc: string;
  document_filename: string;
  chunking_strategy: ChunkingStrategy;
  total_chunks: number;
  top_k: number;
  modes: RetrievalModeBenchmarkRow[];
}

export interface EvaluationHistoryEntry {
  run_type: "chunking_benchmark" | "retrieval_comparison";
  generated_at_utc: string;
  document_filename: string;
  total_questions: number;
  summary: Array<StrategyBenchmarkRow | RetrievalModeBenchmarkRow>;
}

export interface EvaluationResultsResponse {
  chunking_benchmark: ChunkingBenchmarkPayload | null;
  retrieval_comparison: RetrievalComparisonPayload | null;
  history: EvaluationHistoryEntry[];
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}
