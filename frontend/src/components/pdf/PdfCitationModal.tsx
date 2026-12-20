import { useCallback, useEffect, useMemo, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import "react-pdf/dist/esm/Page/AnnotationLayer.css";
import "react-pdf/dist/esm/Page/TextLayer.css";
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  Highlighter,
  Loader2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import { policyApi } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Citation, DocumentMetadata } from "@/types/api";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export interface PdfViewerTarget {
  documentId: string;
  documentName: string;
  initialPage: number;
  citation?: Citation;
}

interface PdfCitationModalProps {
  target: PdfViewerTarget | null;
  documents: DocumentMetadata[];
  onClose: () => void;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function buildHighlightTokens(sourceText: string): string[] {
  const cleaned = sourceText
    .replace(/\s+/g, " ")
    .replace(/[“”"’']/g, "")
    .trim();
  if (!cleaned) return [];

  // Build distinctive 3-word and 2-word phrases plus long words from the cited passage
  const words = cleaned.split(" ").filter((w) => w.length >= 3);
  const phrases: string[] = [];

  for (let i = 0; i <= words.length - 3; i += 2) {
    const trigram = `${words[i]} ${words[i + 1]} ${words[i + 2]}`.replace(
      /[.,;:!?()[\]]/g,
      ""
    );
    if (trigram.length >= 12) {
      phrases.push(trigram);
    }
  }
  for (const word of words) {
    const bare = word.replace(/[.,;:!?()[\]]/g, "");
    if (bare.length >= 7) {
      phrases.push(bare);
    }
  }
  return Array.from(new Set(phrases)).slice(0, 40);
}

export function PdfCitationModal({
  target,
  documents,
  onClose,
}: PdfCitationModalProps) {
  const [numPages, setNumPages] = useState<number>(0);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [scale, setScale] = useState<number>(1.05);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    if (target) {
      setCurrentPage(target.initialPage || 1);
      setLoadError(null);
      setNumPages(0);
    }
  }, [target]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (target) {
      window.addEventListener("keydown", onKeyDown);
      return () => window.removeEventListener("keydown", onKeyDown);
    }
  }, [target, onClose]);

  const resolvedDocId = useMemo(() => {
    if (!target) return "";
    if (target.documentId) return target.documentId;
    const match = documents.find(
      (d) =>
        d.document_name.toLowerCase() === target.documentName.toLowerCase() ||
        d.filename.toLowerCase() === target.documentName.toLowerCase()
    );
    return match?.document_id ?? target.documentName.replace(/\.pdf$/i, "");
  }, [target, documents]);

  const highlightPhrases = useMemo(() => {
    if (!target?.citation?.source_text) return [];
    return buildHighlightTokens(target.citation.source_text);
  }, [target]);

  const customTextRenderer = useCallback(
    ({ str, pageNumber }: { str: string; pageNumber: number }) => {
      const safe = escapeHtml(str);
      if (
        !target?.citation ||
        pageNumber !== target.citation.page_number ||
        highlightPhrases.length === 0
      ) {
        return safe;
      }

      const lower = str.toLowerCase();
      const hasHit = highlightPhrases.some((phrase) =>
        lower.includes(phrase.toLowerCase())
      );
      if (hasHit) {
        return `<mark class="policypilot-highlight">${safe}</mark>`;
      }

      // Also match individual distinctive words (>=6 chars) inside long lines of the cited paragraph
      const sourceWords = target.citation.source_text
        .toLowerCase()
        .split(/\W+/)
        .filter((w) => w.length >= 6);
      const lineWords = lower.split(/\W+/).filter((w) => w.length >= 6);
      const overlapCount = lineWords.filter((w) => sourceWords.includes(w)).length;
      if (lineWords.length >= 3 && overlapCount >= 2) {
        return `<mark class="policypilot-highlight">${safe}</mark>`;
      }

      return safe;
    },
    [target, highlightPhrases]
  );

  const [pdf, setPdf] = useState<{ id: string; url: string } | null>(null);
  useEffect(() => {
    setPdf(null);
    if (!resolvedDocId) return;
    const controller = new AbortController();
    let url = "";
    void policyApi.pdf(resolvedDocId, controller.signal).then(blob => {
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(blob);
      setPdf({ id: resolvedDocId, url });
    }).catch(() => {
      if (!controller.signal.aborted) setLoadError("Unable to open this PDF. Check your session.");
    });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [resolvedDocId]);

  if (!target) return null;
  const pdfUrl = pdf?.id === resolvedDocId ? pdf.url : "";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 backdrop-blur-xs sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label={`PDF Viewer: ${target.documentName}`}
    >
      <div className="flex h-[90vh] w-full max-w-6xl flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl">
        {/* Header Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-indigo-700">
              <FileText className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">
                {target.documentName}
              </p>
              <p className="text-xs text-slate-500">
                {target.citation
                  ? `Cited Page ${target.citation.page_number} · ${target.citation.section} · Paragraph ${target.citation.paragraph_number}`
                  : "Document Preview"}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Page Controls */}
            <div className="flex items-center gap-1 rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs">
              <button
                type="button"
                disabled={currentPage <= 1}
                onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                className="rounded p-1 text-slate-600 hover:bg-slate-100 disabled:opacity-40"
                aria-label="Previous page"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <span className="px-2 font-mono tabular-nums text-slate-700">
                Page {currentPage}
                {numPages > 0 ? ` / ${numPages}` : ""}
              </span>
              <button
                type="button"
                disabled={numPages > 0 && currentPage >= numPages}
                onClick={() =>
                  setCurrentPage((p) =>
                    numPages > 0 ? Math.min(numPages, p + 1) : p + 1
                  )
                }
                className="rounded p-1 text-slate-600 hover:bg-slate-100 disabled:opacity-40"
                aria-label="Next page"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* Zoom Controls */}
            <div className="flex items-center gap-1 rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs">
              <button
                type="button"
                onClick={() => setScale((s) => Math.max(0.6, +(s - 0.15).toFixed(2)))}
                className="rounded p-1 text-slate-600 hover:bg-slate-100"
                aria-label="Zoom out"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <span className="w-12 text-center font-mono tabular-nums text-slate-700">
                {Math.round(scale * 100)}%
              </span>
              <button
                type="button"
                onClick={() => setScale((s) => Math.min(2.0, +(s + 0.15).toFixed(2)))}
                className="rounded p-1 text-slate-600 hover:bg-slate-100"
                aria-label="Zoom in"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
            </div>

            <a
              href={pdfUrl ? `${pdfUrl}#page=${currentPage}` : undefined}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Open Raw PDF
              <ExternalLink className="h-3 w-3" />
            </a>

            <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close viewer">
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>

        {/* Split Body: Source Passage Panel + PDF Canvas */}
        <div className="grid min-h-0 flex-1 divide-y divide-slate-200 lg:grid-cols-12 lg:divide-x lg:divide-y-0">
          {target.citation && (
            <div className="flex flex-col gap-3 overflow-y-auto bg-slate-50/70 p-4 lg:col-span-4">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-indigo-700">
                  <Highlighter className="h-3.5 w-3.5" />
                  Verified Source Passage
                </span>
                <Badge variant="outline" className="font-mono text-[11px]">
                  Page {target.citation.page_number}
                </Badge>
              </div>

              <div className="space-y-2 rounded-lg border border-slate-200 bg-white p-3.5 text-xs">
                <div className="flex justify-between gap-2">
                  <span className="text-slate-500">Section</span>
                  <span className="text-right font-medium text-slate-900">
                    {target.citation.section}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-slate-500">Paragraph</span>
                  <span className="font-mono font-medium text-slate-900">
                    #{target.citation.paragraph_number}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-slate-500">Chunk ID</span>
                  <span className="truncate font-mono text-[11px] text-slate-700">
                    {target.citation.chunk_id}
                  </span>
                </div>
              </div>

              <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-amber-900">
                  Supporting Text
                </p>
                <p className="mt-1.5 whitespace-pre-line text-xs leading-relaxed text-slate-800">
                  {target.citation.source_text}
                </p>
              </div>

              {currentPage !== target.citation.page_number && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setCurrentPage(target.citation!.page_number)}
                  className="w-full border-indigo-200 bg-white text-indigo-700"
                >
                  Jump back to Cited Page {target.citation.page_number}
                </Button>
              )}
            </div>
          )}

          {/* PDF.js Viewer */}
          <div
            className={`${
              target.citation ? "lg:col-span-8" : "lg:col-span-12"
            } flex justify-center overflow-auto bg-slate-200/70 p-4`}
          >
            {loadError ? (
              <div className="my-auto max-w-md rounded-lg border border-rose-200 bg-white p-6 text-center text-sm text-rose-700">
                <p className="font-semibold">Unable to render PDF</p>
                <p className="mt-1 text-xs text-slate-600">{loadError}</p>
              </div>
            ) : !pdfUrl ? <p className="m-auto">Loading PDF…</p> : (
              <Document
                file={pdfUrl}
                onLoadSuccess={({ numPages: loadedPages }) => {
                  setNumPages(loadedPages);
                  if (target.initialPage > loadedPages) {
                    setCurrentPage(loadedPages);
                  }
                }}
                onLoadError={(err) => setLoadError(err.message)}
                loading={
                  <div className="flex items-center gap-2 py-20 text-sm text-slate-600">
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Loading PDF page {currentPage}...
                  </div>
                }
              >
                <Page
                  pageNumber={currentPage}
                  scale={scale}
                  renderTextLayer
                  renderAnnotationLayer
                  customTextRenderer={customTextRenderer}
                  className="shadow-md"
                />
              </Document>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
