import { authHeaders } from "@/auth";
import type {
  ApiErrorEnvelope,
  ChatRequest,
  ChatResponse,
  ChatSessionSummary,
  ChunkingBenchmarkPayload,
  ChunkingStrategy,
  DocumentChunk,
  DocumentDeleteResponse,
  DocumentListResponse,
  DocumentStatusResponse,
  DocumentUploadResponse,
  EvaluationResultsResponse,
  EvaluationSummaryResponse,
  HealthResponse,
  RetrievalComparisonPayload,
} from "@/types/api";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? "http://localhost:8000" : "")
).replace(/\/$/, "");

// Prefer /api prefix matching Task 6 endpoints while supporting /api/v1 fallback
const API_PREFIX = import.meta.env.VITE_API_PREFIX || "/api";

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${API_PREFIX}${path}`;
  const response = await fetch(url, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
      ...authHeaders(),
    },
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "HTTP_ERROR";
    try {
      const payload = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (payload.error?.message) {
        message = payload.error.message;
        code = payload.error.code || code;
      }
    } catch {
      // Preserve status fallback when body is not JSON.
    }
    throw new ApiClientError(message, response.status, code);
  }

  return (await response.json()) as T;
}

export const policyApi = {
  baseUrl: API_BASE_URL,
  apiPrefix: API_PREFIX,

  account: () => requestJson<{ user_id: string | null }>("/account"),
  pdf: async (id: string, signal: AbortSignal) => {
    const response = await fetch(policyApi.getDocumentFileUrl(id), {
      headers: authHeaders(), signal, cache: "no-store",
    });
    if (!response.ok) throw new Error("Unable to open this document.");
    return response.blob();
  },
  getHealth: (): Promise<HealthResponse> => requestJson<HealthResponse>("/health"),

  listDocuments: (): Promise<DocumentListResponse> =>
    requestJson<DocumentListResponse>("/documents"),

  getDocumentStatus: (documentId: string): Promise<DocumentStatusResponse> =>
    requestJson<DocumentStatusResponse>(`/documents/${encodeURIComponent(documentId)}/status`),

  getDocumentChunks: (documentId: string): Promise<DocumentChunk[]> =>
    requestJson<DocumentChunk[]>(`/documents/${encodeURIComponent(documentId)}/chunks`),

  getDocumentFileUrl: (documentId: string): string =>
    `${API_BASE_URL}${API_PREFIX}/documents/${encodeURIComponent(documentId)}/file`,

  indexReferenceDocument: (
    documentId: string,
    strategy: ChunkingStrategy = "section_aware"
  ): Promise<DocumentUploadResponse> =>
    requestJson<DocumentUploadResponse>(
      `/documents/${encodeURIComponent(documentId)}/index?strategy=${encodeURIComponent(strategy)}`,
      { method: "POST" }
    ),

  uploadDocumentWithProgress: (
    file: File,
    strategy: ChunkingStrategy,
    onProgress: (percent: number) => void
  ): Promise<DocumentUploadResponse> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const url = `${API_BASE_URL}${API_PREFIX}/documents/upload`;
      xhr.open("POST", url);
      for (const [name, value] of Object.entries(authHeaders())) xhr.setRequestHeader(name, value);

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };

      xhr.onload = () => {
        try {
          const parsed = JSON.parse(xhr.responseText || "{}");
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(parsed as DocumentUploadResponse);
          } else {
            const errPayload = parsed as Partial<ApiErrorEnvelope>;
            reject(
              new ApiClientError(
                errPayload.error?.message || `Upload failed (${xhr.status})`,
                xhr.status,
                errPayload.error?.code || "UPLOAD_ERROR"
              )
            );
          }
        } catch {
          reject(
            new ApiClientError(
              `Upload failed with status ${xhr.status}`,
              xhr.status,
              "UPLOAD_ERROR"
            )
          );
        }
      };

      xhr.onerror = () => {
        reject(
          new ApiClientError(
            "Network error while uploading PDF to PolicyPilot API.",
            0,
            "NETWORK_ERROR"
          )
        );
      };

      const formData = new FormData();
      formData.append("file", file);
      formData.append("strategy", strategy);
      xhr.send(formData);
    }),

  deleteDocument: (documentId: string): Promise<DocumentDeleteResponse> =>
    requestJson<DocumentDeleteResponse>(
      `/documents/${encodeURIComponent(documentId)}`,
      { method: "DELETE" }
    ),

  searchSources: (payload: ChatRequest) => {
    const { question, ...filters } = payload;
    return requestJson<{ results: { chunk: DocumentChunk; similarity_score: number }[] }>(
      "/documents/retrieve",
      { method: "POST", body: JSON.stringify({ ...filters, query: question }) }
    );
  },

  chat: (payload: ChatRequest): Promise<ChatResponse> =>
    requestJson<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listChatSessions: (): Promise<ChatSessionSummary[]> =>
    requestJson<ChatSessionSummary[]>("/chat/sessions"),

  clearChatSession: (
    sessionId: string,
    documentIds?: string[]
  ): Promise<{ cleared: boolean; session_id: string }> => {
    const params = new URLSearchParams();
    for (const id of documentIds ?? []) {
      params.append("document_ids", id);
    }
    const qs = params.toString();
    return requestJson(`/chat/sessions/${encodeURIComponent(sessionId)}${qs ? `?${qs}` : ""}`, {
      method: "DELETE",
    });
  },

  getEvaluationDataset: (): Promise<EvaluationSummaryResponse> =>
    requestJson<EvaluationSummaryResponse>("/evaluation/dataset"),

  getEvaluationResults: (): Promise<EvaluationResultsResponse> =>
    requestJson<EvaluationResultsResponse>("/evaluation/results"),

  runChunkingBenchmark: (topK = 5): Promise<ChunkingBenchmarkPayload> =>
    requestJson<ChunkingBenchmarkPayload>(`/evaluation/run-chunking?top_k=${topK}`, {
      method: "POST",
    }),

  runRetrievalComparison: (
    strategy: ChunkingStrategy = "section_aware",
    topK = 5
  ): Promise<RetrievalComparisonPayload> =>
    requestJson<RetrievalComparisonPayload>(
      `/evaluation/run-retrieval?strategy=${encodeURIComponent(strategy)}&top_k=${topK}`,
      { method: "POST" }
    ),
};
