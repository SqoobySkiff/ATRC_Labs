import { ReactNode, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CalendarClock,
  CheckCircle2,
  Cpu,
  LogOut,
  Menu,
  Moon,
  Package,
  Radio,
  ShieldCheck,
  Sun,
  UserCircle,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { CellOut, CellSignalHealthOut, RackOut } from "../types/api";

export type NavTab =
  | "rack"
  | "bookings"
  | "catalog"
  | "discrepancies"
  | "analytics"
  | "admin"
  | "profile";

interface LayoutProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  wsConnected: boolean;
  activeRack: RackOut | null;
  cells: CellOut[];
  sensorHealth: CellSignalHealthOut[];
  openDiscrepanciesCount: number;
  children: ReactNode;
}

export function Layout({
  activeTab,
  onSelectTab,
  wsConnected,
  activeRack,
  cells,
  sensorHealth,
  openDiscrepanciesCount,
  children,
}: LayoutProps) {
  const { user, locale, setLocale, unitSystem, setUnitSystem, theme, toggleTheme, logout, toasts, dismissToast, t } =
    useApp();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const lastSeenMs = activeRack?.last_seen_at?.utc ? Date.parse(activeRack.last_seen_at.utc) : NaN;
  const ageSec = Number.isFinite(lastSeenMs) ? Math.max(0, Math.floor((nowMs - lastSeenMs) / 1000)) : null;
  const espState =
    ageSec !== null && ageSec <= 20
      ? "online"
      : ageSec !== null && ageSec <= 90
        ? "lag"
        : "offline";

  const totalSensors = cells.length;
  const healthySensors = cells.filter((c) => {
    if (c.physical_state === "SENSOR_ERROR") return false;
    const h = sensorHealth.find((s) => s.cell_id === c.id);
    if (!h) return true;
    return h.health_status !== "NOISY" && h.health_status !== "DRIFT_WARNING";
  }).length;
  const allSensorsOk = totalSensors > 0 && healthySensors === totalSensors;

  const isManagerOrAdmin = user?.role === "ADMIN" || user?.role === "LAB_MANAGER";

  const navItems: Array<{
    id: NavTab;
    label: string;
    icon: typeof Cpu;
    badge?: number;
    visible: boolean;
  }> = [
    { id: "rack", label: t("navLiveRack"), icon: Cpu, visible: true },
    { id: "bookings", label: t("navBookings"), icon: CalendarClock, visible: true },
    { id: "catalog", label: t("navCatalog"), icon: Package, visible: true },
    {
      id: "discrepancies",
      label: t("navDiscrepancies"),
      icon: AlertTriangle,
      badge: openDiscrepanciesCount > 0 ? openDiscrepanciesCount : undefined,
      visible: true,
    },
    { id: "analytics", label: t("navAnalytics"), icon: BarChart3, visible: true },
    { id: "admin", label: t("navAdmin"), icon: ShieldCheck, visible: isManagerOrAdmin },
    { id: "profile", label: t("navProfile"), icon: UserCircle, visible: true },
  ];

  const renderSidebarContent = () => (
    <div className="flex flex-col h-full">
      <div className="p-5 border-b border-slate-200 dark:border-slate-800/80 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-sky-500/20">
            <Activity className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="font-extrabold tracking-tight text-slate-900 dark:text-white leading-tight">
              SmartRack
            </div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400">
              {t("brandSubtitle")}
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen(false)}
          className="lg:hidden p-1.5 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
        {navItems
          .filter((item) => item.visible)
          .map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-all ${
                  active
                    ? "bg-sky-600 text-white shadow-lg shadow-sky-600/25"
                    : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/70 hover:text-slate-900 dark:hover:text-white"
                }`}
              >
                <span className="flex items-center gap-3">
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </span>
                {item.badge !== undefined && (
                  <span
                    className={`text-[11px] font-mono font-bold px-2 py-0.5 rounded-full ${
                      active
                        ? "bg-white/20 text-white"
                        : "bg-rose-500/15 text-rose-500 border border-rose-500/30"
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
      </nav>

      <div className="p-4 border-t border-slate-200 dark:border-slate-800/80 space-y-3">
        {user && (
          <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800">
            <div className="flex items-center justify-between gap-2 mb-1">
              <span className="text-xs font-bold text-slate-900 dark:text-white truncate">
                {user.full_name}
              </span>
              <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-500 border border-sky-500/30">
                {user.role}
              </span>
            </div>
            <div className="text-[11px] font-mono text-slate-500 dark:text-slate-400 truncate">
              {user.public_label} · {user.email}
            </div>
          </div>
        )}
        <button
          type="button"
          onClick={logout}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-rose-500/10 hover:text-rose-500 hover:border-rose-500/40 transition"
        >
          <LogOut className="w-3.5 h-3.5" />
          {t("logout")}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-[#070B14] bg-lab-grid flex text-slate-900 dark:text-slate-100">
      <aside className="no-print hidden lg:flex lg:w-64 2xl:w-72 lg:flex-col lg:fixed lg:inset-y-0 border-r border-slate-200 dark:border-slate-800/90 bg-white/90 dark:bg-[#0B1120]/95 backdrop-blur-xl z-30">
        {renderSidebarContent()}
      </aside>

      {mobileMenuOpen && (
        <div className="no-print fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-sm"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative w-72 max-w-[85vw] bg-white dark:bg-[#0B1120] border-r border-slate-200 dark:border-slate-800 z-10">
            {renderSidebarContent()}
          </aside>
        </div>
      )}

      <div className="flex-1 lg:pl-64 2xl:pl-72 flex flex-col min-w-0">
        <header className="no-print sticky top-0 z-20 border-b border-slate-200 dark:border-slate-800/90 bg-white/80 dark:bg-[#0B1120]/80 backdrop-blur-xl px-4 sm:px-6 lg:px-8 2xl:px-12 py-3">
          <div className="w-full max-w-[2400px] mx-auto flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                className="lg:hidden p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <Menu className="w-5 h-5" />
              </button>
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono font-bold border ${
                    wsConnected
                      ? "bg-emerald-500/15 text-emerald-500 border-emerald-500/30"
                      : "bg-amber-500/15 text-amber-500 border-amber-500/30"
                  }`}
                >
                  {wsConnected ? (
                    <>
                      <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                      <Wifi className="w-3.5 h-3.5" />
                    </>
                  ) : (
                    <WifiOff className="w-3.5 h-3.5" />
                  )}
                  {wsConnected ? t("wsConnected") : t("wsReconnecting")}
                </span>

                {activeRack && (
                  <span
                    title={`${activeRack.code} · FW ${activeRack.firmware_version} · MAC ${activeRack.ble_mac_address}`}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono font-bold border ${
                      espState === "online"
                        ? "bg-emerald-500/15 text-emerald-500 border-emerald-500/30"
                        : espState === "lag"
                          ? "bg-amber-500/15 text-amber-500 border-amber-500/30"
                          : "bg-rose-500/15 text-rose-500 border-rose-500/30"
                    }`}
                  >
                    <Cpu className="w-3.5 h-3.5" />
                    {espState === "online"
                      ? `${t("espOnline")} · ${ageSec}s`
                      : espState === "lag"
                        ? `${t("espLag")} · ${ageSec}s`
                        : t("espOffline")}
                  </span>
                )}

                {totalSensors > 0 && (
                  <span
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono font-bold border ${
                      allSensorsOk
                        ? "bg-sky-500/15 text-sky-400 border-sky-500/30"
                        : "bg-amber-500/15 text-amber-400 border-amber-500/30"
                    }`}
                  >
                    <Radio className="w-3.5 h-3.5" />
                    {healthySensors}/{totalSensors} {allSensorsOk ? t("sensorsOk") : t("sensorsWarn")}
                  </span>
                )}
              </div>
            </div>

            <div className="flex items-center gap-2">
              <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-900 p-0.5 text-xs font-mono font-semibold">
                <button
                  type="button"
                  onClick={() => setLocale("uk")}
                  className={`px-2.5 py-1 rounded-md transition ${
                    locale === "uk"
                      ? "bg-white dark:bg-slate-800 text-sky-600 dark:text-sky-400 shadow-sm"
                      : "text-slate-500"
                  }`}
                >
                  UK
                </button>
                <button
                  type="button"
                  onClick={() => setLocale("en")}
                  className={`px-2.5 py-1 rounded-md transition ${
                    locale === "en"
                      ? "bg-white dark:bg-slate-800 text-sky-600 dark:text-sky-400 shadow-sm"
                      : "text-slate-500"
                  }`}
                >
                  EN
                </button>
              </div>

              <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-900 p-0.5 text-xs font-mono font-semibold">
                <button
                  type="button"
                  onClick={() => setUnitSystem("metric")}
                  className={`px-2.5 py-1 rounded-md transition ${
                    unitSystem === "metric"
                      ? "bg-white dark:bg-slate-800 text-sky-600 dark:text-sky-400 shadow-sm"
                      : "text-slate-500"
                  }`}
                >
                  мм
                </button>
                <button
                  type="button"
                  onClick={() => setUnitSystem("imperial")}
                  className={`px-2.5 py-1 rounded-md transition ${
                    unitSystem === "imperial"
                      ? "bg-white dark:bg-slate-800 text-sky-600 dark:text-sky-400 shadow-sm"
                      : "text-slate-500"
                  }`}
                >
                  in
                </button>
              </div>

              <button
                type="button"
                onClick={toggleTheme}
                aria-label="Toggle theme"
                className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-sky-500/50 transition"
              >
                {theme === "dark" ? (
                  <Sun className="w-4 h-4 text-amber-400" />
                ) : (
                  <Moon className="w-4 h-4 text-slate-700" />
                )}
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 2xl:px-12 py-6 w-full max-w-[2400px] mx-auto">
          {children}
        </main>
      </div>

      <div className="no-print fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className={`pointer-events-auto rounded-xl border p-3.5 shadow-xl backdrop-blur-xl flex items-start justify-between gap-3 ${
              toast.type === "error"
                ? "bg-rose-950/90 border-rose-500/50 text-rose-100"
                : toast.type === "warning"
                  ? "bg-amber-950/90 border-amber-500/50 text-amber-100"
                  : "bg-slate-900/95 border-emerald-500/40 text-slate-100"
            }`}
          >
            <div className="flex items-start gap-2.5 min-w-0">
              <CheckCircle2
                className={`w-4 h-4 mt-0.5 shrink-0 ${
                  toast.type === "error"
                    ? "text-rose-400"
                    : toast.type === "warning"
                      ? "text-amber-400"
                      : "text-emerald-400"
                }`}
              />
              <div className="min-w-0">
                <div className="text-xs font-bold">{toast.title}</div>
                {toast.detail && (
                  <div className="text-[11px] opacity-80 mt-0.5 break-words">{toast.detail}</div>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => dismissToast(toast.id)}
              className="text-xs opacity-60 hover:opacity-100"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
