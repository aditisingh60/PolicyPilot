import { useState } from "react";
import {
  CheckSquare,
  Database,
  Eye,
  FileText,
  Loader2,
  MessageSquare,
  Square,
  Trash2,
} from "lucide-react";

import { ApiClientError, policyApi } from "@/api/client";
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
import { useToast } from "@/components/ui/toast";
import type {
  ChunkingStrategy,
  DocumentMetadata,
  DocumentUploadResponse,
} from "@/types/api";

interface DocumentsViewProps {
  documents: DocumentMetadata[];
  selectedDocIds: string[];
  defaultStrategy: ChunkingStrategy;
  onToggleDoc: (documentId: string) => void;
  onSelectAllIndexed: () => void;
  onClearSelection: () => void;
  onDocumentsChanged: () => Promise<void>;
  onUploaded: (result: DocumentUploadResponse) => void;
  onPreviewPdf: (doc: DocumentMetadata) => void;
  onAskSelected: () => void;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DocumentsView({
  documents,
  selectedDocIds,
  defaultStrategy,
  onToggleDoc,
  onSelectAllIndexed,
  onClearSelection,
  onDocumentsChanged,
  onUploaded,
  onPreviewPdf,
  onAskSelected,
}: DocumentsViewProps) {
  const { notify } = useToast();
  const [busyDocId, setBusyDocId] = useState<string | null>(null);

  const indexedDocs = documents.filter((d) => d.status === "indexed");

  const handleIndexReference = async (doc: DocumentMetadata) => {
    setBusyDocId(doc.document_id);
    try {
      const res = await policyApi.indexReferenceDocument(
        doc.document_id,
        defaultStrategy
      );
      notify({
        tone: "success",
        title: "Reference PDF indexed",
        description: `${res.document.document_name} indexed (${res.chunk_count} chunks).`,
      });
      await onDocumentsChanged();
      onUploaded(res);
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Failed to index PDF.";
      notify({ tone: "error", title: "Indexing failed", description: msg });
    } finally {
      setBusyDocId(null);
    }
  };

  const handleDelete = async (doc: DocumentMetadata) => {
    setBusyDocId(doc.document_id);
    try {
      const res = await policyApi.deleteDocument(doc.document_id);
      notify({
        tone: "info",
        title: "Document deleted",
        description: `${doc.document_name} removed (${res.deleted_vectors} vector(s) deleted).`,
      });
      await onDocumentsChanged();
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Failed to delete document.";
      notify({ tone: "error", title: "Delete failed", description: msg });
    } finally {
      setBusyDocId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Policy Documents
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Upload policy PDFs and choose which indexed documents PolicyPilot
            uses to answer questions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={onSelectAllIndexed}
            disabled={indexedDocs.length === 0}
          >
            Select All Indexed ({indexedDocs.length})
          </Button>
          {selectedDocIds.length > 0 && (
            <Button variant="ghost" size="sm" onClick={onClearSelection}>
              Clear Scope
            </Button>
          )}
          <Button size="sm" onClick={onAskSelected}>
            <MessageSquare className="h-3.5 w-3.5" />
            Ask with{" "}
            {selectedDocIds.length === 0
              ? "All Indexed"
              : `${selectedDocIds.length} Selected`}
          </Button>
        </div>
      </div>

      <PdfUploadCard defaultStrategy={defaultStrategy} onUploaded={onUploaded} />

      <Card className="border-slate-200 bg-white shadow-none">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Document Library ({documents.length})
          </CardTitle>
          <CardDescription className="text-xs">
            Click a checkbox to include or exclude an indexed document from the
            chat retrieval scope.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-2.5">
          {documents.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/70 p-8 text-center text-sm text-slate-500">
              No policy PDFs available yet. Upload a PDF above to begin.
            </div>
          ) : (
            documents.map((doc) => {
              const isIndexed = doc.status === "indexed";
              const isSelected = selectedDocIds.includes(doc.document_id);
              const isBusy = busyDocId === doc.document_id;

              return (
                <div
                  key={doc.document_id}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 transition hover:border-slate-300 sm:flex-row sm:items-center"
                >
                  <div className="flex items-start gap-3">
                    <button
                      type="button"
                      disabled={!isIndexed}
                      onClick={() => onToggleDoc(doc.document_id)}
                      title={
                        isIndexed
                          ? "Toggle document in chat scope"
                          : "Index this PDF before selecting for chat"
                      }
                      className="mt-0.5 text-slate-500 transition hover:text-indigo-700 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {isSelected ? (
                        <CheckSquare className="h-5 w-5 text-indigo-700" />
                      ) : (
                        <Square className="h-5 w-5" />
                      )}
                    </button>

                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-indigo-700">
                      <FileText className="h-4 w-4" />
                    </div>

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="truncate text-sm font-medium text-slate-900">
                          {doc.document_name}
                        </p>
                        <Badge
                          variant={isIndexed ? "success" : "secondary"}
                          className="text-[11px]"
                        >
                          {doc.status}
                        </Badge>
                        {doc.chunking_strategy && (
                          <Badge variant="outline" className="text-[11px]">
                            {doc.chunking_strategy}
                          </Badge>
                        )}
                      </div>

                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                        <span>{formatBytes(doc.file_size_bytes)}</span>
                        <span>
                          {doc.total_pages ? `${doc.total_pages} pages` : "Pages pending"}
                        </span>
                        <span className="font-mono tabular-nums">
                          {doc.chunk_count} chunks
                        </span>
                        <span className="truncate font-mono text-[11px] text-slate-400">
                          ID: {doc.document_id}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pl-8 sm:pl-0">
                    {doc.status === "reference" && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={isBusy}
                        onClick={() => void handleIndexReference(doc)}
                        className="border-indigo-200 bg-indigo-50/60 text-indigo-800 hover:bg-indigo-100/70"
                      >
                        {isBusy ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Database className="h-3.5 w-3.5" />
                        )}
                        Index PDF
                      </Button>
                    )}

                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => onPreviewPdf(doc)}
                    >
                      <Eye className="h-3.5 w-3.5" />
                      View PDF
                    </Button>

                    {isIndexed && (
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={isBusy}
                        onClick={() => void handleDelete(doc)}
                        className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
                        title="Delete document and vectors"
                      >
                        {isBusy ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Trash2 className="h-3.5 w-3.5" />
                        )}
                      </Button>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </CardContent>
      </Card>
    </div>
  );
}
