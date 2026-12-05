import {
  BarChart3,
  FileText,
  History,
  LayoutDashboard,
  MessageSquarePlus,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";

import type { HealthResponse } from "@/types/api";
import { cn } from "@/lib/utils";

export type AppSection =
  | "overview"
  | "chat"
  | "documents"
  | "history"
  | "evaluation"
  | "settings";

interface SidebarProps {
  activeSection: AppSection;
  onSelectSection: (section: AppSection) => void;
  onNewChat: () => void;
  onGoLanding: () => void;
  health: HealthResponse | null;
  selectedDocCount: number;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS: Array<{
  id: AppSection;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "overview", label: "Dashboard", icon: LayoutDashboard },
  { id: "documents", label: "Documents", icon: FileText },
  { id: "history", label: "Chat History", icon: History },
  { id: "evaluation", label: "Evaluation Dashboard", icon: BarChart3 },
  { id: "settings", label: "Settings", icon: Settings },
];

export function Sidebar({
  activeSection,
  onSelectSection,
  onNewChat,
  onGoLanding,
  health,
  selectedDocCount,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const sidebarBody = (
    <div className="flex h-full flex-col border-r border-slate-200/70 bg-white/75 backdrop-blur-md">
      {/* Brand Header */}
      <div className="flex items-center justify-between border-b border-slate-200/60 px-4 py-3.5">
        <button
          type="button"
          onClick={onGoLanding}
          className="flex items-center gap-2.5 text-left transition hover:opacity-80"
          title="Return to landing page"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-slate-950 text-white shadow-2xs">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-slate-950">
              PolicyPilot
            </p>
            <p className="text-[11px] text-slate-500">Policy Intelligence</p>
          </div>
        </button>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 lg:hidden"
          aria-label="Close sidebar"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* New Chat Action */}
      <div className="p-3">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className={cn(
            "flex w-full items-center justify-center gap-2 rounded-full px-3.5 py-2 text-sm font-medium transition",
            activeSection === "chat"
              ? "bg-slate-950 text-white shadow-sm hover:bg-slate-800"
              : "bg-slate-900 text-white shadow-sm hover:bg-slate-800"
          )}
        >
          <MessageSquarePlus className="h-4 w-4" />
          New Chat
        </button>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 space-y-1 px-2.5 py-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onSelectSection(item.id);
                onCloseMobile();
              }}
              className={cn(
                "flex w-full items-center gap-2.5 rounded-full px-3.5 py-2 text-sm transition",
                isActive
                  ? "bg-white font-semibold text-slate-950 shadow-2xs ring-1 ring-slate-200/80"
                  : "text-slate-600 hover:bg-white/70 hover:text-slate-900"
              )}
            >
              <Icon
                className={cn(
                  "h-4 w-4 shrink-0",
                  isActive ? "text-indigo-600" : "text-slate-400"
                )}
              />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* System Readiness Footer */}
      <div className="border-t border-slate-200/80 p-3.5 text-xs">
        <div className="rounded-lg border border-slate-200 bg-slate-50/80 p-2.5">
          <div className="flex items-center justify-between">
            <span className="font-medium text-slate-700">FastAPI Backend</span>
            <span className="inline-flex items-center gap-1 text-[11px] font-medium">
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  health?.status === "ok" ? "bg-emerald-500" : "bg-amber-500"
                )}
              />
              {health?.status === "ok" ? "Connected" : "Offline"}
            </span>
          </div>
          <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
            <span>Active Docs Scope</span>
            <span className="font-mono font-medium text-slate-700">
              {selectedDocCount === 0 ? "All Indexed" : `${selectedDocCount} selected`}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
            <span>Gemini LLM</span>
            <span
              className={cn(
                "font-medium",
                health?.gemini_configured ? "text-emerald-700" : "text-amber-700"
              )}
            >
              {health?.gemini_configured ? "Configured" : "Key Missing"}
            </span>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarBody}</aside>

      {/* Mobile overlay drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/30 backdrop-blur-[1px]"
            onClick={onCloseMobile}
          />
          <div className="relative z-50 w-64 max-w-[85vw]">{sidebarBody}</div>
        </div>
      )}
    </>
  );
}
