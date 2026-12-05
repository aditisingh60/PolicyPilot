import { RefreshCw, Settings2 } from "lucide-react";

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
  HealthResponse,
  RetrievalMode,
} from "@/types/api";

interface SettingsViewProps {
  health: HealthResponse | null;
  defaultStrategy: ChunkingStrategy;
  defaultRetrievalMode: RetrievalMode;
  defaultTopK: number;
  onChangeStrategy: (strategy: ChunkingStrategy) => void;
  onChangeRetrievalMode: (mode: RetrievalMode) => void;
  onChangeTopK: (topK: number) => void;
  onRefreshHealth: () => Promise<void>;
}

export function SettingsView({
  health,
  defaultStrategy,
  defaultRetrievalMode,
  defaultTopK,
  onChangeStrategy,
  onChangeRetrievalMode,
  onChangeTopK,
  onRefreshHealth,
}: SettingsViewProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Settings &amp; System Diagnostics
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Configure default RAG parameters and inspect backend module
            readiness.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void onRefreshHealth()}>
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Health
        </Button>
      </div>

      {/* Pipeline Preferences */}
      <Card className="border-slate-200 bg-white shadow-none">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Settings2 className="h-4 w-4 text-indigo-700" />
            Default RAG Preferences
          </CardTitle>
          <CardDescription className="text-xs">
            Applied to new document uploads and new chat sessions.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-3">
          <div className="space-y-1.5">
            <label
              htmlFor="pref-strategy"
              className="text-xs font-medium text-slate-700"
            >
              Default Chunking Strategy
            </label>
            <select
              id="pref-strategy"
              value={defaultStrategy}
              onChange={(e) => onChangeStrategy(e.target.value as ChunkingStrategy)}
              className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-600"
            >
              <option value="section_aware">Section-Aware</option>
              <option value="sentence_window">Sentence-Window</option>
              <option value="fixed_size">Fixed-Size (~500 tokens)</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="pref-retrieval"
              className="text-xs font-medium text-slate-700"
            >
              Default Retrieval Mode
            </label>
            <select
              id="pref-retrieval"
              value={defaultRetrievalMode}
              onChange={(e) => onChangeRetrievalMode(e.target.value as RetrievalMode)}
              className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-600"
            >
              <option value="hybrid">Hybrid (BM25 + Semantic RRF)</option>
              <option value="semantic">Pure Semantic</option>
              <option value="filtered_semantic">Metadata-Filtered Semantic</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="pref-topk"
              className="text-xs font-medium text-slate-700"
            >
              Top-K Passages ({defaultTopK})
            </label>
            <input
              id="pref-topk"
              type="range"
              min={1}
              max={12}
              value={defaultTopK}
              onChange={(e) => onChangeTopK(Number(e.target.value))}
              className="mt-2 w-full accent-indigo-700"
            />
          </div>
        </CardContent>
      </Card>

      {/* Backend Modules */}
      <Card className="border-slate-200 bg-white shadow-none">
        <CardHeader>
          <CardTitle className="text-base font-semibold text-slate-900">
            Backend Pipeline Modules
          </CardTitle>
          <CardDescription className="text-xs">
            Live status from <code>GET /api/health</code> · Stage:{" "}
            <code>{health?.stage ?? "unknown"}</code>
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2">
          {(health?.modules ?? []).map((mod) => (
            <div
              key={mod.name}
              className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 p-3.5"
            >
              <div>
                <p className="font-mono text-sm font-medium text-slate-900">
                  {mod.name}
                </p>
                <p className="mt-1 text-xs text-slate-500">{mod.description}</p>
              </div>
              <Badge
                variant={
                  mod.status === "ready"
                    ? "success"
                    : mod.status === "misconfigured"
                      ? "warning"
                      : "secondary"
                }
              >
                {mod.status}
              </Badge>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
