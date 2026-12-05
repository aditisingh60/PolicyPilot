import { useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileUp,
  Loader2,
  UploadCloud,
} from "lucide-react";

import { ApiClientError, policyApi } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/utils";
import type { ChunkingStrategy, DocumentUploadResponse } from "@/types/api";

interface PdfUploadCardProps {
  defaultStrategy: ChunkingStrategy;
  onUploaded: (result: DocumentUploadResponse) => void;
  compact?: boolean;
}

const MAX_MB = 50;

export function PdfUploadCard({
  defaultStrategy,
  onUploaded,
  compact = false,
}: PdfUploadCardProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const { notify } = useToast();

  const [strategy, setStrategy] = useState<ChunkingStrategy>(defaultStrategy);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadState, setUploadState] = useState<
    "idle" | "uploading" | "processing" | "success" | "error"
  >("idle");
  const [progress, setProgress] = useState<number>(0);
  const [selectedFileInfo, setSelectedFileInfo] = useState<{
    name: string;
    size: number;
  } | null>(null);
  const [lastResult, setLastResult] = useState<DocumentUploadResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const validateFile = (file: File): string | null => {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      return `Invalid file "${file.name}". Only .pdf policy documents are accepted.`;
    }
    if (file.size === 0) {
      return `File "${file.name}" is empty (0 bytes).`;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      return `File "${file.name}" exceeds the ${MAX_MB} MB upload limit.`;
    }
    return null;
  };

  const handleFile = async (file: File) => {
    const validationErr = validateFile(file);
    setSelectedFileInfo({ name: file.name, size: file.size });
    setLastResult(null);

    if (validationErr) {
      setUploadState("error");
      setErrorMessage(validationErr);
      notify({
        tone: "error",
        title: "Invalid PDF file",
        description: validationErr,
      });
      return;
    }

    setErrorMessage(null);
    setProgress(0);
    setUploadState("uploading");

    try {
      const response = await policyApi.uploadDocumentWithProgress(
        file,
        strategy,
        (pct) => {
          setProgress(pct);
          if (pct >= 100) {
            setUploadState("processing");
          }
        }
      );
      setUploadState("success");
      setProgress(100);
      setLastResult(response);
      notify({
        tone: "success",
        title: "Policy PDF indexed",
        description: `${response.document.document_name} (${response.document.total_pages ?? 0} pages, ${response.chunk_count} chunks).`,
      });
      onUploaded(response);
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? err.message
          : "Unexpected error uploading and indexing the PDF.";
      setUploadState("error");
      setErrorMessage(message);
      notify({
        tone: "error",
        title: "Upload failed",
        description: message,
      });
    }
  };

  const onDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file) {
      void handleFile(file);
    }
  };

  const isBusy = uploadState === "uploading" || uploadState === "processing";

  return (
    <Card className="border-slate-200 bg-white shadow-none">
      <CardHeader className={compact ? "p-4 pb-3" : "p-5 pb-3"}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-base font-semibold text-slate-900">
              Upload Policy PDF
            </CardTitle>
            <CardDescription className="mt-0.5 text-xs">
              Extracts pages, sections, and paragraphs via PyMuPDF and indexes
              vectors in ChromaDB.
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <label
              htmlFor="chunking-strategy-select"
              className="text-xs font-medium text-slate-600"
            >
              Chunking:
            </label>
            <select
              id="chunking-strategy-select"
              value={strategy}
              disabled={isBusy}
              onChange={(e) => setStrategy(e.target.value as ChunkingStrategy)}
              className="h-8 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-600"
            >
              <option value="section_aware">Section-Aware (Recommended)</option>
              <option value="sentence_window">Sentence-Window</option>
              <option value="fixed_size">Fixed-Size (~500 tokens)</option>
            </select>
          </div>
        </div>
      </CardHeader>

      <CardContent className={compact ? "p-4 pt-0" : "p-5 pt-0"}>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={onDrop}
          className={cn(
            "flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition",
            isDragging
              ? "border-indigo-500 bg-indigo-50/50"
              : "border-slate-200 bg-slate-50/60 hover:border-slate-300 hover:bg-slate-50"
          )}
        >
          <div className="flex h-11 w-11 items-center justify-center rounded-full border border-slate-200 bg-white text-indigo-700 shadow-sm">
            {isBusy ? (
              <Loader2 className="h-5 w-5 animate-spin" />
            ) : (
              <UploadCloud className="h-5 w-5" />
            )}
          </div>

          <p className="mt-3 text-sm font-medium text-slate-900">
            {isBusy
              ? uploadState === "uploading"
                ? `Uploading ${selectedFileInfo?.name ?? "PDF"} (${progress}%)`
                : `Extracting & indexing ${selectedFileInfo?.name ?? "PDF"}...`
              : "Drag and drop a policy PDF here"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Selectable-text PDF files up to {MAX_MB} MB. Scanned PDFs requiring
            OCR are detected automatically.
          </p>

          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) {
                void handleFile(file);
              }
              e.target.value = "";
            }}
          />

          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isBusy}
            onClick={() => fileInputRef.current?.click()}
            className="mt-4 border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
          >
            <FileUp className="h-3.5 w-3.5" />
            Browse Files
          </Button>
        </div>

        {/* Upload Progress Bar */}
        {isBusy && (
          <div className="mt-3 space-y-1.5">
            <div className="flex justify-between text-xs text-slate-600">
              <span>
                {uploadState === "uploading"
                  ? "Transferring PDF..."
                  : "Running PyMuPDF + Sentence Transformers + ChromaDB..."}
              </span>
              <span className="font-mono tabular-nums">{progress}%</span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-indigo-600 transition-all duration-150"
                style={{ width: `${Math.max(8, progress)}%` }}
              />
            </div>
          </div>
        )}

        {/* Success Preview */}
        {uploadState === "success" && lastResult && (
          <div className="mt-3 flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-900">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
            <div className="space-y-0.5">
              <p className="font-medium">{lastResult.document.document_name} indexed</p>
              <p className="text-emerald-800">
                {lastResult.document.total_pages} pages · {lastResult.chunk_count}{" "}
                chunks ({lastResult.document.chunking_strategy})
                {lastResult.empty_pages.length > 0
                  ? ` · ${lastResult.empty_pages.length} blank page(s) skipped`
                  : ""}
              </p>
            </div>
          </div>
        )}

        {/* Error State */}
        {uploadState === "error" && errorMessage && (
          <div className="mt-3 flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50/80 p-3 text-xs text-rose-900">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <div>
              <p className="font-medium">PDF Ingestion Error</p>
              <p className="mt-0.5 text-rose-800">{errorMessage}</p>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
