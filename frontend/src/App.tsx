import React, { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  Briefcase,
  Building2,
  Compass,
  FileText,
  KeyRound,
  Languages,
  LayoutDashboard,
  Mail,
  Menu,
  Moon,
  Sun,
  UserCheck,
  X,
} from "lucide-react";
import { EmployeeLiveData, fetchJson } from "./api";
import { Lang, useT } from "./i18n";
import {
  AccountsView,
  ActionRequiredView,
  AnalyticsView,
  ApplicationsView,
  CompaniesView,
  DiscoveryView,
  DocumentsView,
  EmployeeControlView,
  InboxView,
  OverviewView,
  ProfileView,
  SystemHealthView,
} from "./components/Views";

const NAV_ITEMS = [
  { id: "overview", labelKey: "navOverview", icon: LayoutDashboard },
  { id: "applications", labelKey: "navApplications", icon: Briefcase },
  { id: "discovery", labelKey: "navDiscovery", icon: Compass },
  { id: "companies", labelKey: "navCompanies", icon: Building2 },
  { id: "accounts", labelKey: "navAccounts", icon: KeyRound },
  { id: "profile", labelKey: "navProfile", icon: UserCheck },
  { id: "documents", labelKey: "navDocuments", icon: FileText },
  { id: "inbox", labelKey: "navInbox", icon: Mail },
  { id: "employee", labelKey: "navEmployee", icon: Bot },
  { id: "analytics", labelKey: "navAnalytics", icon: BarChart3 },
  { id: "action-required", labelKey: "navActionRequired", icon: AlertTriangle },
  { id: "system-health", labelKey: "navSystemHealth", icon: Activity },
] as const;

export function App() {
  const [tab, setTab] = useState<string>("overview");
  const [dark, setDark] = useState<boolean>(false);
  const [lang, setLang] = useState<Lang>("en");
  const [mobileOpen, setMobileOpen] = useState(false);
  const t = useT(lang);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  const { data: live } = useQuery<EmployeeLiveData>({
    queryKey: ["employee-live"],
    queryFn: () => fetchJson<EmployeeLiveData>("/api/employee/live"),
    refetchInterval: 10000,
  });

  const { data: actions = [] } = useQuery<any[]>({
    queryKey: ["action-required"],
    queryFn: () => fetchJson("/api/action-required"),
    refetchInterval: 15000,
  });

  const activeNav = NAV_ITEMS.find((n) => n.id === tab) ?? NAV_ITEMS[0];

  const renderContent = () => {
    switch (tab) {
      case "overview":
        return <OverviewView lang={lang} onNavigate={setTab} />;
      case "applications":
        return <ApplicationsView lang={lang} />;
      case "discovery":
        return <DiscoveryView lang={lang} />;
      case "companies":
        return <CompaniesView lang={lang} />;
      case "accounts":
        return <AccountsView lang={lang} />;
      case "profile":
        return <ProfileView lang={lang} />;
      case "documents":
        return <DocumentsView lang={lang} />;
      case "inbox":
        return <InboxView lang={lang} />;
      case "employee":
        return <EmployeeControlView lang={lang} />;
      case "analytics":
        return <AnalyticsView lang={lang} />;
      case "action-required":
        return <ActionRequiredView lang={lang} onNavigate={setTab} />;
      case "system-health":
        return <SystemHealthView lang={lang} />;
      default:
        return <OverviewView lang={lang} onNavigate={setTab} />;
    }
  };

  const SidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-border px-4 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-white">
            <Bot className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold leading-tight text-ink">{t("brandTitle")}</div>
            <div className="text-[11px] text-ink-muted">{t("brandSub")}</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
          className="rounded-md p-1 text-ink-muted hover:text-ink lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav aria-label="Main navigation" className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id);
                setMobileOpen(false);
              }}
              aria-current={active ? "page" : undefined}
              className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-start text-sm font-medium transition-colors ${
                active
                  ? "bg-accent-soft text-accent"
                  : "text-ink-secondary hover:bg-surface-subtle hover:text-ink"
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{t(item.labelKey)}</span>
              </span>
              {item.id === "action-required" && actions.length > 0 && (
                <span className="rounded-full bg-rose-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                  {actions.length}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-border p-3 text-[11px] text-ink-muted">
        <div className="flex items-center justify-between">
          <span>Engine</span>
          <span className="font-mono text-ink-secondary">v1.0.0 · $0 API</span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-surface text-ink">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-e border-border bg-surface-elevated lg:block">
        {SidebarContent}
      </aside>

      {/* Mobile / iPad Slide-over Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-950/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-72 max-w-[85vw] border-e border-border bg-surface-elevated shadow-xl">
            {SidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-surface-elevated/95 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg border border-border p-1.5 text-ink-secondary hover:bg-surface-subtle lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="text-base font-semibold text-ink">{t(activeNav.labelKey)}</h1>
          </div>

          <div className="flex items-center gap-2">
            {live && (
              <button
                type="button"
                onClick={() => setTab("employee")}
                className="hidden items-center gap-1.5 rounded-full border border-border bg-surface-subtle px-2.5 py-1 text-xs font-medium text-ink-secondary hover:text-ink md:inline-flex"
              >
                <span className="h-2 w-2 rounded-full bg-accent" />
                <span>{t(`state_${live.status}`)}</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setLang((l) => (l === "en" ? "ar" : "en"))}
              aria-label="Toggle language English or Arabic"
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-subtle px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-surface"
            >
              <Languages className="h-3.5 w-3.5" />
              <span>{lang === "en" ? "العربية" : "English"}</span>
            </button>

            <button
              type="button"
              onClick={() => setDark((d) => !d)}
              aria-label="Toggle dark or light theme"
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-subtle px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-surface"
            >
              {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">{dark ? t("lightMode") : t("darkMode")}</span>
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          <motion.div
            key={tab}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.14 }}
          >
            {renderContent()}
          </motion.div>
        </main>
      </div>
    </div>
  );
}
