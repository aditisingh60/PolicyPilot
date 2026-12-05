import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Loader2,
  Play,
} from "lucide-react";

import { ApiClientError, policyApi } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { useToast } from "@/components/ui/toast";
import type {
  EvaluationResultsResponse,
  EvaluationSummaryResponse,
  QuestionType,
} from "@/types/api";

interface EvaluationViewProps {
  dataset: EvaluationSummaryResponse | null;
  results: EvaluationResultsResponse | null;
  onRefreshResults: () => Promise<void>;
}

const QUESTION_TYPE_LABELS: Record<QuestionType, string> = {
  direct_factual: "Direct Factual",
  multi_paragraph: "Multi-Paragraph",
  conditional_exception: "Conditions & Exceptions",
  numerical: "Numerical",
  unanswerable: "Not in Document",
};

export function EvaluationView({
  dataset,
  results,
  onRefreshResults,
}: EvaluationViewProps) {
  const { notify } = useToast();
  const [runningChunking, setRunningChunking] = useState(false);
  const [runningRetrieval, setRunningRetrieval] = useState(false);
  const [selectedType, setSelectedType] = useState<string>("all");
  const [expandedQid, setExpandedQid] = useState<string | null>("Q01");

  const chunkingRows = results?.chunking_benchmark?.strategies ?? [];
  const retrievalRows = results?.retrieval_comparison?.modes ?? [];
  const historyRows = results?.history ?? [];

  // Derive top observed metrics directly from backend benchmark output
  const bestChunking = useMemo(() => {
    if (chunkingRows.length === 0) return null;
    return [...chunkingRows].sort((a, b) => b.recall_at_5 - a.recall_at_5)[0];
  }, [chunkingRows]);

  const bestRetrieval = useMemo(() => {
    if (retrievalRows.length === 0) return null;
    return [...retrievalRows].sort((a, b) => b.mrr - a.mrr)[0];
  }, [retrievalRows]);

  const retrievalChartData = useMemo(
    () =>
      chunkingRows.map((row) => ({
        strategy: row.chunking_strategy,
        "Recall@3": +(row.recall_at_3 * 100).toFixed(2),
        "Recall@5": +(row.recall_at_5 * 100).toFixed(2),
        MRR: +(row.mrr * 100).toFixed(2),
      })),
    [chunkingRows]
  );

  const retrievalModeChartData = useMemo(
    () =>
      retrievalRows.map((row) => ({
        mode: row.retrieval_mode,
        "Recall@3": +(row.recall_at_3 * 100).toFixed(2),
        "Recall@5": +(row.recall_at_5 * 100).toFixed(2),
        MRR: +(row.mrr * 100).toFixed(2),
      })),
    [retrievalRows]
  );

  const chunkCountChartData = useMemo(
    () =>
      chunkingRows.map((row) => ({
        strategy: row.chunking_strategy,
        "Chunk Count": row.chunk_count_per_document,
        "Avg Tokens": Math.round(row.avg_chunk_size_tokens),
      })),
    [chunkingRows]
  );

  const filteredQuestions = useMemo(() => {
    if (!dataset) return [];
    if (selectedType === "all") return dataset.questions;
    return dataset.questions.filter((q) => q.question_type === selectedType);
  }, [dataset, selectedType]);

  const handleRunChunking = async () => {
    setRunningChunking(true);
    try {
      await policyApi.runChunkingBenchmark(5);
      await onRefreshResults();
      notify({
        tone: "success",
        title: "Chunking benchmark completed",
        description: "Updated Recall@3, Recall@5, MRR, and chunk counts from backend.",
      });
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Failed to run benchmark.";
      notify({ tone: "error", title: "Benchmark error", description: msg });
    } finally {
      setRunningChunking(false);
    }
  };

  const handleRunRetrieval = async () => {
    setRunningRetrieval(true);
    try {
      await policyApi.runRetrievalComparison("section_aware", 5);
      await onRefreshResults();
      notify({
        tone: "success",
        title: "Retrieval comparison completed",
        description: "Updated semantic, filtered semantic, and hybrid metrics.",
      });
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Failed to run comparison.";
      notify({ tone: "error", title: "Comparison error", description: msg });
    } finally {
      setRunningRetrieval(false);
    }
  };

  const displayRecall3 = bestRetrieval?.recall_at_3 ?? bestChunking?.recall_at_3;
  const displayRecall5 = bestRetrieval?.recall_at_5 ?? bestChunking?.recall_at_5;
  const displayMrr = bestRetrieval?.mrr ?? bestChunking?.mrr;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Evaluation Dashboard
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Measured retrieval and chunking benchmarks executed against{" "}
            <span className="font-medium text-slate-700">
              {dataset?.document_filename ?? "NIST.AI.100-1.pdf"}
            </span>
            .
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={runningChunking || runningRetrieval}
            onClick={() => void handleRunChunking()}
          >
            {runningChunking ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5" />
            )}
            Run Chunking Benchmark
          </Button>
          <Button
            size="sm"
            disabled={runningChunking || runningRetrieval}
            onClick={() => void handleRunRetrieval()}
          >
            {runningRetrieval ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Activity className="h-3.5 w-3.5" />
            )}
            Run Retrieval Comparison
          </Button>
        </div>
      </div>

      {/* Pastel Bento KPI Metrics Strip */}
      <div className="frosted-inner-well rounded-[24px] p-3.5">
        <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
          <Card className="bento-mint shadow-none">
            <CardHeader className="pb-2">
              <CardDescription className="text-xs text-slate-600">
                Best Recall@3 {bestRetrieval ? `(${bestRetrieval.retrieval_mode})` : ""}
              </CardDescription>
              <CardTitle className="text-2xl font-bold tabular-nums text-slate-950">
                {displayRecall3 !== undefined
                  ? `${(displayRecall3 * 100).toFixed(2)}%`
                  : "Not run"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-600">
              {bestRetrieval
                ? `${bestRetrieval.hits_at_3}/${bestRetrieval.answerable_questions_evaluated} answerable questions`
                : "Run benchmark to populate"}
            </CardContent>
          </Card>

          <Card className="bento-sky shadow-none">
            <CardHeader className="pb-2">
              <CardDescription className="text-xs text-slate-600">
                Best Recall@5 {bestRetrieval ? `(${bestRetrieval.retrieval_mode})` : ""}
              </CardDescription>
              <CardTitle className="text-2xl font-bold tabular-nums text-slate-950">
                {displayRecall5 !== undefined
                  ? `${(displayRecall5 * 100).toFixed(2)}%`
                  : "Not run"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-600">
              {bestRetrieval
                ? `${bestRetrieval.hits_at_5}/${bestRetrieval.answerable_questions_evaluated} answerable questions`
                : "Run benchmark to populate"}
            </CardContent>
          </Card>

          <Card className="bento-lavender shadow-none">
            <CardHeader className="pb-2">
              <CardDescription className="text-xs text-slate-600">
                Best MRR {bestRetrieval ? `(${bestRetrieval.retrieval_mode})` : ""}
              </CardDescription>
              <CardTitle className="text-2xl font-bold tabular-nums text-slate-950">
                {displayMrr !== undefined ? displayMrr.toFixed(4) : "Not run"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-600">
              Mean Reciprocal Rank
            </CardContent>
          </Card>

          <Card className="bento-peach shadow-none">
            <CardHeader className="pb-2">
              <CardDescription className="text-xs text-slate-600">
                Evaluation Questions
              </CardDescription>
              <CardTitle className="text-2xl font-bold tabular-nums text-slate-950">
                {dataset?.total_questions ?? 0}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-600">
              17 answerable + 3 unanswerable
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Chunking Strategy Retrieval Performance */}
        <Card className="border-slate-200 bg-white shadow-none">
          <CardHeader>
            <CardTitle className="text-base font-semibold text-slate-900">
              Chunking Strategy Comparison (%)
            </CardTitle>
            <CardDescription className="text-xs">
              Recall@3, Recall@5, and MRR (×100) across the three chunking
              methods
            </CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {retrievalChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-slate-500">
                No chunking benchmark results found yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={retrievalChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="strategy" tick={{ fontSize: 12, fill: "#475569" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "#475569" }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Recall@3" fill="#4338ca" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Recall@5" fill="#0f172a" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="MRR" fill="#64748b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        {/* Chunk Count & Avg Token Comparison */}
        <Card className="border-slate-200 bg-white shadow-none">
          <CardHeader>
            <CardTitle className="text-base font-semibold text-slate-900">
              Chunk Count &amp; Average Chunk Size
            </CardTitle>
            <CardDescription className="text-xs">
              Total chunks per document vs. average tokens per chunk
            </CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {chunkCountChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-slate-500">
                No chunking benchmark results found yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chunkCountChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="strategy" tick={{ fontSize: 12, fill: "#475569" }} />
                  <YAxis tick={{ fontSize: 12, fill: "#475569" }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Chunk Count" fill="#4338ca" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Avg Tokens" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Retrieval Mode Comparison Chart + Table */}
      <Card className="border-slate-200 bg-white shadow-none">
        <CardHeader>
          <CardTitle className="text-base font-semibold text-slate-900">
            Retrieval Mode Comparison (Semantic vs. Filtered vs. Hybrid)
          </CardTitle>
          <CardDescription className="text-xs">
            Evaluated on{" "}
            {results?.retrieval_comparison?.total_chunks ?? "—"} section-aware
            chunks from {results?.retrieval_comparison?.document_filename ?? "—"}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-6 lg:grid-cols-12">
          <div className="h-64 lg:col-span-6">
            {retrievalModeChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-slate-500">
                No retrieval comparison data found yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={retrievalModeChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="mode" tick={{ fontSize: 12, fill: "#475569" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "#475569" }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Recall@3" fill="#4338ca" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Recall@5" fill="#0f172a" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="MRR" fill="#64748b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>

          <div className="overflow-x-auto lg:col-span-6">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-3 font-medium">Mode</th>
                  <th className="py-2 pr-3 font-medium">Recall@3</th>
                  <th className="py-2 pr-3 font-medium">Recall@5</th>
                  <th className="py-2 font-medium">MRR</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {retrievalRows.map((row) => (
                  <tr key={row.retrieval_mode}>
                    <td className="py-2.5 pr-3 font-mono font-medium text-slate-900">
                      {row.retrieval_mode}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-slate-700">
                      {(row.recall_at_3 * 100).toFixed(2)}% ({row.hits_at_3}/
                      {row.answerable_questions_evaluated})
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-slate-700">
                      {(row.recall_at_5 * 100).toFixed(2)}% ({row.hits_at_5}/
                      {row.answerable_questions_evaluated})
                    </td>
                    <td className="py-2.5 font-mono tabular-nums text-slate-900">
                      {row.mrr.toFixed(4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Evaluation Run History */}
      <Card className="border-slate-200 bg-white shadow-none">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Evaluation Run History
          </CardTitle>
          <CardDescription className="text-xs">
            Recorded runs persisted by the FastAPI evaluation service
          </CardDescription>
        </CardHeader>
        <CardContent>
          {historyRows.length === 0 ? (
            <p className="text-xs text-slate-500">No recorded benchmark runs yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-4 font-medium">Run Type</th>
                    <th className="py-2 pr-4 font-medium">Document</th>
                    <th className="py-2 pr-4 font-medium">Questions</th>
                    <th className="py-2 font-medium">Timestamp (UTC)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {historyRows.map((run, idx) => (
                    <tr key={`${run.run_type}-${run.generated_at_utc}-${idx}`}>
                      <td className="py-2.5 pr-4 font-mono font-medium text-slate-900">
                        {run.run_type}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-700">
                        {run.document_filename}
                      </td>
                      <td className="py-2.5 pr-4 tabular-nums text-slate-700">
                        {run.total_questions}
                      </td>
                      <td className="py-2.5 font-mono text-slate-500">
                        {new Date(run.generated_at_utc).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Verified 20-Question Dataset Explorer */}
      {dataset && (
        <Card className="border-slate-200 bg-white shadow-none">
          <CardHeader className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <CardTitle className="text-base font-semibold text-slate-900">
                  {dataset.dataset_name}
                </CardTitle>
                <CardDescription className="text-xs">
                  {dataset.document_title} ({dataset.total_pages} pages)
                </CardDescription>
              </div>
              <a
                href={dataset.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-slate-50"
              >
                Official Source PDF
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant={selectedType === "all" ? "default" : "outline"}
                onClick={() => setSelectedType("all")}
              >
                All ({dataset.total_questions})
              </Button>
              {Object.entries(dataset.breakdown_by_type).map(([key, count]) => (
                <Button
                  key={key}
                  size="sm"
                  variant={selectedType === key ? "default" : "outline"}
                  onClick={() => setSelectedType(key)}
                >
                  {QUESTION_TYPE_LABELS[key as QuestionType] ?? key} ({count})
                </Button>
              ))}
            </div>
          </CardHeader>

          <Separator />

          <CardContent className="space-y-2.5 pt-4">
            {filteredQuestions.map((item) => {
              const open = expandedQid === item.question_id;
              return (
                <div
                  key={item.question_id}
                  className="rounded-lg border border-slate-200 bg-white"
                >
                  <button
                    type="button"
                    onClick={() => setExpandedQid(open ? null : item.question_id)}
                    className="flex w-full items-start justify-between gap-4 p-3.5 text-left"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="outline" className="font-mono text-[11px]">
                          {item.question_id}
                        </Badge>
                        <Badge variant="secondary" className="text-[11px]">
                          {QUESTION_TYPE_LABELS[item.question_type]}
                        </Badge>
                        <span className="text-xs text-slate-500">
                          {item.expected_source_page
                            ? `Page ${item.expected_source_page} · ${item.expected_section}`
                            : item.expected_section}
                        </span>
                      </div>
                      <p className="text-sm font-medium text-slate-900">
                        {item.question}
                      </p>
                    </div>
                    {open ? (
                      <ChevronUp className="mt-1 h-4 w-4 shrink-0 text-slate-400" />
                    ) : (
                      <ChevronDown className="mt-1 h-4 w-4 shrink-0 text-slate-400" />
                    )}
                  </button>

                  {open && (
                    <div className="space-y-2.5 border-t border-slate-200 bg-slate-50/70 p-3.5 text-xs">
                      <div>
                        <p className="font-semibold uppercase tracking-wide text-slate-500">
                          Verified Expected Answer
                        </p>
                        <p className="mt-1 text-sm text-slate-800">
                          {item.expected_answer}
                        </p>
                      </div>
                      <div>
                        <p className="font-semibold uppercase tracking-wide text-slate-500">
                          Relevant Source Paragraph
                        </p>
                        <blockquote className="mt-1 whitespace-pre-line rounded border-l-2 border-indigo-500 bg-white p-2.5 leading-relaxed text-slate-700">
                          {item.relevant_source_paragraph}
                        </blockquote>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
