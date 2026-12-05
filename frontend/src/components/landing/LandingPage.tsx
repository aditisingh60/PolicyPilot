import {
  ArrowRight,
  BarChart3,
  BookOpenCheck,
  CheckCircle2,
  ChevronRight,
  Cpu,
  Eye,
  FileSearch,
  FileText,
  Heart,
  Highlighter,
  Layers,
  ShieldCheck,
  Sparkles,
  SplitSquareVertical,
} from "lucide-react";

import { Button } from "@/components/ui/button";

interface LandingPageProps {
  onStartAsking: () => void;
  onOpenEvaluation: () => void;
  apiConnected: boolean;
}

const BENTO_FEATURES = [
  {
    title: "Smart Retrieval",
    description:
      "Dense Sentence Transformers fused with Okapi BM25 via RRF to surface exact clauses across lengthy policies.",
    tag: "Hybrid BM25 + RRF",
    washClass: "bento-mint",
    iconA: FileSearch,
    iconB: Layers,
    accentA: "text-emerald-600",
    accentB: "text-indigo-600",
  },
  {
    title: "Source Citations",
    description:
      "Every claim maps to its document name, page number, section heading, and paragraph number with verbatim text.",
    tag: "Page · Section · Para",
    washClass: "bento-sky",
    iconA: BookOpenCheck,
    iconB: FileText,
    accentA: "text-sky-600",
    accentB: "text-amber-500",
  },
  {
    title: "Grounded Answers",
    description:
      "Server-side citation checks block fabricated page numbers and abstain cleanly when evidence is absent.",
    tag: "Zero Hallucination",
    washClass: "bento-lavender",
    iconA: ShieldCheck,
    iconB: Sparkles,
    accentA: "text-violet-600",
    accentB: "text-indigo-600",
  },
  {
    title: "Chunking Engines",
    description:
      "Switch cleanly between section-aware, sentence-window, and fixed-size strategies without losing metadata.",
    tag: "3 Strategies",
    washClass: "bento-lilac",
    iconA: SplitSquareVertical,
    iconB: Cpu,
    accentA: "text-indigo-600",
    accentB: "text-slate-600",
  },
  {
    title: "PDF.js Inspector",
    description:
      "Click any citation beneath an answer to open the source PDF on the exact page with highlighted context.",
    tag: "Click-to-Verify",
    washClass: "bento-peach",
    iconA: Eye,
    iconB: Highlighter,
    accentA: "text-amber-600",
    accentB: "text-slate-700",
  },
  {
    title: "Live Benchmarks",
    description:
      "Continuously evaluate Recall@3, Recall@5, and MRR against verified ground-truth policy question datasets.",
    tag: "100% Recall@5",
    washClass: "bento-aqua",
    iconA: BarChart3,
    iconB: CheckCircle2,
    accentA: "text-teal-700",
    accentB: "text-emerald-600",
  },
];

export function LandingPage({
  onStartAsking,
  onOpenEvaluation,
  apiConnected,
}: LandingPageProps) {
  return (
    <div className="min-h-screen bg-pastel-ambient px-3 py-5 text-slate-900 sm:px-6 sm:py-8">
      {/* Main Frosted Glass Application Showcase Frame */}
      <div className="frosted-shell mx-auto max-w-6xl overflow-hidden rounded-[28px]">
        {/* Top Navigation Bar */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200/60 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-slate-950 text-white shadow-xs">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <span className="text-[15px] font-semibold tracking-tight text-slate-950">
              PolicyPilot
            </span>
          </div>

          <nav className="hidden items-center gap-7 text-sm font-medium text-slate-600 md:flex">
            <a href="#features" className="transition hover:text-slate-950">
              Features
            </a>
            <a href="#preview" className="transition hover:text-slate-950">
              Preview
            </a>
            <a href="#how-it-works" className="transition hover:text-slate-950">
              How It Works
            </a>
            <button
              type="button"
              onClick={onOpenEvaluation}
              className="transition hover:text-slate-950"
            >
              Benchmarks
            </button>
          </nav>

          <div className="flex items-center gap-2.5">
            <Button
              variant="outline"
              size="sm"
              onClick={onOpenEvaluation}
              className="hidden sm:inline-flex"
            >
              Benchmarks
            </Button>
            <Button size="sm" onClick={onStartAsking}>
              Start Asking Questions
            </Button>
          </div>
        </header>

        {/* Hero Section */}
        <section className="px-5 pb-8 pt-10 text-center sm:px-8 sm:pt-12">
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-200/90 bg-white/85 px-3.5 py-1 text-xs font-medium text-slate-600 shadow-2xs">
            <span
              className={`h-2 w-2 rounded-full ${
                apiConnected ? "bg-emerald-500" : "bg-amber-500"
              }`}
            />
            <span>AI-Powered Policy Intelligence</span>
          </div>

          <h1 className="mx-auto mt-5 max-w-3xl text-4xl font-bold tracking-tight text-slate-950 sm:text-5xl">
            Your Policies. Understood.
          </h1>

          <p className="mx-auto mt-4 max-w-2xl text-sm leading-relaxed text-slate-600 sm:text-base">
            Upload lengthy compliance frameworks, university handbooks, or HR
            manuals and get accurate answers grounded strictly in your
            documents—with clickable citations pointing to the exact page,
            section, and paragraph.
          </p>

          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Button size="lg" onClick={onStartAsking}>
              Start Asking Questions
              <ArrowRight className="h-4 w-4" />
            </Button>
            <Button size="lg" variant="outline" onClick={onOpenEvaluation}>
              Explore Evaluation Metrics
            </Button>
          </div>
        </section>

        {/* Sleek Pill Breadcrumb / Filter Strip (matching inspo bar) */}
        <div className="px-5 sm:px-8">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/75 bg-white/75 px-4 py-2.5 shadow-2xs sm:rounded-full">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
              <span className="font-semibold text-slate-900">PolicyPilot</span>
              <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-medium text-slate-700">
                PyMuPDF Ingestion
              </span>
              <span className="hidden text-slate-500 sm:inline">
                Hybrid Search
              </span>
              <span className="hidden text-slate-500 md:inline">
                Citation Verification
              </span>
              <span className="hidden text-slate-500 md:inline">
                ChromaDB Store
              </span>
            </div>

            <div className="flex items-center gap-2 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-100/90 px-2.5 py-1 font-medium text-slate-700">
                <Sparkles className="h-3 w-3 text-indigo-600" />
                Stage 3 Ready
              </span>
            </div>
          </div>
        </div>

        {/* Six Pastel-Tinted Bento Feature Cards */}
        <section id="features" className="p-5 sm:p-8">
          <div className="frosted-inner-well rounded-[24px] p-4 sm:p-5">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {BENTO_FEATURES.map((item) => {
                const IconA = item.iconA;
                const IconB = item.iconB;
                return (
                  <div
                    key={item.title}
                    onClick={onStartAsking}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") onStartAsking();
                    }}
                    className={`${item.washClass} group flex cursor-pointer flex-col justify-between rounded-[20px] border border-white/95 p-5 shadow-[0_8px_24px_-14px_rgba(15,23,42,0.12)] ring-1 ring-slate-200/60 transition duration-200 hover:-translate-y-0.5 hover:shadow-[0_14px_30px_-14px_rgba(15,23,42,0.18)]`}
                  >
                    <div>
                      <div className="flex items-start justify-between">
                        <div className="flex items-center gap-2">
                          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200/70 bg-white shadow-2xs">
                            <IconA className={`h-4 w-4 ${item.accentA}`} />
                          </div>
                          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200/70 bg-white shadow-2xs">
                            <IconB className={`h-4 w-4 ${item.accentB}`} />
                          </div>
                        </div>
                        <Heart className="h-4 w-4 text-slate-400/80 transition group-hover:text-slate-600" />
                      </div>

                      <h3 className="mt-5 text-lg font-semibold tracking-tight text-slate-950">
                        {item.title}
                      </h3>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                        {item.description}
                      </p>
                    </div>

                    <div className="mt-5 flex justify-end">
                      <span className="rounded-full bg-slate-600/85 px-3 py-1 text-[11px] font-medium text-white">
                        {item.tag}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Product Preview Section */}
        <section id="preview" className="px-5 pb-8 sm:px-8">
          <div className="overflow-hidden rounded-[22px] border border-slate-200/80 bg-white/90 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/70 bg-slate-50/80 px-5 py-3 text-xs text-slate-500">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
                <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
                <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
                <span className="ml-2 font-semibold text-slate-800">
                  Workspace Preview · Document-Scoped Q&amp;A
                </span>
              </div>
              <span className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
                NIST.AI.100-1.pdf
              </span>
            </div>

            <div className="grid divide-y divide-slate-200/70 lg:grid-cols-12 lg:divide-x lg:divide-y-0">
              <div className="space-y-4 p-6 lg:col-span-7">
                <div className="ml-auto max-w-md rounded-2xl bg-slate-950 px-4 py-2.5 text-sm text-white">
                  Under what conditions should AI system development and
                  deployment cease?
                </div>

                <div className="space-y-3 rounded-2xl border border-slate-200/80 bg-white p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold text-indigo-700">
                    <Sparkles className="h-3.5 w-3.5" />
                    Grounded Policy Answer · High Confidence
                  </div>
                  <p className="text-sm leading-relaxed text-slate-700">
                    Development and deployment should cease in a safe manner
                    until risks can be sufficiently managed when an AI system
                    presents unacceptable negative risk levels—where significant
                    negative impacts are imminent, severe harms are occurring,
                    or catastrophic risks are present.
                  </p>
                  <div className="bento-sky rounded-xl border border-slate-200/70 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-slate-900">
                        NIST.AI.100-1.pdf · Page 13
                      </span>
                      <span className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-medium text-slate-700 ring-1 ring-slate-200">
                        1.2.3 Risk Prioritization · Para 1
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                      &ldquo;In cases where an AI system presents unacceptable
                      negative risk levels – such as where significant negative
                      impacts are imminent, severe harms are actually occurring,
                      or catastrophic risks are present – development and
                      deployment should cease in a safe manner...&rdquo;
                    </p>
                  </div>
                </div>
              </div>

              <div className="bg-slate-50/50 p-6 lg:col-span-5">
                <div className="flex items-center justify-between text-xs font-medium text-slate-600">
                  <span className="inline-flex items-center gap-1.5">
                    <FileText className="h-3.5 w-3.5 text-indigo-600" />
                    PDF.js Viewer · Page 13 of 48
                  </span>
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-900">
                    Highlighted Match
                  </span>
                </div>
                <div className="mt-3 space-y-2.5 rounded-2xl border border-slate-200/80 bg-white p-4 text-xs leading-relaxed text-slate-600">
                  <p className="font-semibold text-slate-900">
                    1.2.3 Risk Prioritization
                  </p>
                  <p>
                    When applying the AI RMF, risks which the organization
                    determines to be highest for the AI systems within a given
                    context of use call for the most urgent prioritization...
                  </p>
                  <p className="rounded-lg bg-amber-100/85 px-2 py-1.5 text-slate-900">
                    In cases where an AI system presents unacceptable negative
                    risk levels – such as where significant negative impacts are
                    imminent, severe harms are actually occurring, or
                    catastrophic risks are present – development and deployment
                    should cease in a safe manner until risks can be
                    sufficiently managed.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section id="how-it-works" className="px-5 pb-10 sm:px-8">
          <div className="grid gap-4 md:grid-cols-3">
            {[
              {
                step: "01",
                title: "Upload & Structure PDFs",
                desc: "PyMuPDF extracts pages, detects section headings and paragraphs, catches scanned PDFs, and chunks text while preserving provenance.",
              },
              {
                step: "02",
                title: "Hybrid Vector + BM25 Search",
                desc: "Sentence Transformers and Okapi BM25 rank relevant clauses via RRF across your selected policy documents.",
              },
              {
                step: "03",
                title: "Verify & Inspect in PDF.js",
                desc: "Every citation is validated against retrieved chunks and opens straight to the highlighted page in the built-in PDF viewer.",
              },
            ].map((item) => (
              <div
                key={item.step}
                className="rounded-[20px] border border-slate-200/75 bg-white/80 p-5"
              >
                <span className="rounded-full bg-slate-950 px-2.5 py-0.5 font-mono text-[11px] font-medium text-white">
                  Step {item.step}
                </span>
                <h3 className="mt-3.5 text-base font-semibold text-slate-950">
                  {item.title}
                </h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                  {item.desc}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Footer inside the frosted frame */}
        <footer className="flex flex-col items-center justify-between gap-3 border-t border-slate-200/70 px-5 py-4 text-xs text-slate-500 sm:flex-row sm:px-8">
          <div className="flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-950 text-white">
              <ShieldCheck className="h-3 w-3" />
            </span>
            <span className="font-semibold text-slate-800">PolicyPilot</span>
            <span>· Verifiable Policy Intelligence</span>
          </div>
          <div className="flex items-center gap-5">
            <button
              type="button"
              onClick={onStartAsking}
              className="font-medium hover:text-slate-900"
            >
              Open Workspace
            </button>
            <button
              type="button"
              onClick={onOpenEvaluation}
              className="font-medium hover:text-slate-900"
            >
              Evaluation Dashboard
            </button>
          </div>
        </footer>
      </div>
    </div>
  );
}
