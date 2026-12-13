import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Cpu,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Timer,
} from "lucide-react";
import { EmployeeLiveData, fetchJson, postJson } from "../api";
import { Lang, useT } from "../i18n";

const STATE_STYLES: Record<string, string> = {
  discovering: "bg-sky-500/10 text-sky-700 dark:text-sky-300 border-sky-500/30",
  verifying: "bg-indigo-500/10 text-indigo-700 dark:text-indigo-300 border-indigo-500/30",
  preparing: "bg-teal-500/10 text-teal-700 dark:text-teal-300 border-teal-500/30",
  reviewing: "bg-violet-500/10 text-violet-700 dark:text-violet-300 border-violet-500/30",
  correcting: "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/30",
  applying: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  awaiting_confirmation: "bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border-cyan-500/30",
  monitoring: "bg-slate-500/10 text-slate-700 dark:text-slate-300 border-slate-500/30",
  recovering: "bg-orange-500/10 text-orange-700 dark:text-orange-300 border-orange-500/30",
  waiting_for_quota: "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/30",
  applicant_action_required: "bg-rose-500/10 text-rose-700 dark:text-rose-300 border-rose-500/30",
};

function fmtTime(iso: string | null) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function EmployeeWidget({
  lang,
  defaultExpanded = false,
}: {
  lang: Lang;
  defaultExpanded?: boolean;
}) {
  const t = useT(lang);
  const qc = useQueryClient();
  const [expanded, setExpanded] = useState(defaultExpanded);

  const { data, isLoading, isError } = useQuery<EmployeeLiveData>({
    queryKey: ["employee-live"],
    queryFn: () => fetchJson<EmployeeLiveData>("/api/employee/live"),
    refetchInterval: 10000,
  });

  const controlMut = useMutation({
    mutationFn: (action: "pause" | "resume" | "tick") =>
      postJson("/api/employee/control", { action }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["employee-live"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["applications"] });
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-border bg-surface-elevated p-5 text-sm text-ink-muted">
        {t("loading")}
      </div>
    );
  }
  if (isError || !data) {
    return (
      <div className="rounded-xl border border-rose-500/30 bg-surface-elevated p-5 text-sm text-rose-600 dark:text-rose-400">
        {t("errorLoad")}
      </div>
    );
  }

  const progressPct = Math.min(
    100,
    Math.round((data.todays_completed_applications / Math.max(1, data.daily_target)) * 100)
  );
  const stateCls = STATE_STYLES[data.status] ?? STATE_STYLES.monitoring;

  return (
    <section
      aria-label={t("employeeWidgetTitle")}
      className="rounded-xl border border-border bg-surface-elevated shadow-sm"
    >
      {/* Top Header */}
      <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-ink">{data.employee_name}</h2>
              <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${stateCls}`}>
                <span className="h-1.5 w-1.5 rounded-full bg-current" />
                {t(`state_${data.status}`)}
              </span>
              {/* Explicitly distinguishes Timer Active vs Productive Work Active */}
              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                  data.timer_active
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                    : "border-border bg-surface-subtle text-ink-muted"
                }`}
              >
                <Timer className="h-3 w-3" />
                {data.timer_active ? t("timerActive") : t("timerInactive")}
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                  data.productive_work_active
                    ? "border-teal-500/40 bg-teal-500/10 text-teal-700 dark:text-teal-300"
                    : "border-border bg-surface-subtle text-ink-muted"
                }`}
              >
                <Activity className="h-3 w-3" />
                {data.productive_work_active ? t("productiveWork") : t("idleMonitoring")}
              </span>
            </div>
            <p className="mt-1 text-sm text-ink-secondary">{data.current_task}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={controlMut.isPending}
            onClick={() => controlMut.mutate("tick")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${controlMut.isPending ? "animate-spin" : ""}`} />
            {t("runTick")}
          </button>
          <button
            type="button"
            disabled={controlMut.isPending}
            onClick={() => controlMut.mutate(data.paused ? "resume" : "pause")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-subtle px-3 py-1.5 text-xs font-medium text-ink hover:bg-surface"
          >
            {data.paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
            {data.paused ? t("resumeWorker") : t("pauseWorker")}
          </button>
        </div>
      </div>

      {/* Real Telemetry Grid */}
      <div className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-border bg-surface-subtle/50 p-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">
            {t("dailyTarget")}
          </div>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="text-lg font-semibold text-ink">
              {data.todays_completed_applications} / {data.daily_target}
            </span>
            <span className="text-xs text-ink-muted">
              {data.staged_ready_applications} {t("stagedReady")}
            </span>
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-border">
            <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${progressPct}%` }} />
          </div>
        </div>

        <div className="rounded-lg border border-border bg-surface-subtle/50 p-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">
            {t("currentEmployer")} / {t("stage")}
          </div>
          <div className="mt-1 truncate text-sm font-semibold text-ink">
            {data.current_employer ?? "Multi-Employer Queue"}
          </div>
          <div className="mt-0.5 truncate text-xs text-ink-muted">
            {data.current_job_title ?? data.current_stage ?? "—"}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-surface-subtle/50 p-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">
            {t("queueSize")} & {t("aiQuota")}
          </div>
          <div className="mt-1 flex items-center justify-between text-sm font-semibold text-ink">
            <span>{data.queue_size}</span>
            <span className="inline-flex items-center gap-1 font-mono text-xs font-normal text-accent">
              <Cpu className="h-3.5 w-3.5" />
              {data.ai_quota_remaining_pct}% · Acct 2
            </span>
          </div>
          <div className="mt-0.5 flex items-center gap-1 text-xs text-ink-muted">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
            {t("backgroundHealth")}: {data.background_healthy ? t("healthy") : t("degraded")}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-surface-subtle/50 p-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">
            {t("lastHeartbeat")}
          </div>
          <div className="mt-1 flex items-center gap-1.5 font-mono text-xs font-medium text-ink">
            <Clock className="h-3.5 w-3.5 text-ink-muted" />
            {fmtTime(data.last_heartbeat_at)}
          </div>
          <div className="mt-1 truncate text-xs text-ink-muted">
            {t("nextAction")}: {data.next_scheduled_action ?? "—"}
          </div>
        </div>
      </div>

      {/* Last Success, Last Verified Submission & Current Blocker */}
      <div className="grid grid-cols-1 gap-3 border-t border-border px-4 py-3 text-xs md:grid-cols-3">
        <div className="flex items-start gap-2">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <div>
            <span className="font-medium text-ink">{t("lastSuccess")}: </span>
            <span className="text-ink-secondary">{data.last_successful_action ?? "—"}</span>
          </div>
        </div>
        <div className="flex items-start gap-2">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
          <div>
            <span className="font-medium text-ink">{t("lastSubmission")}: </span>
            <span className="text-ink-secondary">
              {data.last_verified_submission ?? "Awaiting applicant contact import for first live submit"}
            </span>
          </div>
        </div>
        {data.current_blocker && (
          <div className="flex items-start gap-2 text-rose-700 dark:text-rose-300">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <span className="font-medium">{t("blocker")}: </span>
              <span>{data.current_blocker}</span>
            </div>
          </div>
        )}
      </div>

      {/* Expandable Activity History with Real Timestamps & Evidence */}
      <div className="border-t border-border">
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          aria-expanded={expanded}
          className="flex w-full items-center justify-between px-4 py-2.5 text-xs font-medium text-ink-secondary hover:bg-surface-subtle/60"
        >
          <span>
            {t("expandHistory")} ({data.activity_history.length})
          </span>
          {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        <AnimatePresence initial={false}>
          {expanded && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.18 }}
              className="overflow-hidden border-t border-border"
            >
              <div className="max-h-72 divide-y divide-border overflow-y-auto px-4">
                {data.activity_history.length === 0 ? (
                  <p className="py-4 text-xs text-ink-muted">{t("noData")}</p>
                ) : (
                  data.activity_history.map((item) => (
                    <div key={item.id} className="flex flex-col gap-1 py-2.5 text-xs sm:flex-row sm:items-start sm:justify-between">
                      <div className="space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${STATE_STYLES[item.state] ?? STATE_STYLES.monitoring}`}>
                            {t(`state_${item.state}`)}
                          </span>
                          {item.employer && <span className="font-semibold text-ink">{item.employer}</span>}
                          {item.job_title && <span className="text-ink-muted">· {item.job_title}</span>}
                        </div>
                        <p className="text-ink-secondary">{item.action}</p>
                      </div>
                      <span className="shrink-0 font-mono text-[11px] text-ink-muted">
                        {fmtTime(item.timestamp)}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </section>
  );
}
