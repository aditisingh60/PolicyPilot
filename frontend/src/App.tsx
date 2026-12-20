import { useCallback, useEffect, useState } from "react";
import { Menu, RefreshCw, ShieldCheck } from "lucide-react";

import { auth } from "./auth";
import { policyApi } from "@/api/client";
import { ChatHistoryView } from "@/components/chat/ChatHistoryView";
import { ChatView, type ChatMessageItem } from "@/components/chat/ChatView";
import { OverviewView } from "@/components/dashboard/OverviewView";
import { DocumentsView } from "@/components/documents/DocumentsView";
import { EvaluationView } from "@/components/evaluation/EvaluationView";
import { LandingPage } from "@/components/landing/LandingPage";
import { Sidebar, type AppSection } from "@/components/layout/Sidebar";
import {
  PdfCitationModal,
  type PdfViewerTarget,
} from "@/components/pdf/PdfCitationModal";
import { SettingsView } from "@/components/settings/SettingsView";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import type {
  ChatSessionSummary,
  ChunkingStrategy,
  Citation,
  DocumentMetadata,
  DocumentUploadResponse,
  EvaluationResultsResponse,
  EvaluationSummaryResponse,
  HealthResponse,
  RetrievalMode,
} from "@/types/api";

function newSessionId(): string {
  return `sess-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

export function App() {
  const { notify } = useToast();

  // Top-level mode: Landing page vs Application Dashboard
  const [viewMode, setViewMode] = useState<"landing" | "app">(auth ? "app" : "landing");
  const [activeSection, setActiveSection] = useState<AppSection>("overview");
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  // Live backend state
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentMetadata[]>([]);
  const [evaluationDataset, setEvaluationDataset] =
    useState<EvaluationSummaryResponse | null>(null);
  const [evaluationResults, setEvaluationResults] =
    useState<EvaluationResultsResponse | null>(null);
  const [chatSessions, setChatSessions] = useState<ChatSessionSummary[]>([]);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [loadingSessions, setLoadingSessions] = useState(false);

  // Workspace preferences & active scope
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [defaultStrategy, setDefaultStrategy] =
    useState<ChunkingStrategy>("section_aware");
  const [defaultRetrievalMode, setDefaultRetrievalMode] =
    useState<RetrievalMode>("hybrid");
  const [defaultTopK, setDefaultTopK] = useState<number>(5);

  // Active Chat session
  const [sessionId, setSessionId] = useState<string>(newSessionId);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);

  // PDF Citation Modal
  const [pdfTarget, setPdfTarget] = useState<PdfViewerTarget | null>(null);

  const refreshDocuments = useCallback(async () => {
    const docsRes = await policyApi.listDocuments();
    setDocuments(docsRes.documents);
    setSelectedDocIds((prev) =>
      prev.filter((id) =>
        docsRes.documents.some(
          (doc) => doc.document_id === id && doc.status === "indexed"
        )
      )
    );
  }, []);

  const refreshEvaluationResults = useCallback(async () => {
    const res = await policyApi.getEvaluationResults();
    setEvaluationResults(res);
  }, []);

  const refreshSessions = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const list = await policyApi.listChatSessions();
      setChatSessions(list);
    } catch {
      // Sessions endpoint failure is non-fatal
    } finally {
      setLoadingSessions(false);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    setLoadingInitial(true);
    try {
      const [healthRes, docsRes, datasetRes, resultsRes, sessionsRes] =
        await Promise.all([
          policyApi.getHealth(),
          policyApi.listDocuments(),
          policyApi.getEvaluationDataset(),
          policyApi.getEvaluationResults(),
          policyApi.listChatSessions(),
        ]);
      setHealth(healthRes);
      setDocuments(docsRes.documents);
      setEvaluationDataset(datasetRes);
      setEvaluationResults(resultsRes);
      setChatSessions(sessionsRes);
    } catch (err) {
      notify({
        tone: "error",
        title: "Backend connection error",
        description:
          err instanceof Error
            ? err.message
            : "Could not reach PolicyPilot FastAPI backend.",
      });
    } finally {
      setLoadingInitial(false);
    }
  }, [notify]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const handleToggleDoc = (documentId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(documentId)
        ? prev.filter((id) => id !== documentId)
        : [...prev, documentId]
    );
  };

  const handleSelectAllIndexed = () => {
    const ids = documents
      .filter((d) => d.status === "indexed")
      .map((d) => d.document_id);
    setSelectedDocIds(ids);
  };

  const handleUploaded = (res: DocumentUploadResponse) => {
    void refreshDocuments();
    setSelectedDocIds((prev) =>
      prev.includes(res.document.document_id)
        ? prev
        : [...prev, res.document.document_id]
    );
  };

  const handleNewChat = () => {
    setSessionId(newSessionId());
    setMessages([]);
    setViewMode("app");
    setActiveSection("chat");
  };

  const handleClearConversation = async () => {
    try {
      await policyApi.clearChatSession(
        sessionId,
        selectedDocIds.length > 0 ? selectedDocIds : undefined
      );
      setMessages([]);
      setSessionId(newSessionId());
      await refreshSessions();
      notify({
        tone: "info",
        title: "Conversation cleared",
        description: "Started a fresh document-scoped chat session.",
      });
    } catch {
      setMessages([]);
    }
  };

  const handleResumeSession = (sess: ChatSessionSummary) => {
    setSessionId(sess.session_id);
    setSelectedDocIds(sess.document_ids);
    setMessages(
      sess.turns.map((turn, idx) => ({
        id: `${sess.session_id}-${idx}`,
        role: turn.role,
        content: turn.content,
        citations: turn.citations,
        searchOnly: turn.search_only,
      }))
    );
    setViewMode("app");
    setActiveSection("chat");
  };

  const handleDeleteSession = async (sess: ChatSessionSummary) => {
    try {
      await policyApi.clearChatSession(
        sess.session_id,
        sess.document_ids.length > 0 ? sess.document_ids : undefined
      );
      await refreshSessions();
      notify({
        tone: "info",
        title: "Session removed",
        description: `Deleted chat session ${sess.session_id}.`,
      });
    } catch (err) {
      notify({
        tone: "error",
        title: "Failed to delete session",
        description: err instanceof Error ? err.message : "Unknown error",
      });
    }
  };

  const handleOpenCitation = (citation: Citation) => {
    setPdfTarget({
      documentId: citation.document_id ?? "",
      documentName: citation.document_name,
      initialPage: citation.page_number || 1,
      citation,
    });
  };

  const handlePreviewPdf = (doc: DocumentMetadata) => {
    setPdfTarget({
      documentId: doc.document_id,
      documentName: doc.document_name,
      initialPage: 1,
    });
  };

  if (viewMode === "landing") {
    return (
      <LandingPage
        apiConnected={health?.status === "ok"}
        onStartAsking={() => {
          setViewMode("app");
          setActiveSection("chat");
        }}
        onOpenEvaluation={() => {
          setViewMode("app");
          setActiveSection("evaluation");
        }}
      />
    );
  }

  return (
    <div className="min-h-screen bg-pastel-ambient p-2 sm:p-4 lg:p-6 text-slate-900">
      <div className="frosted-shell mx-auto flex min-h-[calc(100vh-1rem)] max-w-[1440px] overflow-hidden rounded-[26px] sm:min-h-[calc(100vh-2rem)] lg:min-h-[calc(100vh-3rem)]">
        <Sidebar
          activeSection={activeSection}
          onSelectSection={(sec) => {
            setActiveSection(sec);
            if (sec === "history") void refreshSessions();
          }}
          onNewChat={handleNewChat}
          onGoLanding={() => setViewMode("landing")}
          health={health}
          selectedDocCount={selectedDocIds.length}
          mobileOpen={mobileSidebarOpen}
          onCloseMobile={() => setMobileSidebarOpen(false)}
        />

        <div className="flex min-w-0 flex-1 flex-col">
          {/* Top Utility Pill Bar */}
          <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200/60 bg-white/75 px-4 py-3 backdrop-blur-md sm:px-6">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileSidebarOpen(true)}
                className="rounded-full p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
                aria-label="Open navigation"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="flex items-center gap-2 rounded-full border border-slate-200/80 bg-white/90 px-3.5 py-1 text-xs text-slate-500 shadow-2xs">
                <ShieldCheck className="h-3.5 w-3.5 text-slate-900 lg:hidden" />
                <span className="font-semibold capitalize text-slate-900">
                  {activeSection === "overview"
                    ? "Dashboard"
                    : activeSection === "evaluation"
                      ? "Evaluation Dashboard"
                      : activeSection}
                </span>
                <span className="text-slate-300">/</span>
                <span>
                  {documents.filter((d) => d.status === "indexed").length} indexed
                  PDF(s)
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {auth && <Button size="sm" variant="ghost" onClick={async () => {
                const result = await auth?.signOut({ scope: "local" });
                if (result?.error) notify({ tone: "error", title: "Sign out failed", description: "Check your connection and try again." });
              }}>Sign out</Button>}
              <Button
                variant="outline"
                size="sm"
                disabled={loadingInitial}
                onClick={() => void refreshAll()}
                className="h-8 text-xs text-slate-700"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${loadingInitial ? "animate-spin" : ""}`}
                />
                Sync
              </Button>
            </div>
          </header>

          {/* Active View */}
          <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">
          {activeSection === "overview" && (
            <OverviewView
              documents={documents}
              evaluationResults={evaluationResults}
              defaultStrategy={defaultStrategy}
              onUploaded={handleUploaded}
              onNewChat={handleNewChat}
              onOpenDocuments={() => setActiveSection("documents")}
              onOpenEvaluation={() => setActiveSection("evaluation")}
            />
          )}

          {activeSection === "documents" && (
            <DocumentsView
              documents={documents}
              selectedDocIds={selectedDocIds}
              defaultStrategy={defaultStrategy}
              onToggleDoc={handleToggleDoc}
              onSelectAllIndexed={handleSelectAllIndexed}
              onClearSelection={() => setSelectedDocIds([])}
              onDocumentsChanged={refreshDocuments}
              onUploaded={handleUploaded}
              onPreviewPdf={handlePreviewPdf}
              onAskSelected={() => setActiveSection("chat")}
            />
          )}

          {activeSection === "chat" && (
            <ChatView
              sessionId={sessionId}
              messages={messages}
              documents={documents}
              selectedDocIds={selectedDocIds}
              defaultStrategy={defaultStrategy}
              defaultRetrievalMode={defaultRetrievalMode}
              defaultTopK={defaultTopK}
              geminiConfigured={Boolean(health?.gemini_configured)}
              onToggleDoc={handleToggleDoc}
              onMessagesChange={(updater) => {
                setMessages(updater);
                void refreshSessions();
              }}
              onClearConversation={handleClearConversation}
              onOpenCitation={handleOpenCitation}
              onOpenDocuments={() => setActiveSection("documents")}
            />
          )}

          {activeSection === "history" && (
            <ChatHistoryView
              sessions={chatSessions}
              loading={loadingSessions}
              onRefresh={refreshSessions}
              onResumeSession={handleResumeSession}
              onDeleteSession={handleDeleteSession}
            />
          )}

          {activeSection === "evaluation" && (
            <EvaluationView
              dataset={evaluationDataset}
              results={evaluationResults}
              onRefreshResults={refreshEvaluationResults}
            />
          )}

          {activeSection === "settings" && (
            <SettingsView
              health={health}
              defaultStrategy={defaultStrategy}
              defaultRetrievalMode={defaultRetrievalMode}
              defaultTopK={defaultTopK}
              onChangeStrategy={setDefaultStrategy}
              onChangeRetrievalMode={setDefaultRetrievalMode}
              onChangeTopK={setDefaultTopK}
              onRefreshHealth={refreshAll}
            />
          )}
          </main>
        </div>

        {/* Interactive PDF.js Citation Modal */}
        <PdfCitationModal
          target={pdfTarget}
          documents={documents}
          onClose={() => setPdfTarget(null)}
        />
      </div>
    </div>
  );
}

export default App;
