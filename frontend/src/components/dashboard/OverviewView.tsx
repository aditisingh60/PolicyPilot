import {
  ArrowRight,
  BookOpen,
  Database,
  FileText,
  Layers,
  MessageSquarePlus,
} from "lucide-react";

import { formatBytes } from "@/components/documents/DocumentsView";
import { PdfUploadCard } from "@/components/documents/PdfUploadCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type {
  ChunkingStrategy,
  DocumentMetadata,
  DocumentUploadResponse,
  EvaluationResultsResponse,
} from "@/types/api";

interface OverviewViewProps {
  documents: DocumentMetadata[];
  evaluationResults: EvaluationResultsResponse | null;
  defaultStrategy: ChunkingStrategy;
  onUploaded: (result: DocumentUploadResponse) => void;
  onNewChat: () => void;
  onOpenDocuments: () => void;
  onOpenEvaluation: () => void;
}

export function OverviewView({
  documents,
  evaluationResults,
  defaultStrategy,
  onUploaded,
  onNewChat,
  onOpenDocuments,
  onOpenEvaluation,
}: OverviewViewProps) {
  const indexedDocs = documents.filter((d) => d.status === "indexed");
  const totalPagesIndexed = indexedDocs.reduce(
    (sum, doc) => sum + (doc.total_pages ?? 0),
    0
  );
  const totalChunksGenerated = indexedDocs.reduce(
    (sum, doc) => sum + doc.chunk_count,
    0
  );

  const recentDocs = documents.slice(0, 5);

  return (
    <div className="space-y-6">
      {/* Welcome Banner */}
      <div className="bento-lavender flex flex-col justify-between gap-4 rounded-[22px] border border-white/95 p-6 shadow-[0_8px_24px_-14px_rgba(15,23,42,0.1)] ring-1 ring-slate-200/60 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-950">
            Welcome to PolicyPilot
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Upload policy PDFs, monitor indexing status, and ask grounded
            questions with verifiable page and paragraph citations.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Button onClick={onNewChat}>
            <MessageSquarePlus className="h-4 w-4" />
            Ask Questions
          </Button>
          <Button variant="outline" onClick={onOpenEvaluation}>
            Evaluation Metrics
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      {/* Pastel Bento KPI Metrics */}
      <div className="frosted-inner-well rounded-[24px] p-3.5">
        <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
          <Card className="bento-mint shadow-none">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardDescription className="text-xs font-medium text-slate-600">
                Total Documents
              </CardDescription>
              <div className="flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200/70 bg-white shadow-2xs">
                <FileText className="h-4 w-4 text-emerald-600" />
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold tabular-nums text-slate-950">
                {documents.length}
              </p>
              <div className="mt-2 flex items-center justify-between">
                <span className="text-xs text-slate-600">
                  {indexedDocs.length} indexed
                </span>
                <span className="rounded-full bg-slate-700/85 px-2.5 py-0.5 text-[10px] font-medium text-white">
                  Library
                </span>
              </div>
            </CardContent>
          </Card>

          <Card className="bento-sky shadow-none">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardDescription className="text-xs font-medium text-slate-600">
                Total Pages Indexed
              </CardDescription>
              <div className="flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200/70 bg-white shadow-2xs">
                <BookOpen className="h-4 w-4 text-sky-600" />
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold tabular-nums text-slate-950">
                {totalPagesIndexed}
              </p>
              <div className="mt-2 flex items-center justify-between">
                <span className="text-xs text-slate-600">Active PDFs</span>
                <span className="rounded-full bg-slate-700/85 px-2.5 py-0.5 text-[10px] font-medium text-white">
                  PyMuPDF
                </span>
              </div>
            </CardContent>
          </Card>

          <Card className="bento-peach shadow-none">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardDescription className="text-xs font-medium text-slate-600">
                Total Chunks Generated
              </CardDescription>
              <div className="flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200/70 bg-white shadow-2xs">
                <Layers className="h-4 w-4 text-amber-600" />
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold tabular-nums text-slate-950">
                {totalChunksGenerated}
              </p>
              <div className="mt-2 flex items-center justify-between">
                <span className="text-xs text-slate-600">Vector passages</span>
                <span className="rounded-full bg-slate-700/85 px-2.5 py-0.5 text-[10px] font-medium text-white">
                  ChromaDB
                </span>
              </div>
            </CardContent>
          </Card>

          <Card className="bento-aqua shadow-none">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardDescription className="text-xs font-medium text-slate-600">
                Hybrid Recall@5
              </CardDescription>
              <div className="flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200/70 bg-white shadow-2xs">
                <Database className="h-4 w-4 text-teal-700" />
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold tabular-nums text-slate-950">
                {evaluationResults?.retrieval_comparison
                  ? `${(
                      (evaluationResults.retrieval_comparison.modes.find(
                        (m) => m.retrieval_mode === "hybrid"
                      )?.recall_at_5 ?? 0) * 100
                    ).toFixed(1)}%`
                  : "—"}
              </p>
              <div className="mt-2 flex items-center justify-between">
                <span className="text-xs text-slate-600">20-Q benchmark</span>
                <span className="rounded-full bg-slate-700/85 px-2.5 py-0.5 text-[10px] font-medium text-white">
                  BM25 + RRF
                </span>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Upload + Recent Documents Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <PdfUploadCard
            defaultStrategy={defaultStrategy}
            onUploaded={onUploaded}
            compact
          />
        </div>

        <Card className="border-slate-200 bg-white shadow-none lg:col-span-6">
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <div>
              <CardTitle className="text-base font-semibold text-slate-900">
                Recently Uploaded &amp; Available Documents
              </CardTitle>
              <CardDescription className="text-xs">
                Live processing status from FastAPI registry
              </CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={onOpenDocuments}>
              Manage All
            </Button>
          </CardHeader>

          <CardContent className="space-y-2.5">
            {recentDocs.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/70 p-6 text-center text-xs text-slate-500">
                No documents registered yet. Upload a PDF to get started.
              </div>
            ) : (
              recentDocs.map((doc) => (
                <div
                  key={doc.document_id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-slate-200/90 px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">
                      {doc.document_name}
                    </p>
                    <p className="text-xs text-slate-500">
                      {formatBytes(doc.file_size_bytes)}
                      {doc.total_pages ? ` · ${doc.total_pages} pages` : ""}
                      {doc.chunk_count > 0 ? ` · ${doc.chunk_count} chunks` : ""}
                    </p>
                  </div>
                  <Badge
                    variant={doc.status === "indexed" ? "success" : "secondary"}
                    className="shrink-0 text-[11px]"
                  >
                    {doc.status}
                  </Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
