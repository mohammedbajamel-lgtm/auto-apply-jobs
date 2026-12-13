import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ColumnDef } from "@tanstack/react-table";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertCircle,
  Award,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  Globe,
  HardDrive,
  Lock,
  Mail,
  Shield,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { fetchJson, postJson } from "../api";
import { Lang, useT } from "../i18n";
import { DataTable } from "./DataTable";
import { EmployeeWidget } from "./EmployeeWidget";

const CHART_COLORS = ["#0f766e", "#0284c7", "#4f46e5", "#d97706", "#059669", "#64748b"];

function Badge({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "success" | "warn" | "danger" | "info";
}) {
  const cls = {
    neutral: "border-border bg-surface-subtle text-ink-secondary",
    success: "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
    warn: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
    danger: "border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300",
    info: "border-sky-500/30 bg-sky-500/10 text-sky-700 dark:text-sky-300",
  }[tone];
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${cls}`}>
      {children}
    </span>
  );
}

function KpiCard({ label, value, sub }: { label: string; value: string | number; sub?: string }) {
  return (
    <div className="rounded-xl border border-border bg-surface-elevated p-4">
      <div className="text-xs font-medium text-ink-muted">{label}</div>
      <div className="mt-1.5 text-2xl font-semibold tracking-tight text-ink">{value}</div>
      {sub && <div className="mt-1 text-xs text-ink-muted">{sub}</div>}
    </div>
  );
}

/* 1. OVERVIEW */
export function OverviewView({
  lang,
  onNavigate,
}: {
  lang: Lang;
  onNavigate: (tab: string) => void;
}) {
  const t = useT(lang);
  const { data, isLoading, isError } = useQuery<any>({
    queryKey: ["overview"],
    queryFn: () => fetchJson("/api/overview"),
    refetchInterval: 15000,
  });

  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;
  if (isError || !data) return <div className="text-sm text-rose-600">{t("errorLoad")}</div>;

  const k = data.kpis;
  return (
    <div className="space-y-6">
      <EmployeeWidget lang={lang} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
        <KpiCard label={t("liveSubmissions")} value={k.live_submitted_total} sub={`Today: ${k.live_submitted_today} / ${k.daily_target}`} />
        <KpiCard label={t("stagedReady")} value={k.ready_to_submit_packages} sub={`${k.documents_qa_passed}/${k.documents_generated} QA PDFs`} />
        <KpiCard label={t("eligibleJobs")} value={k.eligible_opportunities} sub={`${k.total_opportunities} total discovered`} />
        <KpiCard label={t("interviews")} value={k.interviews} sub={`${k.offers} ${t("offers")}`} />
        <KpiCard label={t("recruiterReplies")} value={k.recruiter_messages} sub={`Gmail: ${k.gmail_status}`} />
        <KpiCard label={t("actionRequired")} value={k.action_required_count} sub="Applicant-only gates" />
      </div>

      <div className="rounded-xl border border-border bg-surface-elevated">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h3 className="text-sm font-semibold text-ink">Top Priority Eligible Vacancies</h3>
          <button
            type="button"
            onClick={() => onNavigate("discovery")}
            className="text-xs font-medium text-accent hover:underline"
          >
            View all →
          </button>
        </div>
        <div className="divide-y divide-border">
          {(data.top_priorities || []).map((o: any) => (
            <div key={o.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="font-medium text-ink">{o.title}</div>
                <div className="text-xs text-ink-muted">
                  {o.company} · {o.country} ({o.region}) · ATS: {o.ats_type}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="success">Score {o.eligibility_score}</Badge>
                <Badge tone={o.application_status === "ready_to_submit" ? "info" : "neutral"}>
                  {o.application_status}
                </Badge>
                <a
                  href={o.official_apply_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs font-medium text-ink hover:bg-surface-subtle"
                >
                  {t("officialLink")}
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* 2. APPLICATIONS */
export function ApplicationsView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const [statusFilter, setStatusFilter] = useState("");
  const { data = [], isLoading } = useQuery<any[]>({
    queryKey: ["applications", statusFilter],
    queryFn: () => fetchJson(`/api/applications${statusFilter ? `?status=${statusFilter}` : ""}`),
  });

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      { accessorKey: "company", header: "Company", cell: ({ getValue }) => <span className="font-medium text-ink">{String(getValue())}</span> },
      { accessorKey: "job_title", header: "Job Title" },
      { accessorKey: "location", header: "Location" },
      { accessorKey: "salary", header: "Salary" },
      {
        accessorKey: "sponsorship",
        header: "Sponsorship",
        cell: ({ getValue }) => {
          const v = String(getValue());
          return <Badge tone={v === "sponsored" || v === "remote_no_visa_needed" ? "success" : "neutral"}>{v}</Badge>;
        },
      },
      { accessorKey: "submission_channel", header: "Channel" },
      {
        accessorKey: "status",
        header: "Stage",
        cell: ({ row }) => {
          const st = row.original.status;
          const tone = st === "submitted" || st === "offer" ? "success" : st === "ready_to_submit" ? "info" : st === "blocked" ? "danger" : "warn";
          return <Badge tone={tone}>{st}</Badge>;
        },
      },
      {
        id: "evidence",
        header: "Evidence & Docs",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex flex-wrap items-center gap-1.5">
            {row.original.cv_document_id && (
              <a
                href={`/api/documents/${row.original.cv_document_id}/download`}
                className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 text-xs text-accent hover:bg-surface-subtle"
              >
                <Download className="h-3 w-3" /> CV
              </a>
            )}
            {row.original.cover_letter_document_id && (
              <a
                href={`/api/documents/${row.original.cover_letter_document_id}/download`}
                className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 text-xs text-accent hover:bg-surface-subtle"
              >
                <Download className="h-3 w-3" /> CL
              </a>
            )}
            <a
              href={row.original.official_apply_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 text-xs text-ink-secondary hover:bg-surface-subtle"
            >
              <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        ),
      },
    ],
    []
  );

  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  return (
    <DataTable
      data={data}
      columns={columns}
      searchPlaceholder={t("searchPlaceholder")}
      emptyText={t("noData")}
      filterSlot={
        <select
          aria-label="Filter by stage"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-border bg-surface-elevated px-3 py-2 text-xs text-ink"
        >
          <option value="">All stages</option>
          <option value="ready_to_submit">Ready to Submit</option>
          <option value="submitted">Submitted</option>
          <option value="interview">Interview</option>
          <option value="offer">Offer</option>
          <option value="rejected">Rejected</option>
        </select>
      }
    />
  );
}

/* 3. JOB DISCOVERY */
export function DiscoveryView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const [eligFilter, setEligFilter] = useState("");
  const [regionFilter, setRegionFilter] = useState("");
  const { data = [], isLoading } = useQuery<any[]>({
    queryKey: ["opportunities", eligFilter, regionFilter],
    queryFn: () => {
      const p = new URLSearchParams();
      if (eligFilter) p.set("eligibility", eligFilter);
      if (regionFilter) p.set("region", regionFilter);
      return fetchJson(`/api/opportunities?${p.toString()}`);
    },
  });

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      { accessorKey: "company", header: "Company", cell: ({ getValue }) => <span className="font-medium text-ink">{String(getValue())}</span> },
      { accessorKey: "title", header: "Role" },
      { accessorKey: "country", header: "Country" },
      { accessorKey: "job_category", header: "Category" },
      {
        accessorKey: "eligibility_status",
        header: "Eligibility",
        cell: ({ row }) => {
          const s = row.original.eligibility_status;
          return (
            <Badge tone={s === "eligible" ? "success" : s === "stretch" ? "warn" : "danger"}>
              {s} ({row.original.eligibility_score})
            </Badge>
          );
        },
      },
      { accessorKey: "ats_type", header: "ATS" },
      {
        id: "link",
        header: "Official Source",
        enableSorting: false,
        cell: ({ row }) => (
          <a
            href={row.original.official_apply_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
          >
            {t("officialLink")}
            <ExternalLink className="h-3 w-3" />
          </a>
        ),
      },
    ],
    [t]
  );

  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  return (
    <DataTable
      data={data}
      columns={columns}
      searchPlaceholder={t("searchPlaceholder")}
      emptyText={t("noData")}
      filterSlot={
        <>
          <select
            aria-label="Filter by eligibility"
            value={eligFilter}
            onChange={(e) => setEligFilter(e.target.value)}
            className="rounded-lg border border-border bg-surface-elevated px-3 py-2 text-xs text-ink"
          >
            <option value="">All eligibility</option>
            <option value="eligible">Eligible</option>
            <option value="stretch">Stretch</option>
            <option value="ineligible">Ineligible</option>
          </select>
          <select
            aria-label="Filter by region"
            value={regionFilter}
            onChange={(e) => setRegionFilter(e.target.value)}
            className="rounded-lg border border-border bg-surface-elevated px-3 py-2 text-xs text-ink"
          >
            <option value="">All regions</option>
            <option value="Europe">Europe</option>
            <option value="GCC">GCC / Saudi</option>
            <option value="Remote">Remote</option>
            <option value="International">International</option>
          </select>
        </>
      }
    />
  );
}

/* 4. COMPANIES */
export function CompaniesView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const { data = [], isLoading } = useQuery<any[]>({
    queryKey: ["companies"],
    queryFn: () => fetchJson("/api/companies"),
  });

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      { accessorKey: "name", header: "Employer", cell: ({ getValue }) => <span className="font-medium text-ink">{String(getValue())}</span> },
      { accessorKey: "industry", header: "Industry" },
      { accessorKey: "country", header: "Primary Location" },
      { accessorKey: "ats_type", header: "ATS Platform", cell: ({ getValue }) => <Badge tone="info">{String(getValue())}</Badge> },
      { accessorKey: "legitimacy_status", header: "Legitimacy", cell: ({ getValue }) => <Badge tone="success">{String(getValue())}</Badge> },
      { accessorKey: "opportunities_count", header: "Vacancies" },
      { accessorKey: "applications_count", header: "Applications" },
      {
        id: "portal",
        header: "Career Portal",
        enableSorting: false,
        cell: ({ row }) =>
          row.original.career_portal_url ? (
            <a href={row.original.career_portal_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
              Portal <ExternalLink className="h-3 w-3" />
            </a>
          ) : (
            "—"
          ),
      },
    ],
    []
  );

  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;
  return <DataTable data={data} columns={columns} searchPlaceholder={t("searchPlaceholder")} emptyText={t("noData")} />;
}

/* 5. RECRUITMENT ACCOUNTS */
export function AccountsView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const { data, isLoading } = useQuery<any>({
    queryKey: ["accounts"],
    queryFn: () => fetchJson("/api/accounts"),
  });
  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-start gap-3 rounded-xl border border-border bg-surface-elevated p-4 text-xs text-ink-secondary">
        <Lock className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p>{t("passwordsNeverShown")}</p>
      </div>

      <div className="rounded-xl border border-border bg-surface-elevated">
        <div className="border-b border-border px-4 py-3 text-sm font-semibold text-ink">
          Registered Recruitment Accounts ({(data?.accounts || []).length})
        </div>
        {(data?.accounts || []).length === 0 ? (
          <div className="p-6 text-sm text-ink-muted">
            No third-party portal accounts registered yet. Accounts will appear here automatically with masked email & session health once applicant contact credentials are imported and portal registration runs.
          </div>
        ) : (
          <div className="divide-y divide-border">
            {data.accounts.map((a: any) => (
              <div key={a.id} className="flex items-center justify-between px-4 py-3 text-sm">
                <div>
                  <div className="font-medium text-ink">{a.portal_name}</div>
                  <div className="text-xs text-ink-muted">{a.portal_domain} · {a.account_email_masked}</div>
                </div>
                <Badge tone={a.session_health === "active" ? "success" : "warn"}>{a.session_health}</Badge>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-border bg-surface-elevated">
        <div className="border-b border-border px-4 py-3 text-sm font-semibold text-ink">
          Supported ATS Workflows & Reusable Field Mappings ({(data?.supported_ats_workflows || []).length})
        </div>
        <div className="grid grid-cols-1 gap-3 p-4 sm:grid-cols-2 lg:grid-cols-3">
          {(data?.supported_ats_workflows || []).map((m: any) => (
            <div key={m.portal_domain} className="rounded-lg border border-border bg-surface-subtle/50 p-3">
              <div className="flex items-center justify-between">
                <span className="font-medium text-ink">{m.ats_type}</span>
                <Badge tone={m.permitted_route_verified ? "success" : "neutral"}>
                  {m.permitted_route_verified ? "Verified" : "Per-Employer Gate"}
                </Badge>
              </div>
              <div className="mt-1 font-mono text-xs text-ink-muted">{m.portal_domain}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* 6. PROFESSIONAL PROFILE */
export function ProfileView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const qc = useQueryClient();
  const { data, isLoading } = useQuery<any>({
    queryKey: ["profile"],
    queryFn: () => fetchJson("/api/profile"),
  });
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [savedMsg, setSavedMsg] = useState("");

  const saveMut = useMutation({
    mutationFn: () => postJson("/api/profile/contact", { email: email || null, phone: phone || null }),
    onSuccess: () => {
      setSavedMsg(t("contactSaved"));
      qc.invalidateQueries({ queryKey: ["profile"] });
      qc.invalidateQueries({ queryKey: ["action-required"] });
    },
  });

  if (isLoading || !data) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-border bg-surface-elevated p-5">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-ink">{data.full_name}</h2>
            <p className="text-sm font-medium text-accent">{data.headline}</p>
            <p className="mt-1 text-xs text-ink-muted">
              {data.current_location} · Nationality: {data.nationality} · Email:{" "}
              {data.contact?.email || "Not imported yet"} · Phone:{" "}
              {data.contact?.phone_masked || "Not imported yet"}
            </p>
          </div>
          <div className="flex gap-2">
            <a href={data.contact?.linkedin_url} target="_blank" rel="noreferrer" className="rounded-lg border border-border px-3 py-1.5 text-xs font-medium text-ink hover:bg-surface-subtle">
              LinkedIn
            </a>
            <a href={data.contact?.github_url} target="_blank" rel="noreferrer" className="rounded-lg border border-border px-3 py-1.5 text-xs font-medium text-ink hover:bg-surface-subtle">
              GitHub
            </a>
          </div>
        </div>

        {/* Secure Local Encrypted Vault Contact Import */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveMut.mutate();
          }}
          className="mt-4 grid grid-cols-1 gap-3 border-t border-border pt-4 sm:grid-cols-3"
        >
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Applicant email (encrypted locally)"
            aria-label="Applicant email"
            className="rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
          />
          <input
            type="tel"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="Applicant phone (+60...)"
            aria-label="Applicant phone"
            className="rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
          />
          <button
            type="submit"
            disabled={saveMut.isPending}
            className="rounded-lg bg-accent px-4 py-2 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            {t("saveContact")}
          </button>
        </form>
        {savedMsg && <p className="mt-2 text-xs text-emerald-600 dark:text-emerald-400">{savedMsg}</p>}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-border bg-surface-elevated p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Award className="h-4 w-4 text-accent" /> Active Certifications ({data.active_certifications?.length || 0})
          </h3>
          <ul className="mt-3 space-y-2 text-xs">
            {(data.active_certifications || []).map((c: any) => (
              <li key={c.name} className="flex items-center justify-between rounded-lg border border-border bg-surface-subtle/50 px-3 py-2">
                <span className="font-medium text-ink">{c.name}</span>
                <Badge tone="success">{c.category}</Badge>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl border border-border bg-surface-elevated p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Globe className="h-4 w-4 text-accent" /> Regional CV Positioning Strategies
          </h3>
          <div className="mt-3 space-y-3 text-xs">
            {Object.entries(data.country_cv_strategies || {}).map(([key, strat]: [string, any]) => (
              <div key={key} className="rounded-lg border border-border bg-surface-subtle/50 p-3">
                <div className="font-semibold text-ink">{strat.label}</div>
                <ul className="mt-1.5 list-disc space-y-1 ps-4 text-ink-secondary">
                  {(strat.emphasis || []).slice(0, 3).map((pt: string, i: number) => (
                    <li key={i}>{pt}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      </div>

      {(data.platform_optimization_status || []).length > 0 && (
        <div className="rounded-xl border border-border bg-surface-elevated p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <ShieldCheck className="h-4 w-4 text-accent" /> Platform Optimization Status (Audited vs Prepared vs Applied vs Verified)
          </h3>
          <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
            {(data.platform_optimization_status || []).map((plat: any) => (
              <div key={plat.platform} className="rounded-lg border border-border bg-surface-subtle/40 p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">{plat.platform}</span>
                  <Badge
                    tone={
                      plat.status === "changes_verified"
                        ? "success"
                        : plat.status === "changes_applied"
                          ? "info"
                          : plat.status === "improvements_prepared"
                            ? "warn"
                            : "neutral"
                    }
                  >
                    {plat.status}
                  </Badge>
                </div>
                <p className="mt-1 text-[11px] font-mono text-ink-muted break-all">{plat.url}</p>
                <p className="mt-1.5 text-ink-secondary">{plat.note}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="rounded-xl border border-border bg-surface-elevated p-5">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
          <Sparkles className="h-4 w-4 text-accent" /> Profile Optimization Recommendations (Zero Fabrication)
        </h3>
        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
          {(data.optimization_recommendations || []).map((rec: any) => (
            <div key={rec.area} className="rounded-lg border border-border bg-surface-subtle/40 p-3 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-ink">{rec.area}</span>
                <div className="flex items-center gap-1.5">
                  {rec.status && <Badge tone="neutral">{rec.status}</Badge>}
                  <Badge tone={rec.priority === "critical" ? "danger" : rec.priority === "high" ? "warn" : "info"}>
                    {rec.priority}
                  </Badge>
                </div>
              </div>
              <p className="mt-1.5 text-ink-muted">{rec.current_gap}</p>
              <p className="mt-1 text-ink-secondary">{rec.action}</p>
            </div>
          ))}
        </div>
      </div>

      <V3OnboardingPanel />
    </div>
  );
}

function V3OnboardingPanel() {
  const qc = useQueryClient();
  const [cvFolder, setCvFolder] = useState("/home/agy/workspaces/ChatGPT-Root/Projects/Auto_apply_jobs/Applicant_Import/CVs/");
  const [credly, setCredly] = useState("");
  const [notice, setNotice] = useState("");
  const [avail, setAvail] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const { data: v3 } = useQuery<any>({
    queryKey: ["v3-onboarding"],
    queryFn: () => fetchJson("/api/v3/onboarding"),
  });
  const { data: salData } = useQuery<any>({
    queryKey: ["v3-salary"],
    queryFn: () => fetchJson("/api/v3/salary-intelligence"),
  });

  const importMut = useMutation({
    mutationFn: () => postJson("/api/v3/onboarding/import-cvs", { folder_path: cvFolder }),
    onSuccess: (res: any) => {
      setStatusMsg(`Imported ${res.total_files_analyzed} CVs (${res.unique_content_files} unique) into CV Intelligence Library.`);
      qc.invalidateQueries({ queryKey: ["v3-onboarding"] });
    },
    onError: (err: any) => setStatusMsg(`CV Import: ${String(err)}`),
  });

  const prefMut = useMutation({
    mutationFn: () =>
      postJson("/api/v3/onboarding/preferences", {
        credly_url: credly || undefined,
        notice_period: notice || undefined,
        interview_availability: avail || undefined,
      }),
    onSuccess: () => {
      setStatusMsg("Saved standing V3 onboarding preferences to encrypted local vault.");
      qc.invalidateQueries({ queryKey: ["v3-onboarding"] });
    },
  });

  if (!v3) return null;
  return (
    <div className="space-y-4 rounded-xl border border-accent/30 bg-surface-elevated p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-ink">
          V3 Secure Onboarding Center · CV Intelligence Library & Country Salary Benchmarks
        </h3>
        <Badge tone="info">
          Target: {v3.throughput_objectives?.daily_application_target}–{v3.throughput_objectives?.stretch_daily_target}+ / day (No Hard Cap)
        </Badge>
      </div>
      {statusMsg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-xs text-emerald-700 dark:text-emerald-300">
          {statusMsg}
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="space-y-2 rounded-lg border border-border bg-surface-subtle/40 p-3 text-xs">
          <div className="font-semibold text-ink">
            1. Import Existing 50+ CV Collection (Read-Only · {v3.cv_intelligence_summary?.total_files_analyzed || 0} analyzed · {v3.cv_intelligence_summary?.canonical_variants_count || 18} canonical variants)
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              value={cvFolder}
              onChange={(e) => setCvFolder(e.target.value)}
              className="flex-1 rounded border border-border bg-surface-elevated px-2.5 py-1.5 font-mono text-[11px] text-ink"
            />
            <button
              type="button"
              onClick={() => importMut.mutate()}
              disabled={importMut.isPending}
              className="rounded bg-accent px-3 py-1.5 font-medium text-white hover:opacity-90 disabled:opacity-50"
            >
              {importMut.isPending ? "Importing..." : "Import CVs"}
            </button>
          </div>
        </div>

        <div className="space-y-2 rounded-lg border border-border bg-surface-subtle/40 p-3 text-xs">
          <div className="font-semibold text-ink">2. Standing Preferences (Encrypted Local Vault)</div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <input
              type="text"
              value={credly}
              onChange={(e) => setCredly(e.target.value)}
              placeholder="Credly URL"
              className="rounded border border-border bg-surface-elevated px-2 py-1 text-[11px] text-ink"
            />
            <input
              type="text"
              value={notice}
              onChange={(e) => setNotice(e.target.value)}
              placeholder="Notice period (e.g. Immediate)"
              className="rounded border border-border bg-surface-elevated px-2 py-1 text-[11px] text-ink"
            />
            <input
              type="text"
              value={avail}
              onChange={(e) => setAvail(e.target.value)}
              placeholder="Interview hours (MYT)"
              className="rounded border border-border bg-surface-elevated px-2 py-1 text-[11px] text-ink"
            />
          </div>
          <button
            type="button"
            onClick={() => prefMut.mutate()}
            disabled={prefMut.isPending}
            className="rounded bg-accent px-3 py-1 font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            Save Standing Preferences
          </button>
        </div>
      </div>

      {(salData?.benchmarks || []).length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold text-ink">Country-Specific Salary Intelligence (Mid-Level Cloud Security / AWS Benchmarks)</div>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
            {(salData.benchmarks || []).slice(0, 10).map((b: any) => (
              <div key={b.country} className="rounded border border-border bg-surface-subtle/40 p-2 text-[11px]">
                <div className="font-semibold text-ink">{b.country}</div>
                <div className="font-mono text-accent">{b.bands?.mid_level?.negotiation_range}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/* 7. DOCUMENTS */
export function DocumentsView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const { data = [], isLoading } = useQuery<any[]>({
    queryKey: ["documents"],
    queryFn: () => fetchJson("/api/documents"),
  });

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      {
        accessorKey: "doc_type",
        header: "Type",
        cell: ({ getValue }) => <Badge tone={getValue() === "cv" ? "info" : "neutral"}>{String(getValue()).toUpperCase()}</Badge>,
      },
      { accessorKey: "title", header: "Document", cell: ({ getValue }) => <span className="font-medium text-ink">{String(getValue())}</span> },
      { accessorKey: "version", header: "Ver", cell: ({ getValue }) => `v${getValue()}` },
      { accessorKey: "country_strategy", header: "Strategy" },
      {
        accessorKey: "qa_score",
        header: "Auto-QA",
        cell: ({ row }) => (
          <Badge tone={row.original.qa_passed ? "success" : "danger"}>
            {row.original.qa_score}/100 {row.original.qa_passed ? "PASS" : "FAIL"}
          </Badge>
        ),
      },
      {
        accessorKey: "sha256",
        header: "SHA-256",
        cell: ({ getValue }) => <span className="font-mono text-xs">{String(getValue()).slice(0, 12)}…</span>,
      },
      {
        id: "download",
        header: "Secure Access",
        enableSorting: false,
        cell: ({ row }) => (
          <a
            href={row.original.download_url}
            className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs font-medium text-accent hover:bg-surface-subtle"
          >
            <FileText className="h-3.5 w-3.5" />
            {t("downloadPdf")} ({row.original.page_count}p)
          </a>
        ),
      },
    ],
    [t]
  );

  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;
  return <DataTable data={data} columns={columns} searchPlaceholder={t("searchPlaceholder")} emptyText={t("noData")} />;
}

/* 8. RECRUITER INBOX */
export function InboxView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const { data, isLoading } = useQuery<any>({
    queryKey: ["inbox"],
    queryFn: () => fetchJson("/api/inbox"),
  });
  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3 rounded-xl border border-border bg-surface-elevated p-4 text-xs">
        <Mail className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <div>
          <div className="font-semibold text-ink">Gmail Integration Status: {data?.gmail_oauth?.status}</div>
          <p className="mt-0.5 text-ink-muted">{data?.gmail_oauth?.detail}</p>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-surface-elevated">
        <div className="border-b border-border px-4 py-3 text-sm font-semibold text-ink">
          Correlated Recruiter Messages ({(data?.messages || []).length})
        </div>
        {(data?.messages || []).length === 0 ? (
          <div className="p-6 text-sm text-ink-muted">
            No correlated recruiter emails yet. Once Gmail Desktop OAuth is authorized, interview invitations, assessments, offers, rejections, and confirmations will sync automatically here.
          </div>
        ) : (
          <div className="divide-y divide-border">
            {data.messages.map((m: any) => (
              <div key={m.id} className="flex flex-col gap-1 px-4 py-3 text-sm sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="font-medium text-ink">{m.subject}</div>
                  <div className="text-xs text-ink-muted">{m.sender_email}</div>
                  <p className="mt-1 text-xs text-ink-secondary">{m.snippet}</p>
                </div>
                <Badge tone={m.classification === "offer" || m.classification === "interview" ? "success" : m.classification === "rejection" ? "danger" : "info"}>
                  {m.classification}
                </Badge>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/* 9. EMPLOYEE CONTROL CENTER */
export function EmployeeControlView({ lang }: { lang: Lang }) {
  return (
    <div className="space-y-6">
      <EmployeeWidget lang={lang} defaultExpanded={true} />
    </div>
  );
}

/* 10. ANALYTICS */
export function AnalyticsView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const { data, isLoading } = useQuery<any>({
    queryKey: ["analytics"],
    queryFn: () => fetchJson("/api/analytics"),
  });
  if (isLoading || !data) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  const conv = data.conversion;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Discovered → Eligible" value={`${conv.eligible} / ${conv.discovered}`} sub="Official ATS feeds" />
        <KpiCard label="Prepared Packages" value={conv.prepared} sub="QA-verified PDFs" />
        <KpiCard label="Response Rate" value={`${conv.response_rate_pct}%`} sub={`${conv.recruiter_replies} replies / ${conv.live_submitted} live`} />
        <KpiCard label="Interview Conversion" value={`${conv.interview_rate_pct}%`} sub={`${conv.interviews} interviews`} />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-border bg-surface-elevated p-4">
          <h3 className="mb-3 text-sm font-semibold text-ink">7-Day Pipeline Activity</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.trend_7d}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <Tooltip />
                <Area type="monotone" dataKey="discovered" stroke="#0284c7" fill="#0284c7" fillOpacity={0.14} name="Discovered" />
                <Area type="monotone" dataKey="prepared" stroke="#0f766e" fill="#0f766e" fillOpacity={0.22} name="Prepared" />
                <Area type="monotone" dataKey="submitted" stroke="#059669" fill="#059669" fillOpacity={0.28} name="Submitted" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-surface-elevated p-4">
          <h3 className="mb-3 text-sm font-semibold text-ink">Country Distribution</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_country} layout="vertical" margin={{ left: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <YAxis type="category" dataKey="name" width={100} tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <Tooltip />
                <Bar dataKey="value" radius={[0, 6, 6, 0]}>
                  {(data.by_country || []).map((_: any, i: number) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-surface-elevated p-4">
          <h3 className="mb-3 text-sm font-semibold text-ink">Job Category Distribution</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_category}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <Tooltip />
                <Bar dataKey="value" fill="#0f766e" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-surface-elevated p-4">
          <h3 className="mb-3 text-sm font-semibold text-ink">Submission Channels / ATS Ecosystems</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_channel}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--ink-muted)" }} />
                <Tooltip />
                <Bar dataKey="value" fill="#4f46e5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}

/* 11. ACTION REQUIRED */
export function ActionRequiredView({
  lang,
  onNavigate,
}: {
  lang: Lang;
  onNavigate: (tab: string) => void;
}) {
  const t = useT(lang);
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [confirmRef, setConfirmRef] = useState("");
  const [confirmMsg, setConfirmMsg] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const { data = [], isLoading } = useQuery<any[]>({
    queryKey: ["action-required"],
    queryFn: () => fetchJson("/api/action-required"),
  });

  const { data: handoff, isLoading: loadingHandoff } = useQuery<any>({
    queryKey: ["handoff", selectedId],
    queryFn: () => fetchJson(`/api/action-required/${selectedId}/handoff`),
    enabled: selectedId !== null,
  });

  const confirmMut = useMutation({
    mutationFn: ({ id, confirmation_id }: { id: number; confirmation_id: string }) =>
      postJson(`/api/action-required/${id}/confirm-submitted`, { confirmation_id }),
    onSuccess: (res: any) => {
      setConfirmMsg(`Reconciled live submission (Receipt: ${res.official_confirmation_id}).`);
      setConfirmRef("");
      setSelectedId(null);
      qc.invalidateQueries({ queryKey: ["action-required"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: any) => setConfirmMsg(`Confirmation failed: ${String(err)}`),
  });

  const copyField = (k: string, val: string) => {
    navigator.clipboard?.writeText(val);
    setCopiedKey(k);
    setTimeout(() => setCopiedKey(null), 1500);
  };

  if (isLoading) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-border bg-surface-elevated p-4 text-xs text-ink-secondary">
        {t("onlyGenuineActions")}
      </div>

      {confirmMsg && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-300">
          {confirmMsg}
        </div>
      )}

      {data.length === 0 ? (
        <div className="flex items-center gap-3 rounded-xl border border-emerald-500/30 bg-surface-elevated p-6 text-sm text-emerald-700 dark:text-emerald-300">
          <CheckCircle2 className="h-5 w-5" />
          <span>{t("allClearActions")}</span>
        </div>
      ) : (
        <div className="space-y-3">
          {data.map((item) => (
            <div key={item.id} className="rounded-xl border border-rose-500/30 bg-surface-elevated p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 text-rose-600 dark:text-rose-400" />
                  <h3 className="text-sm font-semibold text-ink">{item.title}</h3>
                </div>
                <Badge tone={item.priority === "critical" ? "danger" : "warn"}>{item.category}</Badge>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-ink-secondary">{item.description}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {item.item_key === "global:applicant_contact_verification" && (
                  <button
                    type="button"
                    onClick={() => onNavigate("profile")}
                    className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
                  >
                    Open Professional Profile Vault →
                  </button>
                )}
                {item.application_id && (
                  <button
                    type="button"
                    onClick={() => setSelectedId(selectedId === item.id ? null : item.id)}
                    className="rounded-lg border border-accent bg-accent/10 px-3 py-1.5 text-xs font-medium text-accent hover:bg-accent/20"
                  >
                    {selectedId === item.id ? "Close Workstation Handoff" : "Open Workstation CAPTCHA Handoff →"}
                  </button>
                )}
              </div>

              {selectedId === item.id && (
                <div className="mt-4 space-y-3 rounded-lg border border-border bg-surface-subtle/50 p-4 text-xs">
                  {loadingHandoff || !handoff ? (
                    <div className="text-ink-muted">Loading verified handoff bundle...</div>
                  ) : (
                    <>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-ink">
                          Workstation Interactive Handoff · {handoff.company} ({handoff.ats_type})
                        </span>
                        {handoff.official_apply_url && (
                          <a
                            href={handoff.official_apply_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-lg bg-accent px-3 py-1.5 font-medium text-white hover:opacity-90"
                          >
                            Open Official Employer Portal <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>

                      <div className="flex flex-wrap gap-2">
                        {handoff.documents?.cv && (
                          <a
                            href={handoff.documents.cv.download_url}
                            download
                            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-elevated px-3 py-1.5 font-medium text-ink hover:border-accent"
                          >
                            <Download className="h-3.5 w-3.5 text-accent" />
                            Download Verified CV PDF (QA {handoff.documents.cv.qa_score})
                          </a>
                        )}
                        {handoff.documents?.cover_letter && (
                          <a
                            href={handoff.documents.cover_letter.download_url}
                            download
                            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-elevated px-3 py-1.5 font-medium text-ink hover:border-accent"
                          >
                            <Download className="h-3.5 w-3.5 text-accent" />
                            Download Cover Letter PDF (QA {handoff.documents.cover_letter.qa_score})
                          </a>
                        )}
                      </div>

                      <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                        {Object.entries(handoff.copy_ready_applicant_fields || {}).map(([k, v]) => (
                          <div key={k} className="flex items-center justify-between gap-2 rounded border border-border bg-surface-elevated px-2.5 py-1.5">
                            <div className="min-w-0">
                              <div className="text-[10px] uppercase tracking-wider text-ink-muted">{k.replace(/_/g, " ")}</div>
                              <div className="truncate font-mono text-[11px] text-ink">{String(v || "")}</div>
                            </div>
                            <button
                              type="button"
                              onClick={() => copyField(k, String(v || ""))}
                              className="shrink-0 rounded border border-border px-2 py-0.5 text-[10px] text-ink-secondary hover:border-accent"
                            >
                              {copiedKey === k ? "Copied" : "Copy"}
                            </button>
                          </div>
                        ))}
                      </div>

                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <input
                          type="text"
                          value={confirmRef}
                          onChange={(e) => setConfirmRef(e.target.value)}
                          placeholder="Paste official employer confirmation ID after submitting..."
                          className="min-w-[260px] flex-1 rounded-lg border border-border bg-surface-elevated px-3 py-1.5 text-xs text-ink"
                        />
                        <button
                          type="button"
                          disabled={!confirmRef.trim() || confirmMut.isPending}
                          onClick={() => confirmMut.mutate({ id: item.id, confirmation_id: confirmRef.trim() })}
                          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                        >
                          {confirmMut.isPending ? "Reconciling..." : "Confirm Submitted & Reconcile"}
                        </button>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* 12. SYSTEM HEALTH */
export function SystemHealthView({ lang }: { lang: Lang }) {
  const t = useT(lang);
  const { data, isLoading } = useQuery<any>({
    queryKey: ["health"],
    queryFn: () => fetchJson("/api/health"),
    refetchInterval: 15000,
  });
  if (isLoading || !data) return <div className="text-sm text-ink-muted">{t("loading")}</div>;

  const s = data.snapshot;
  const iso = data.account_isolation;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Active Account" value={iso.active_account} sub={`Host: ${iso.host_identity}`} />
        <KpiCard label="Worker & Timer" value={s.worker_status} sub={`systemd timer: ${s.timer_status}`} />
        <KpiCard label="Memory Usage" value={`${s.ram_used_mb} MB`} sub={`of ${s.ram_total_mb} MB (${s.cpu_pct}% CPU)`} />
        <KpiCard label="Disk Free & DB" value={`${s.disk_free_gb} GB`} sub={`DB: ${iso.database_backend} (${s.database_status})`} />
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-border bg-surface-elevated p-4 text-xs space-y-2.5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <ShieldCheck className="h-4 w-4 text-accent" /> Subsystems & Zero-Spend Isolation
          </h3>
          <div className="flex justify-between border-b border-border py-1.5"><span className="text-ink-muted">Browser Engine</span><span className="font-mono text-ink">{s.browser_status}</span></div>
          <div className="flex justify-between border-b border-border py-1.5"><span className="text-ink-muted">Gmail API</span><span className="font-mono text-ink">{s.gmail_status}</span></div>
          <div className="flex justify-between border-b border-border py-1.5"><span className="text-ink-muted">AI Quota</span><span className="font-mono text-ink">{s.ai_quota_status}</span></div>
          <div className="flex justify-between border-b border-border py-1.5"><span className="text-ink-muted">External Paid APIs</span><Badge tone="success">$0.00 / Disabled</Badge></div>
          <div className="flex justify-between py-1.5"><span className="text-ink-muted">Local Backup</span><span className="font-mono text-ink">{s.backup_status}</span></div>
        </div>

        <div className="rounded-xl border border-border bg-surface-elevated p-4 text-xs">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <HardDrive className="h-4 w-4 text-accent" /> Self-Healing Recovery Knowledge ({data.recovery_knowledge?.length || 0})
          </h3>
          {(data.recovery_knowledge || []).length === 0 ? (
            <p className="mt-3 text-ink-muted">No recovery events recorded yet; learned resolutions persist here automatically.</p>
          ) : (
            <div className="mt-3 divide-y divide-border">
              {data.recovery_knowledge.map((r: any) => (
                <div key={r.id} className="py-2">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-medium text-ink">{r.error_signature}</span>
                    <Badge tone="info">{r.success_count} ok / {r.failure_count} fail</Badge>
                  </div>
                  <p className="mt-0.5 text-ink-muted">{r.resolution_strategy}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
