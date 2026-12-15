import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, Calculator, Download, RefreshCw } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { RackAnalyticsSummaryOut, RackOut, UsageAggregateOut } from "../types/api";

interface AnalyticsPageProps {
  racks: RackOut[];
  selectedRackId: string;
  onSelectRackId: (id: string) => void;
}

export function AnalyticsPage({ racks, selectedRackId, onSelectRackId }: AnalyticsPageProps) {
  const { user, locale, notify, t } = useApp();
  const [lookbackDays, setLookbackDays] = useState(7);
  const [periodDate, setPeriodDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [summary, setSummary] = useState<RackAnalyticsSummaryOut | null>(null);
  const [aggregates, setAggregates] = useState<UsageAggregateOut[]>([]);
  const [busy, setBusy] = useState(false);

  const canManage = user?.role === "ADMIN" || user?.role === "LAB_MANAGER";

  const loadAnalytics = useCallback(async () => {
    if (!selectedRackId) return;
    try {
      const [sum, aggs] = await Promise.all([
        api.analytics.getRackSummary(selectedRackId, lookbackDays),
        api.analytics.listAggregates(100),
      ]);
      setSummary(sum);
      setAggregates(aggs);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load analytics");
    }
  }, [selectedRackId, lookbackDays, notify]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const handleRecompute = async () => {
    setBusy(true);
    try {
      const res = await api.analytics.recompute({
        period_date: periodDate,
        rack_id: selectedRackId || undefined,
        include_hourly: true,
      });
      notify(
        "success",
        locale === "uk"
          ? `Перераховано агрегатів: ${res.computed_count}`
          : `Recomputed aggregates: ${res.computed_count}`
      );
      await loadAnalytics();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Recompute failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExportCsv = async () => {
    try {
      const blob = await api.analytics.exportCsvBlob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `smartrack-analytics-${periodDate}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      notify("success", "CSV downloaded (UTF-8 BOM)");
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "CSV export failed");
    }
  };

  const sensorChartData =
    summary?.sensor_health.map((h) => ({
      cell: h.cell_code,
      sigma: Number(h.std_dev_mm.toFixed(2)),
      samples: h.samples_count,
      qualityPct: Math.round((h.mean_signal_quality ?? 0) * 100),
    })) ?? [];

  const ruleChartData = summary
    ? Object.entries(summary.discrepancies_by_rule).map(([rule, count]) => ({
        rule: rule.replace("DISC_", "D"),
        count,
      }))
    : [];

  const hourlyChartData = aggregates
    .filter((a) => a.period_hour !== null)
    .slice(0, 16)
    .reverse()
    .map((a) => ({
      slot: `${String(a.period_hour).padStart(2, "0")}:00`,
      OR: Number(a.occupancy_rate_pct.toFixed(1)),
      IBR: Number(a.idle_booking_ratio_pct.toFixed(1)),
      SVU: Number(a.space_utilization_pct.toFixed(1)),
    }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("analyticsTitle")}</h1>
          <p className="text-xs text-slate-500 mt-1">
            OR / IBR / SVU · Sample σ · Excel UTF-8 BOM
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedRackId}
            onChange={(e) => onSelectRackId(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-mono"
          >
            {racks.map((r) => (
              <option key={r.id} value={r.id}>
                {r.code}
              </option>
            ))}
          </select>

          <select
            value={lookbackDays}
            onChange={(e) => setLookbackDays(Number(e.target.value))}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-mono"
          >
            <option value={7}>7d</option>
            <option value={30}>30d</option>
            <option value={90}>90d</option>
          </select>

          {canManage && (
            <>
              <input
                type="date"
                value={periodDate}
                onChange={(e) => setPeriodDate(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-mono"
              />
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleRecompute()}
                className="px-3.5 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1.5"
              >
                <Calculator className="w-3.5 h-3.5" />
                {t("recomputeBtn")}
              </button>
            </>
          )}

          <button
            type="button"
            onClick={() => void handleExportCsv()}
            className="px-3.5 py-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20 text-xs font-semibold flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" />
            {t("exportCsvBtn")}
          </button>

          <button
            type="button"
            onClick={() => void loadAnalytics()}
            className="p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
          >
            <RefreshCw className="w-4 h-4 text-sky-500" />
          </button>
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90">
            <div className="text-xs text-slate-500">Occupancy Rate (OR)</div>
            <div className="text-2xl font-extrabold font-mono text-sky-500 mt-1">
              {summary.avg_occupancy_rate_pct.toFixed(1)}%
            </div>
          </div>
          <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90">
            <div className="text-xs text-slate-500">Idle Booking Ratio (IBR)</div>
            <div className="text-2xl font-extrabold font-mono text-amber-400 mt-1">
              {summary.avg_idle_booking_ratio_pct.toFixed(1)}%
            </div>
          </div>
          <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90">
            <div className="text-xs text-slate-500">Space Utilization (SVU)</div>
            <div className="text-2xl font-extrabold font-mono text-emerald-500 mt-1">
              {summary.avg_space_utilization_pct.toFixed(1)}%
            </div>
          </div>
          <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90">
            <div className="text-xs text-slate-500">Turnovers / Open Issues</div>
            <div className="text-2xl font-extrabold font-mono mt-1">
              {summary.total_turnover_count}{" "}
              <span className="text-sm text-rose-500">/ {summary.open_discrepancies_total}</span>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5">
          <h2 className="text-sm font-bold mb-4 flex items-center gap-2">
            <Activity className="w-4 h-4 text-sky-500" />
            {locale === "uk" ? "Стабільність датчиків VL53L0X (СКО σ, мм)" : "VL53L0X Noise StdDev (σ, mm)"}
          </h2>
          <div className="h-64 2xl:h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sensorChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                <XAxis dataKey="cell" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    border: "1px solid #334155",
                    borderRadius: "12px",
                    color: "#f8fafc",
                  }}
                />
                <Bar dataKey="sigma" fill="#38bdf8" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5">
          <h2 className="text-sm font-bold mb-4">
            {locale === "uk" ? "Погодинні KPI (OR / IBR / SVU %)" : "Hourly Utilization (OR / IBR / SVU %)"}
          </h2>
          <div className="h-64 2xl:h-80 w-full">
            {hourlyChartData.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                {locale === "uk"
                  ? "Натисніть «Перерахувати агрегати» для побудови графіка"
                  : "Click Recompute Aggregates to generate hourly series"}
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={hourlyChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                  <XAxis dataKey="slot" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      border: "1px solid #334155",
                      borderRadius: "12px",
                      color: "#f8fafc",
                    }}
                  />
                  <Bar dataKey="OR" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="IBR" fill="#fbbf24" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="SVU" fill="#34d399" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5">
            <h2 className="text-sm font-bold mb-3">
              {locale === "uk" ? "Стан датчиків за комірками" : "Per-Cell Sensor Diagnostics"}
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th className="text-left py-2">Cell</th>
                    <th className="text-left py-2">Samples</th>
                    <th className="text-left py-2">Mean</th>
                    <th className="text-left py-2">σ (mm)</th>
                    <th className="text-left py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800 font-mono">
                  {summary.sensor_health.map((h) => (
                    <tr key={h.cell_id}>
                      <td className="py-2 font-bold text-sky-500">{h.cell_code}</td>
                      <td className="py-2">{h.samples_count}</td>
                      <td className="py-2">
                        {h.mean_distance
                          ? `${h.mean_distance.display_value} ${h.mean_distance.display_unit}`
                          : "—"}
                      </td>
                      <td className="py-2">{h.std_dev_mm.toFixed(2)}</td>
                      <td className="py-2">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            h.health_status === "HEALTHY" ||
                            h.health_status === "OPTIMAL" ||
                            h.health_status === "OK"
                              ? "bg-emerald-500/15 text-emerald-500"
                              : "bg-amber-500/15 text-amber-500"
                          }`}
                        >
                          {h.health_status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5">
            <h2 className="text-sm font-bold mb-3">
              {locale === "uk" ? "Розподіл розбіжностей за правилами" : "Discrepancies by Rule"}
            </h2>
            {ruleChartData.length === 0 ? (
              <div className="h-44 flex items-center justify-center text-xs text-slate-500">
                {t("noData")}
              </div>
            ) : (
              <div className="h-48 2xl:h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={ruleChartData} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                    <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                    <YAxis dataKey="rule" type="category" stroke="#94a3b8" fontSize={10} width={185} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f172a",
                        border: "1px solid #334155",
                        borderRadius: "12px",
                        color: "#f8fafc",
                      }}
                    />
                    <Bar dataKey="count" fill="#f43f5e" radius={[0, 6, 6, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
