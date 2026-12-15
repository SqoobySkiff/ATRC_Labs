import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Check, Play, ShieldAlert, Sparkles, Wand2, X } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { FIX_ACTION_LABELS, RULE_LABELS } from "../i18n/translations";
import { CellOut, DiscrepancyOut } from "../types/api";

interface DiscrepanciesPageProps {
  selectedRackId: string;
  cells: CellOut[];
  onSchemeRefresh: () => Promise<void>;
  onOpenCountChange: (count: number) => void;
}

const ACTIONABLE_FIXES = new Set([
  "REASSIGN_BOOKING",
  "MARK_NO_SHOW_EXPIRED",
  "FORCE_CHECKOUT",
  "EXTEND_BOOKING",
]);

export function DiscrepanciesPage({
  selectedRackId,
  cells,
  onSchemeRefresh,
  onOpenCountChange,
}: DiscrepanciesPageProps) {
  const { user, locale, notify, t } = useApp();
  const [items, setItems] = useState<DiscrepancyOut[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("OPEN");
  const [providers, setProviders] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [evaluating, setEvaluating] = useState(false);

  const canManage = user?.role === "ADMIN" || user?.role === "LAB_MANAGER";

  const loadDiscrepancies = useCallback(async () => {
    try {
      const list = await api.discrepancies.list({
        status: statusFilter === "ALL" ? undefined : statusFilter,
      });
      setItems(list);
      if (statusFilter === "OPEN") {
        onOpenCountChange(list.length);
      } else {
        const openOnly = await api.discrepancies.list({ status: "OPEN" });
        onOpenCountChange(openOnly.length);
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load discrepancies");
    }
  }, [statusFilter, notify, onOpenCountChange]);

  useEffect(() => {
    void loadDiscrepancies();
  }, [loadDiscrepancies]);

  const handleEvaluate = async () => {
    setEvaluating(true);
    try {
      const res = await api.discrepancies.evaluate(selectedRackId || undefined);
      notify(
        "success",
        locale === "uk"
          ? `Перевірено ${res.evaluated_cells} комірок`
          : `Evaluated ${res.evaluated_cells} cells`,
        `Created: ${res.created_count}, Updated: ${res.updated_count}`
      );
      await Promise.all([loadDiscrepancies(), onSchemeRefresh()]);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Evaluate failed");
    } finally {
      setEvaluating(false);
    }
  };

  const handleRediagnose = async (id: string) => {
    setBusyId(id);
    try {
      const res = await api.discrepancies.diagnose(id);
      setProviders((prev) => ({ ...prev, [id]: res.provider }));
      notify("success", `AI Diagnosis: ${res.provider}`);
      await loadDiscrepancies();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Diagnosis failed");
    } finally {
      setBusyId(null);
    }
  };

  const handleResolve = async (
    id: string,
    targetStatus: "RESOLVED" | "IGNORED",
    applyFix: boolean
  ) => {
    setBusyId(id);
    try {
      const res = await api.discrepancies.resolve(id, {
        status: targetStatus,
        apply_suggested_fix: applyFix,
        resolution_note: applyFix ? "One-click fix via Web Control Room" : undefined,
      });
      notify("success", res.message, res.applied_action ?? undefined);
      await Promise.all([loadDiscrepancies(), onSchemeRefresh()]);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Resolve failed");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("discrepanciesTitle")}</h1>
          <p className="text-xs text-slate-500 mt-1">
            {locale === "uk"
              ? "Детермінований рушій правил DISC_01–DISC_07 + контекстний діагноз Gemini без PII"
              : "Deterministic DISC_01–DISC_07 Rule Engine + Privacy-by-Design Gemini Diagnostics"}
          </p>
        </div>

        {canManage && (
          <button
            type="button"
            disabled={evaluating}
            onClick={() => void handleEvaluate()}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500 text-white text-xs font-semibold flex items-center gap-2 shadow-lg shadow-sky-500/20 disabled:opacity-60 transition"
          >
            <Play className="w-3.5 h-3.5" />
            {t("evaluateBtn")}
          </button>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5">
        {["OPEN", "RESOLVED", "IGNORED", "ALL"].map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setStatusFilter(st)}
            className={`px-3 py-1.5 rounded-xl text-xs font-mono font-semibold border transition ${
              statusFilter === st
                ? "bg-sky-600 text-white border-sky-500"
                : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-500"
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 2xl:grid-cols-2 gap-4 2xl:gap-5">
        {items.length === 0 ? (
          <div className="2xl:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/60 p-10 text-center text-sm text-slate-500">
            {t("noData")}
          </div>
        ) : (
          items.map((disc) => {
            const matchedCell = cells.find((c) => c.id === disc.cell_id);
            const snap = disc.context_snapshot ?? {};
            const cellLabel =
              (typeof snap.cell_code === "string" && snap.cell_code) ||
              matchedCell?.cell_code ||
              "?";
            const fixAction = String(disc.llm_suggested_fix?.action ?? "").toUpperCase();
            const isActionable = ACTIONABLE_FIXES.has(fixAction);
            const confidencePct = Math.round((disc.llm_confidence ?? 0) * 100);
            const sevColor =
              disc.severity === "HIGH" || disc.severity === "CRITICAL"
                ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
                : disc.severity === "MEDIUM"
                  ? "bg-amber-500/15 text-amber-400 border-amber-500/30"
                  : "bg-sky-500/15 text-sky-400 border-sky-500/30";

            return (
              <div
                key={disc.id}
                className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-[#0E1629]/95 p-5 shadow-lg space-y-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded-lg bg-slate-900 dark:bg-slate-800 text-white font-mono text-xs font-bold">
                        {cellLabel}
                      </span>
                      <span className={`px-2.5 py-0.5 rounded-full border font-mono text-[11px] font-bold ${sevColor}`}>
                        {disc.severity}
                      </span>
                      <span className="font-mono text-xs font-bold text-sky-500">
                        {disc.rule_code}
                      </span>
                      <span className="text-[11px] font-mono text-slate-400">
                        {disc.detected_at.local}
                      </span>
                    </div>
                    <h3 className="text-base font-bold mt-2 flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                      <span>{RULE_LABELS[locale][disc.rule_code] ?? disc.rule_code}</span>
                    </h3>
                  </div>

                  <span
                    className={`px-2.5 py-1 rounded-full text-[11px] font-mono font-bold border ${
                      disc.status === "OPEN"
                        ? "bg-rose-500/10 text-rose-400 border-rose-500/30"
                        : "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                    }`}
                  >
                    {disc.status}
                  </span>
                </div>

                <div className="rounded-xl border border-indigo-500/30 bg-gradient-to-br from-indigo-500/10 via-sky-500/5 to-transparent p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-bold text-indigo-400">
                      <Sparkles className="w-4 h-4" />
                      <span>Google Gemini Diagnostic</span>
                      {providers[disc.id] && (
                        <span className="px-2 py-0.5 rounded-full bg-indigo-500/20 font-mono text-[10px]">
                          {providers[disc.id]}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-[11px] font-mono text-slate-400">
                      <ShieldAlert className="w-3.5 h-3.5 text-emerald-500" />
                      <span>GDPR Sanitized</span>
                      <span>·</span>
                      <span className="text-sky-400 font-bold">{confidencePct}% confidence</span>
                    </div>
                  </div>

                  {disc.llm_explanation_uk && (
                    <p className="text-sm text-slate-800 dark:text-slate-100 leading-relaxed">
                      {disc.llm_explanation_uk}
                    </p>
                  )}
                  {disc.llm_recommendation_uk && (
                    <p className="text-xs text-slate-600 dark:text-slate-300">
                      <span className="font-bold text-sky-500">
                        {locale === "uk" ? "Рекомендація: " : "Recommendation: "}
                      </span>
                      {disc.llm_recommendation_uk}
                    </p>
                  )}
                </div>

                {canManage && disc.status === "OPEN" && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      type="button"
                      disabled={busyId === disc.id}
                      onClick={() => void handleRediagnose(disc.id)}
                      className="px-3 py-2 rounded-xl border border-indigo-500/40 bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-400 text-xs font-semibold flex items-center gap-1.5 transition"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      {t("rediagnoseBtn")}
                    </button>

                    {isActionable && (
                      <button
                        type="button"
                        disabled={busyId === disc.id}
                        onClick={() => void handleResolve(disc.id, "RESOLVED", true)}
                        className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-1.5 shadow transition"
                      >
                        <Wand2 className="w-3.5 h-3.5" />
                        One-Click Fix: {FIX_ACTION_LABELS[locale][fixAction] ?? fixAction}
                      </button>
                    )}

                    <button
                      type="button"
                      disabled={busyId === disc.id}
                      onClick={() => void handleResolve(disc.id, "RESOLVED", false)}
                      className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 hover:border-emerald-500 text-xs font-semibold flex items-center gap-1.5 transition"
                    >
                      <Check className="w-3.5 h-3.5 text-emerald-500" />
                      {t("resolveBtn")}
                    </button>

                    <button
                      type="button"
                      disabled={busyId === disc.id}
                      onClick={() => void handleResolve(disc.id, "IGNORED", false)}
                      className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 hover:border-slate-500 text-slate-400 text-xs font-semibold flex items-center gap-1.5 transition"
                    >
                      <X className="w-3.5 h-3.5" />
                      {t("ignoreBtn")}
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
