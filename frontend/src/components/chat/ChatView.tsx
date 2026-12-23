import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpenCheck,
  Check,
  Database,
  FileText,
  Loader2,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";

import { ApiClientError, policyApi } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/utils";
import type {
  ChatResponse,
  ChunkingStrategy,
  Citation,
  DocumentMetadata,
  RetrievalMode,
} from "@/types/api";

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  searchOnly?: boolean;
  confidence?: ChatResponse["confidence"];
  foundInDocuments?: boolean;
  latencyMs?: number | null;
  retrievalMode?: RetrievalMode;
  errorBanner?: string;
}

interface ChatViewProps {
  sessionId: string;
  messages: ChatMessageItem[];
  documents: DocumentMetadata[];
  selectedDocIds: string[];
  defaultStrategy: ChunkingStrategy;
  defaultRetrievalMode: RetrievalMode;
  defaultTopK: number;
  geminiConfigured: boolean;
  onToggleDoc: (documentId: string) => void;
  onMessagesChange: (updater: (prev: ChatMessageItem[]) => ChatMessageItem[]) => void;
  onClearConversation: () => Promise<void>;
  onOpenCitation: (citation: Citation) => void;
  onOpenDocuments: () => void;
}

const STARTER_QUESTIONS = [
  "What are the four high-level functions that compose the AI RMF Core?",
  "Under what conditions should development and deployment of an AI system cease?",
  "How are security and resilience distinguished, and what security concerns are listed?",
  "What civil penalties or monetary fines are imposed for non-compliance?",
];

export function ChatView({
  sessionId,
  messages,
  documents,
  selectedDocIds,
  defaultStrategy,
  defaultRetrievalMode,
  defaultTopK,
  geminiConfigured,
  onToggleDoc,
  onMessagesChange,
  onClearConversation,
  onOpenCitation,
  onOpenDocuments,
}: ChatViewProps) {
  const { notify } = useToast();
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [strategy, setStrategy] = useState<ChunkingStrategy>(defaultStrategy);
  const [retrievalMode, setRetrievalMode] = useState<RetrievalMode>(defaultRetrievalMode);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const indexedDocs = documents.filter((d) => d.status === "indexed");

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const submitQuestion = async (questionText: string) => {
    const trimmed = questionText.trim();
    if (!trimmed || sending) return;
    if (trimmed.length < 3) {
      notify({
        tone: "error",
        title: "Question too short",
        description: "Enter at least 3 characters to ask PolicyPilot.",
      });
      return;
    }

    const userMsg: ChatMessageItem = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    onMessagesChange((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);

    try {
      const request = {
        question: trimmed,
        session_id: sessionId,
        document_ids: selectedDocIds.length > 0 ? selectedDocIds : null,
        top_k: defaultTopK,
        chunking_strategy: strategy,
        retrieval_mode: retrievalMode,
      };
      let response;
      let generationIssue = "Connect Gemini in the backend environment to generate answers.";
      if (geminiConfigured) {
        try {
          response = await policyApi.chat(request);
        } catch (error) {
          if (!(error instanceof ApiClientError) ||
              !["LLM_GENERATION_ERROR", "GEMINI_API_KEY_MISSING", "LLM_EMPTY_RESPONSE", "LLM_INVALID_JSON", "LLM_QUOTA", "LLM_AUTH", "LLM_MODEL"].includes(error.code)) throw error;
          generationIssue = error.message;
        }
      }
      if (!response) {
        const { results } = await policyApi.searchSources(request);
        const citations = results.map(({ chunk, similarity_score }) => ({
          document_id: chunk.document_id, document_name: chunk.document_name,
          page_number: chunk.page_number, section: chunk.section_heading,
          paragraph_number: chunk.paragraph_number, chunk_id: chunk.chunk_id,
          source_text: chunk.original_text, paragraph: null, paragraph_index: null,
          relevance_score: similarity_score,
        }));
        const item: ChatMessageItem = {
          id: `sources-${Date.now()}`, role: "assistant", searchOnly: true, citations,
          content: citations.length
            ? `${generationIssue} Open a passage to check the original PDF.`
            : `${generationIssue} No matching passages were found in the selected documents.`,
        };
        onMessagesChange((prev) => [...prev, item]);
        return;
      }

      const assistantMsg: ChatMessageItem = {
        id: `assistant-${Date.now()}`,
        role: "assistant",
        content: response.answer,
        citations: response.citations,
        confidence: response.confidence,
        foundInDocuments: response.found_in_documents,
        latencyMs: response.latency_ms,
        retrievalMode: response.retrieval_mode,
      };
      onMessagesChange((prev) => [...prev, assistantMsg]);
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? `${err.code}: ${err.message}`
          : "Failed to reach PolicyPilot chat API.";
      onMessagesChange((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          content: "Unable to complete response due to a backend configuration or API error.",
          errorBanner: message,
          foundInDocuments: false,
          confidence: "none",
          citations: [],
        },
      ]);
      notify({
        tone: "error",
        title: "Chat request failed",
        description: message,
      });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex h-[calc(100vh-9.5rem)] flex-col overflow-hidden rounded-[22px] border border-white/95 bg-white/85 shadow-[0_8px_28px_-14px_rgba(15,23,42,0.1)] ring-1 ring-slate-200/60">
      {/* Top Scope & Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/70 bg-white/75 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-slate-600">Scope:</span>
          {indexedDocs.length === 0 ? (
            <button
              type="button"
              onClick={onOpenDocuments}
              className="inline-flex items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100/80"
            >
              <Database className="h-3 w-3" />
              No indexed PDFs — Index or Upload one
            </button>
          ) : (
            indexedDocs.map((doc) => {
              const active =
                selectedDocIds.length === 0 ||
                selectedDocIds.includes(doc.document_id);
              return (
                <button
                  key={doc.document_id}
                  type="button"
                  onClick={() => onToggleDoc(doc.document_id)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition",
                    active
                      ? "border-indigo-200 bg-indigo-50 text-indigo-800"
                      : "border-slate-200 bg-white text-slate-500 hover:text-slate-800"
                  )}
                >
                  {selectedDocIds.includes(doc.document_id) && (
                    <Check className="h-3 w-3 text-indigo-700" />
                  )}
                  <FileText className="h-3 w-3" />
                  <span className="max-w-[160px] truncate">{doc.document_name}</span>
                </button>
              );
            })
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={retrievalMode}
            onChange={(e) => setRetrievalMode(e.target.value as RetrievalMode)}
            className="h-8 rounded-md border border-slate-200 bg-white px-2 text-xs font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-600"
            aria-label="Retrieval mode"
          >
            <option value="hybrid">Hybrid (BM25 + Vector)</option>
            <option value="semantic">Semantic Vector</option>
            <option value="filtered_semantic">Filtered Semantic</option>
          </select>

          <select
            value={strategy}
            onChange={(e) => setStrategy(e.target.value as ChunkingStrategy)}
            className="h-8 rounded-md border border-slate-200 bg-white px-2 text-xs font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-600"
            aria-label="Chunking strategy"
          >
            <option value="section_aware">Section-Aware</option>
            <option value="sentence_window">Sentence-Window</option>
            <option value="fixed_size">Fixed-Size</option>
          </select>

          {messages.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => void onClearConversation()}
              className="h-8 text-xs text-slate-600 hover:text-rose-600"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear
            </Button>
          )}
        </div>
      </div>

      {/* Gemini Key Banner if unconfigured */}
      {!geminiConfigured && (
        <div className="flex items-center justify-between gap-3 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-700" />
            <span>
              Source search is available. Connect Gemini to generate answers.
            </span>
          </div>
        </div>
      )}

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        {messages.length === 0 ? (
          <div className="mx-auto flex max-w-2xl flex-col items-center py-10 text-center">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-indigo-700">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <h2 className="mt-4 text-lg font-semibold text-slate-900">
              Ask grounded questions across your policies
            </h2>
            <p className="mt-1.5 max-w-md text-sm text-slate-500">
              Every answer cites exact page numbers, sections, and paragraphs.
              Click any citation below an answer to open and highlight it in the
              PDF viewer.
            </p>

            <div className="mt-6 grid w-full gap-2.5 text-left sm:grid-cols-2">
              {STARTER_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => void submitQuestion(q)}
                  className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs leading-relaxed text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50/40 hover:text-slate-900"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-6">
            {messages.map((msg) =>
              msg.role === "user" ? (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[85%] rounded-xl bg-slate-900 px-4 py-2.5 text-sm leading-relaxed text-white">
                    {msg.content}
                  </div>
                </div>
              ) : (
                <div key={msg.id} className="space-y-3">
                  {/* Answer Card */}
                  <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 text-xs font-medium text-indigo-700">
                        <Sparkles className="h-3.5 w-3.5" />
                        <span>PolicyPilot Answer</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        {msg.confidence && msg.confidence !== "none" && (
                          <Badge variant="outline" className="text-[11px] capitalize">
                            {msg.confidence} confidence
                          </Badge>
                        )}
                        {msg.foundInDocuments === false && !msg.errorBanner && (
                          <Badge variant="warning" className="text-[11px]">
                            Not in documents
                          </Badge>
                        )}
                        {typeof msg.latencyMs === "number" && (
                          <span className="font-mono text-[11px] text-slate-400">
                            {Math.round(msg.latencyMs)} ms
                          </span>
                        )}
                      </div>
                    </div>

                    {msg.errorBanner ? (
                      <div className="rounded-lg border border-rose-200 bg-rose-50/80 p-3 text-xs text-rose-900">
                        {msg.errorBanner}
                      </div>
                    ) : (
                      <p className="whitespace-pre-line text-sm leading-relaxed text-slate-800">
                        {msg.content}
                      </p>
                    )}
                  </div>

                  {/* Distinct Clickable Citations Section */}
                  {msg.citations && msg.citations.length > 0 && (
                    <div className="bento-sky rounded-[20px] border border-white/95 p-3.5 ring-1 ring-slate-200/70">
                      <div className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                        <BookOpenCheck className="h-3.5 w-3.5 text-indigo-700" />
                        {msg.searchOnly ? "Source search" : "Verified Source Citations"} ({msg.citations.length}) · Click
                        to inspect PDF page
                      </div>

                      <div className="grid gap-2 sm:grid-cols-2">
                        {msg.citations.map((cit, idx) => (
                          <button
                            key={`${cit.chunk_id}-${idx}`}
                            type="button"
                            onClick={() => onOpenCitation(cit)}
                            className="group flex flex-col justify-between rounded-2xl border border-slate-200/80 bg-white/95 p-3 text-left transition hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-sm"
                          >
                            <div>
                              <div className="flex flex-wrap items-center justify-between gap-1.5">
                                <span className="truncate text-xs font-semibold text-slate-900 group-hover:text-indigo-700">
                                  {cit.document_name}
                                </span>
                                <span className="rounded-full bg-slate-800 px-2 py-0.5 font-mono text-[10px] font-medium text-white">
                                  Page {cit.page_number} · Para {cit.paragraph_number}
                                </span>
                              </div>
                              <p className="mt-1 truncate text-[11px] font-medium text-slate-600">
                                {cit.section}
                              </p>
                              <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-slate-500">
                                &ldquo;{cit.source_text}&rdquo;
                              </p>
                            </div>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )
            )}

            {sending && (
              <div className="flex items-center gap-2.5 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
                <Loader2 className="h-4 w-4 animate-spin text-indigo-700" />
                Retrieving passages &amp; validating grounded citations...
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Composer */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submitQuestion(input);
        }}
        className="border-t border-slate-200 bg-white p-3.5 sm:px-6"
      >
        <div className="mx-auto flex max-w-3xl items-end gap-2">
          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void submitQuestion(input);
              }
            }}
            placeholder="Ask a policy question or follow-up (Enter to send, Shift+Enter for new line)..."
            className="max-h-36 min-h-[42px] flex-1 resize-none rounded-lg border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            aria-label="Policy question input"
          />
          <Button
            type="submit"
            disabled={sending || !input.trim()}
            className="h-[42px] px-5"
          >
            {sending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
            <span className="hidden sm:inline">Send</span>
          </Button>
        </div>
      </form>
    </div>
  );
}
