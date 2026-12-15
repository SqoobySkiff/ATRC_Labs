import { CalendarPlus, Eye, Radio } from "lucide-react";
import { useApp } from "../context/AppContext";
import { CellOut, CellSignalHealthOut, UiColor } from "../types/api";

interface ShelfBayCardProps {
  cell: CellOut;
  sensorHealth?: CellSignalHealthOut;
  isLiveHighlighted?: boolean;
  onInspect: (cell: CellOut) => void;
  onQuickBook: (cell: CellOut) => void;
}

const COLOR_STYLES: Record<
  UiColor,
  { border: string; badge: string; led: string; block: string; beam: string }
> = {
  GREEN: {
    border: "border-emerald-500/40 hover:border-emerald-400",
    badge: "bg-emerald-500/15 text-emerald-500 border-emerald-500/30",
    led: "bg-emerald-400 shadow-[0_0_10px_#34d399]",
    block: "from-emerald-500/35 to-emerald-600/20 border-emerald-400/60",
    beam: "bg-emerald-400/70",
  },
  BLUE: {
    border: "border-sky-500/45 hover:border-sky-400",
    badge: "bg-sky-500/15 text-sky-400 border-sky-500/30",
    led: "bg-sky-400 shadow-[0_0_10px_#38bdf8]",
    block: "from-sky-500/40 to-sky-600/25 border-sky-400/60",
    beam: "bg-sky-400/80",
  },
  PURPLE: {
    border: "border-violet-500/50 hover:border-violet-400",
    badge: "bg-violet-500/15 text-violet-400 border-violet-500/30",
    led: "bg-violet-400 shadow-[0_0_10px_#a78bfa]",
    block: "from-violet-500/50 to-indigo-600/35 border-violet-400/70",
    beam: "bg-violet-400/80",
  },
  YELLOW: {
    border: "border-amber-500/50 hover:border-amber-400",
    badge: "bg-amber-500/15 text-amber-400 border-amber-500/30",
    led: "bg-amber-400 shadow-[0_0_10px_#fbbf24]",
    block: "from-amber-500/50 to-orange-600/35 border-amber-400/70",
    beam: "bg-amber-400/80",
  },
  RED: {
    border: "border-rose-500/60 hover:border-rose-400",
    badge: "bg-rose-500/15 text-rose-400 border-rose-500/40",
    led: "bg-rose-500 shadow-[0_0_12px_#f43f5e] animate-pulse",
    block: "from-rose-500/50 to-rose-700/35 border-rose-400/80",
    beam: "bg-rose-500/85",
  },
  GRAY: {
    border: "border-slate-500/40 hover:border-slate-400",
    badge: "bg-slate-500/15 text-slate-400 border-slate-500/30",
    led: "bg-slate-400",
    block: "from-slate-500/35 to-slate-600/20 border-slate-400/50",
    beam: "bg-slate-400/60",
  },
};

export function ShelfBayCard({
  cell,
  sensorHealth,
  isLiveHighlighted,
  onInspect,
  onQuickBook,
}: ShelfBayCardProps) {
  const { t } = useApp();
  const style = COLOR_STYLES[cell.ui_color] ?? COLOR_STYLES.GRAY;

  const baseMm = Math.max(cell.baseline.mm, 1);
  const rawHeightMm = cell.estimated_object_height?.mm ?? 0;
  const clampedHeightMm = Math.max(0, Math.min(baseMm, rawHeightMm));
  const fillPct = Math.round((clampedHeightMm / baseMm) * 100);
  const enterThreshPct = Math.round(
    (Math.min(baseMm, cell.threshold_delta.mm) / baseMm) * 100
  );
  const isSensorError = cell.physical_state === "SENSOR_ERROR";
  const isSensorWarn =
    !isSensorError &&
    sensorHealth &&
    (sensorHealth.health_status === "NOISY" || sensorHealth.health_status === "DRIFT_WARNING");
  const fsmLabel = t(`fsm${cell.fsm_state}`);

  return (
    <div
      className={`rounded-2xl border bg-white/90 dark:bg-[#0E1629]/95 p-4 transition-all duration-300 shadow-lg flex flex-col justify-between ${
        style.border
      } ${isLiveHighlighted ? "ring-2 ring-sky-400 scale-[1.01]" : ""}`}
    >
      <div>
        <div className="flex items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2.5">
            <span className={`w-2.5 h-2.5 rounded-full ${style.led}`} />
            <span className="text-lg font-extrabold font-mono tracking-tight text-slate-900 dark:text-white">
              {cell.cell_code}
            </span>
          </div>
          <span
            className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border truncate max-w-[170px] ${style.badge}`}
            title={fsmLabel}
          >
            {fsmLabel}
          </span>
        </div>

        <div className="relative h-48 xl:h-52 2xl:h-64 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100/90 dark:bg-[#070B14] overflow-hidden flex flex-col justify-between p-2.5">
          <div className="relative z-10 flex items-center justify-center">
            <div className="px-2.5 py-0.5 rounded-md bg-slate-800 dark:bg-slate-800 border border-slate-600 text-[10px] font-mono font-bold text-sky-300 flex items-center gap-1 shadow">
              <Radio className="w-3 h-3 text-sky-400" />
              VL53L0X
            </div>
          </div>

          <div
            className="absolute left-2 right-2 border-t border-dashed border-amber-500/45 pointer-events-none z-10"
            style={{ bottom: `${Math.max(8, enterThreshPct)}%` }}
          >
            <span className="text-[9px] font-mono text-amber-500/80 bg-slate-100/80 dark:bg-[#070B14]/80 px-1 rounded -mt-2 inline-block">
              Δ{cell.threshold_delta.display_value}
              {cell.threshold_delta.display_unit}
            </span>
          </div>

          <div
            className={`absolute left-1/2 -translate-x-1/2 top-7 w-0.5 animate-laser ${style.beam}`}
            style={{
              bottom: `${Math.max(6, fillPct)}%`,
            }}
          />

          <div className="relative z-10 mt-auto flex flex-col items-center justify-end h-full pointer-events-none">
            {isSensorError ? (
              <div className="mb-8 px-3 py-1 rounded-lg bg-rose-500/20 border border-rose-500/50 text-xs font-mono font-bold text-rose-400">
                SENSOR_ERROR
              </div>
            ) : fillPct > 2 ? (
              <div
                className={`w-4/5 rounded-t-lg border-t-2 border-x bg-gradient-to-t transition-all duration-500 flex items-center justify-center ${style.block}`}
                style={{ height: `${Math.max(18, fillPct)}%` }}
              >
                <span className="text-xs font-mono font-extrabold text-slate-900 dark:text-white drop-shadow">
                  H {cell.estimated_object_height?.display_value ?? 0}{" "}
                  {cell.estimated_object_height?.display_unit ?? "мм"}
                </span>
              </div>
            ) : (
              <div className="text-[11px] font-mono text-slate-400 dark:text-slate-500 pb-1">
                0 {cell.baseline.display_unit}
              </div>
            )}
          </div>
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
          <div className="p-2 rounded-lg bg-slate-100 dark:bg-slate-900/80 border border-slate-200 dark:border-slate-800/80">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">{t("baseline")}</div>
            <div className="font-mono font-bold text-slate-900 dark:text-white mt-0.5">
              {cell.baseline.display_value} {cell.baseline.display_unit}
            </div>
          </div>
          <div className="p-2 rounded-lg bg-slate-100 dark:bg-slate-900/80 border border-slate-200 dark:border-slate-800/80">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">{t("distance")}</div>
            <div className="font-mono font-bold text-sky-600 dark:text-sky-400 mt-0.5">
              {cell.last_distance
                ? `${cell.last_distance.display_value} ${cell.last_distance.display_unit}`
                : "—"}
            </div>
          </div>
        </div>

        <div className="mt-2 px-2.5 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800/80 flex items-center justify-between text-[11px] font-mono">
          <span className="text-slate-500">
            VL53L0X
            {cell.sensor_code && cell.sensor_code !== cell.cell_code && (
              <span className="ml-1.5 text-sky-400 font-bold">← {cell.sensor_code}</span>
            )}
          </span>
          <span
            className={`font-bold ${
              isSensorError
                ? "text-rose-400"
                : isSensorWarn
                  ? "text-amber-400"
                  : "text-emerald-400"
            }`}
          >
            {isSensorError
              ? "SENSOR_ERROR"
              : sensorHealth
                ? `${sensorHealth.health_status} · σ ${sensorHealth.std_dev_mm.toFixed(2)} mm`
                : "OK"}
          </span>
        </div>
      </div>

      <div className="mt-3 pt-3 border-t border-slate-200 dark:border-slate-800/80 flex items-center gap-2">
        <button
          type="button"
          onClick={() => onInspect(cell)}
          className="flex-1 py-2 px-3 rounded-xl border border-slate-200 dark:border-slate-700 hover:border-sky-500 text-xs font-semibold flex items-center justify-center gap-1.5 transition"
        >
          <Eye className="w-3.5 h-3.5 text-sky-500" />
          {t("inspectBtn")}
        </button>
        {cell.logical_status === "FREE" && (
          <button
            type="button"
            onClick={() => onQuickBook(cell)}
            className="py-2 px-3 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center justify-center gap-1.5 transition shadow"
          >
            <CalendarPlus className="w-3.5 h-3.5" />
            {t("bookNowBtn")}
          </button>
        )}
      </div>
    </div>
  );
}
