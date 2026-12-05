import { History, MessageSquare, RefreshCw, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { ChatSessionSummary } from "@/types/api";

interface ChatHistoryViewProps {
  sessions: ChatSessionSummary[];
  loading: boolean;
  onRefresh: () => Promise<void>;
  onResumeSession: (session: ChatSessionSummary) => void;
  onDeleteSession: (session: ChatSessionSummary) => Promise<void>;
}

export function ChatHistoryView({
  sessions,
  loading,
  onRefresh,
  onResumeSession,
  onDeleteSession,
}: ChatHistoryViewProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Chat History
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Document-scoped conversational sessions persisted in FastAPI
            memory.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          disabled={loading}
          onClick={() => void onRefresh()}
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      <Card className="border-slate-200 bg-white shadow-none">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <History className="h-4 w-4 text-indigo-700" />
            Saved Sessions ({sessions.length})
          </CardTitle>
          <CardDescription className="text-xs">
            Resume any prior conversation with its exact document scope intact.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-2.5">
          {sessions.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/70 p-8 text-center text-sm text-slate-500">
              No saved chat sessions yet. Start a conversation to see history
              here.
            </div>
          ) : (
            sessions.map((sess) => (
              <div
                key={`${sess.session_id}-${sess.document_ids.join(",")}`}
                className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 p-4 transition hover:border-slate-300 sm:flex-row sm:items-center"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900">
                    {sess.title || "Untitled policy conversation"}
                  </p>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span className="font-mono text-[11px]">{sess.session_id}</span>
                    <span>· {sess.turn_count} messages</span>
                    <Badge variant="outline" className="text-[11px]">
                      {sess.document_ids.length === 0
                        ? "All Indexed Docs"
                        : `${sess.document_ids.length} Document(s)`}
                    </Badge>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => onResumeSession(sess)}
                  >
                    <MessageSquare className="h-3.5 w-3.5" />
                    Resume
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => void onDeleteSession(sess)}
                    className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
                    aria-label="Delete session"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
