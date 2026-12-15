import { FormEvent, useEffect, useState } from "react";
import {
  Cpu,
  Gauge,
  KeyRound,
  Plus,
  Printer,
  Radio,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { CellInspectorModal } from "../components/CellInspectorModal";
import { QrPrintModal } from "../components/QrPrintModal";
import { RackLayoutEditor, SensorMotionMap } from "../components/RackLayoutEditor";
import { RemoteCalibrationModal } from "../components/RemoteCalibrationModal";
import { ShelfBayCard } from "../components/ShelfBayCard";
import { useApp } from "../context/AppContext";
import { LiveEventEntry } from "../hooks/useRackWebSocket";
import {
  CellOut,
  CellSignalHealthOut,
  ItemOut,
  RackOut,
  RackSchemeOut,
  RemoteCalibrationJobOut,
  StateTransitionOut,
} from "../types/api";

interface LiveRackPageProps {
  racks: RackOut[];
  selectedRackId: string;
  onSelectRackId: (id: string) => void;
  scheme: RackSchemeOut | null;
  items: ItemOut[];
  transitions: StateTransitionOut[];
  sensorHealth: CellSignalHealthOut[];
  motionBySensor: SensorMotionMap;
  calibrationJob: RemoteCalibrationJobOut | null;
  onCalibrationJobChange: (job: RemoteCalibrationJobOut | null) => void;
  wsEvents: LiveEventEntry[];
  onClearWsEvents: () => void;
  highlightedCellCode: string | null;
  onRefresh: () => Promise<void>;
}

export function LiveRackPage({
  racks,
  selectedRackId,
  onSelectRackId,
  scheme,
  items,
  transitions,
  sensorHealth,
  motionBySensor,
  calibrationJob,
  onCalibrationJobChange,
  wsEvents,
  onClearWsEvents,
  highlightedCellCode,
  onRefresh,
}: LiveRackPageProps) {
  const { user, locale, notify, t } = useApp();
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [inspectCell, setInspectCell] = useState<CellOut | null>(null);
  const [editMode, setEditMode] = useState(false);
  const [remoteCalibOpen, setRemoteCalibOpen] = useState(false);

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);
  const [inspectTab, setInspectTab] = useState<"overview" | "book" | "calibrate">("overview");
  const [qrPrintOpen, setQrPrintOpen] = useState(false);
  const [qrSearch, setQrSearch] = useState("");
  const [newRackOpen, setNewRackOpen] = useState(false);
  const [issuedTokenModal, setIssuedTokenModal] = useState<{ code: string; token: string } | null>(
    null
  );
  const [busy, setBusy] = useState(false);

  const [rackCode, setRackCode] = useState("");
  const [rackName, setRackName] = useState("");
  const [rackLocation, setRackLocation] = useState("Аудиторія 314, корпус І");
  const [rowsCount, setRowsCount] = useState(1);
  const [colsCount, setColsCount] = useState(4);
  const [bleMac, setBleMac] = useState("AA:BB:CC:44:55:66");
  const [defaultBaseline, setDefaultBaseline] = useState(300);

  const isManagerOrAdmin = user?.role === "ADMIN" || user?.role === "LAB_MANAGER";
  const canCalibrate =
    user?.role === "ADMIN" || user?.role === "LAB_MANAGER" || user?.role === "TECHNICIAN";
  const isAdmin = user?.role === "ADMIN";
  const cells = scheme?.cells ?? [];
  const activeRack = scheme?.rack ?? racks.find((r) => r.id === selectedRackId) ?? null;

  const freeCount = cells.filter((c) => c.ui_color === "GREEN").length;
  const reservedCount = cells.filter((c) => c.ui_color === "BLUE" || c.ui_color === "YELLOW").length;
  const occupiedCount = cells.filter((c) => c.ui_color === "PURPLE").length;
  const anomalyCount = cells.filter((c) => c.ui_color === "RED").length;
  const lastSeenMs = activeRack?.last_seen_at?.utc ? Date.parse(activeRack.last_seen_at.utc) : NaN;
  const ageSec = Number.isFinite(lastSeenMs) ? Math.max(0, Math.floor((nowMs - lastSeenMs) / 1000)) : null;
  const espOnline = ageSec !== null && ageSec <= 20;
  const espLag = ageSec !== null && ageSec > 20 && ageSec <= 90;

  const handleQrSearch = async (e: FormEvent) => {
    e.preventDefault();
    if (!qrSearch.trim()) return;
    setBusy(true);
    try {
      const found = await api.cells.lookupByQr(qrSearch.trim());
      setInspectTab("overview");
      setInspectCell(found.cell);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "QR lookup failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCreateRack = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const created = await api.racks.create({
        code: rackCode.trim(),
        name: rackName.trim(),
        location: rackLocation.trim(),
        rows_count: rowsCount,
        cols_count: colsCount,
        ble_mac_address: bleMac.trim(),
        default_baseline_mm: defaultBaseline,
      });
      setNewRackOpen(false);
      setIssuedTokenModal({ code: created.code, token: created.device_token });
      onSelectRackId(created.id);
      await onRefresh();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Create rack failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRegenToken = async () => {
    if (!activeRack) return;
    setBusy(true);
    try {
      const updated = await api.racks.regenerateToken(activeRack.id);
      setIssuedTokenModal({ code: updated.code, token: updated.device_token });
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Regenerate token failed");
    } finally {
      setBusy(false);
    }
  };

  const gridColsClass =
    (activeRack?.cols_count ?? 4) <= 2
      ? "grid-cols-1 sm:grid-cols-2"
      : (activeRack?.cols_count ?? 4) === 3
        ? "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3"
        : "grid-cols-1 sm:grid-cols-2 xl:grid-cols-4";

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("rackTitle")}</h1>
          {activeRack && (
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 font-mono">
              {activeRack.name} · {activeRack.location} · FW {activeRack.firmware_version} · MAC{" "}
              {activeRack.ble_mac_address}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedRackId}
            onChange={(e) => onSelectRackId(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-mono font-semibold"
          >
            {racks.map((r) => (
              <option key={r.id} value={r.id}>
                {r.code} ({r.rows_count}×{r.cols_count})
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => void onRefresh()}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-sky-500 text-xs font-semibold flex items-center gap-1.5 transition"
          >
            <RefreshCw className="w-3.5 h-3.5 text-sky-500" />
            {t("refresh")}
          </button>

          <button
            type="button"
            onClick={() => setQrPrintOpen(true)}
            disabled={!activeRack}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-sky-500 text-xs font-semibold flex items-center gap-1.5 transition"
          >
            <Printer className="w-3.5 h-3.5 text-sky-500" />
            {t("printQrBtn")}
          </button>

          {canCalibrate && activeRack && (
            <button
              type="button"
              onClick={() => setRemoteCalibOpen(true)}
              className="px-3 py-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20 text-xs font-semibold flex items-center gap-1.5 transition"
            >
              <Gauge className="w-3.5 h-3.5" />
              {t("calibrateEmptyBtn")}
            </button>
          )}

          {isManagerOrAdmin && activeRack && (
            <button
              type="button"
              onClick={() => setEditMode((v) => !v)}
              className={`px-3 py-2 rounded-xl border text-xs font-semibold flex items-center gap-1.5 transition ${
                editMode
                  ? "bg-indigo-600 text-white border-indigo-500 shadow"
                  : "border-indigo-500/40 bg-indigo-500/10 text-indigo-400 hover:bg-indigo-500/20"
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              {t("editLayoutBtn")}
            </button>
          )}

          {isManagerOrAdmin && (
            <button
              type="button"
              onClick={() => setNewRackOpen(true)}
              className="px-3 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1.5 transition"
            >
              <Plus className="w-3.5 h-3.5" />
              {t("newRackBtn").replace("+ ", "")}
            </button>
          )}

          {isAdmin && activeRack && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleRegenToken()}
              className="px-3 py-2 rounded-xl border border-amber-500/40 bg-amber-500/10 text-amber-500 hover:bg-amber-500/20 text-xs font-semibold flex items-center gap-1.5 transition"
            >
              <KeyRound className="w-3.5 h-3.5" />
              {t("regenTokenBtn")}
            </button>
          )}
        </div>
      </div>

      {activeRack && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/85 dark:bg-[#0E1629]/85 p-3.5 sm:p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <div
              className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs font-mono font-bold ${
                espOnline
                  ? "bg-emerald-500/15 text-emerald-500 border-emerald-500/30"
                  : espLag
                    ? "bg-amber-500/15 text-amber-500 border-amber-500/30"
                    : "bg-rose-500/15 text-rose-500 border-rose-500/30"
              }`}
            >
              <Cpu className="w-4 h-4" />
              {espOnline ? t("espOnline") : espLag ? t("espLag") : t("espOffline")}
              {ageSec !== null && <span>· {ageSec}s</span>}
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-mono">
              {t("hardwareDiagTitle")} · FW {activeRack.firmware_version} · {activeRack.ble_mac_address}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {cells.map((c) => {
              const health = sensorHealth.find((s) => s.cell_id === c.id);
              const isErr = c.physical_state === "SENSOR_ERROR";
              const isWarn =
                !isErr &&
                health &&
                (health.health_status === "NOISY" || health.health_status === "DRIFT_WARNING");
              return (
                <div
                  key={c.id}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-mono font-semibold ${
                    isErr
                      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
                      : isWarn
                        ? "bg-amber-500/15 text-amber-400 border-amber-500/30"
                        : "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                  }`}
                >
                  <Radio className="w-3 h-3" />
                  <span>{c.cell_code}</span>
                  <span>
                    {isErr
                      ? "ERROR"
                      : health
                        ? `${health.health_status} σ=${health.std_dev_mm.toFixed(2)}`
                        : "OK"}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 2xl:gap-4">
        <div className="p-3.5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/70">
          <div className="text-[11px] text-slate-500">{t("totalCells")}</div>
          <div className="text-2xl font-extrabold font-mono mt-0.5">{cells.length}</div>
        </div>
        <div className="p-3.5 rounded-2xl border border-emerald-500/30 bg-emerald-500/5">
          <div className="text-[11px] text-emerald-500 font-semibold">{t("freeCells")}</div>
          <div className="text-2xl font-extrabold font-mono text-emerald-500 mt-0.5">{freeCount}</div>
        </div>
        <div className="p-3.5 rounded-2xl border border-sky-500/30 bg-sky-500/5">
          <div className="text-[11px] text-sky-500 font-semibold">{t("reservedCells")}</div>
          <div className="text-2xl font-extrabold font-mono text-sky-500 mt-0.5">{reservedCount}</div>
        </div>
        <div className="p-3.5 rounded-2xl border border-violet-500/30 bg-violet-500/5">
          <div className="text-[11px] text-violet-400 font-semibold">{t("occupiedCells")}</div>
          <div className="text-2xl font-extrabold font-mono text-violet-400 mt-0.5">
            {occupiedCount}
          </div>
        </div>
        <div className="col-span-2 sm:col-span-1 p-3.5 rounded-2xl border border-rose-500/30 bg-rose-500/5">
          <div className="text-[11px] text-rose-500 font-semibold">{t("anomalyCells")}</div>
          <div className="text-2xl font-extrabold font-mono text-rose-500 mt-0.5">{anomalyCount}</div>
        </div>
      </div>

      <form onSubmit={handleQrSearch} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={qrSearch}
            onChange={(e) => setQrSearch(e.target.value)}
            placeholder={t("qrLookupPlaceholder")}
            className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
          />
        </div>
        <button
          type="submit"
          disabled={busy}
          className="px-4 py-2.5 rounded-xl bg-slate-900 dark:bg-slate-800 hover:bg-sky-600 text-white text-xs font-semibold transition"
        >
          {t("qrLookupBtn")}
        </button>
      </form>

      {editMode && activeRack ? (
        <RackLayoutEditor
          rack={activeRack}
          cells={cells}
          motionBySensor={motionBySensor}
          onSaved={async () => {
            setEditMode(false);
            await onRefresh();
          }}
          onCancel={() => setEditMode(false)}
        />
      ) : (
        <div
          className={`grid ${gridColsClass} md:[grid-template-columns:var(--rack-cols)] gap-4 2xl:gap-6`}
          style={{ ["--rack-cols" as string]: `repeat(${Math.max(1, activeRack?.cols_count ?? 4)}, minmax(0, 1fr))` }}
        >
          {cells.map((cell) => (
            <div
              key={cell.id}
              className="md:[grid-row-start:var(--r)] md:[grid-column-start:var(--c)]"
              style={{
                ["--r" as string]: cell.row_index,
                ["--c" as string]: cell.col_index,
              }}
            >
              <ShelfBayCard
                cell={cell}
                sensorHealth={sensorHealth.find((s) => s.cell_id === cell.id)}
                isLiveHighlighted={highlightedCellCode === cell.cell_code}
                onInspect={(c) => {
                  setInspectTab("overview");
                  setInspectCell(c);
                }}
                onQuickBook={(c) => {
                  setInspectTab("book");
                  setInspectCell(c);
                }}
              />
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 2xl:gap-6">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/85 dark:bg-slate-900/75 p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold">{t("liveEventsTitle")}</h2>
            {wsEvents.length > 0 && (
              <button
                type="button"
                onClick={onClearWsEvents}
                className="text-xs text-slate-400 hover:text-rose-400 flex items-center gap-1"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
          <div className="space-y-2 max-h-72 2xl:max-h-96 overflow-y-auto pr-1">
            {wsEvents.length === 0 ? (
              <div className="text-xs text-slate-500 py-8 text-center">
                {locale === "uk"
                  ? "Очікування подій від ESP32 або симулятора через WebSocket..."
                  : "Waiting for live ESP32 WebSocket events..."}
              </div>
            ) : (
              wsEvents.map((ev) => (
                <div
                  key={ev.id}
                  className="p-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70 text-xs font-mono flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <span className="font-bold text-sky-500">{ev.payload.event}</span>{" "}
                    {ev.payload.cell_code && (
                      <span className="font-bold text-slate-900 dark:text-white">
                        [{ev.payload.cell_code}]
                      </span>
                    )}{" "}
                    {ev.payload.distance_mm !== undefined && (
                      <span className="text-slate-500">
                        d={ev.payload.distance_mm}mm h={ev.payload.estimated_height_mm}mm
                      </span>
                    )}
                    {ev.payload.to_state && (
                      <span className="text-emerald-500">
                        {ev.payload.from_state} → {ev.payload.to_state}
                      </span>
                    )}
                    {ev.payload.new_baseline_mm !== undefined && (
                      <span className="text-amber-400">
                        base={ev.payload.new_baseline_mm}mm
                      </span>
                    )}
                  </div>
                  <span className="text-[10px] text-slate-400 shrink-0">{ev.receivedAt}</span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/85 dark:bg-slate-900/75 p-4">
          <h2 className="text-sm font-bold mb-3">{t("transitionsTitle")}</h2>
          <div className="max-h-72 2xl:max-h-96 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-800">
            <table className="w-full text-xs">
              <thead className="bg-slate-100 dark:bg-slate-950 text-slate-500">
                <tr>
                  <th className="text-left p-2">State</th>
                  <th className="text-left p-2">Distance</th>
                  <th className="text-left p-2">Height</th>
                  <th className="text-left p-2">Hold</th>
                  <th className="text-left p-2">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800 font-mono">
                {transitions.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="p-6 text-center text-slate-500 font-sans">
                      {t("noData")}
                    </td>
                  </tr>
                ) : (
                  transitions.slice(0, 15).map((tr) => {
                    const matchedCell = cells.find((c) => c.id === tr.cell_id);
                    return (
                      <tr key={tr.id}>
                        <td className="p-2">
                          <span className="font-bold text-sky-500 mr-1">
                            {matchedCell?.cell_code ?? "?"}
                          </span>
                          {tr.from_state} → {tr.to_state}
                        </td>
                        <td className="p-2">
                          {tr.prev_distance.display_value} → {tr.new_distance.display_value}{" "}
                          {tr.new_distance.display_unit}
                        </td>
                        <td className="p-2">
                          {tr.derived_height.display_value} {tr.derived_height.display_unit}
                        </td>
                        <td className="p-2">{tr.stabilization_ms}ms</td>
                        <td className="p-2 text-slate-500">{tr.occurred_at.local}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <CellInspectorModal
        cell={
          inspectCell
            ? cells.find((c) => c.id === inspectCell.id) ?? inspectCell
            : null
        }
        items={items}
        initialTab={inspectTab}
        onClose={() => setInspectCell(null)}
        onUpdated={onRefresh}
      />

      {qrPrintOpen && (
        <QrPrintModal rack={activeRack} cells={cells} onClose={() => setQrPrintOpen(false)} />
      )}

      <RemoteCalibrationModal
        open={remoteCalibOpen}
        rack={activeRack}
        cells={cells}
        espOnline={espOnline}
        externalJob={calibrationJob}
        onJobChange={onCalibrationJobChange}
        onRefreshRack={onRefresh}
        onClose={() => setRemoteCalibOpen(false)}
      />

      {newRackOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-white dark:bg-[#0E1629] p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">{t("newRackBtn")}</h3>
              <button type="button" onClick={() => setNewRackOpen(false)}>
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            <form onSubmit={handleCreateRack} className="space-y-3 text-xs">
              <input
                required
                placeholder="rack-lab-02"
                value={rackCode}
                onChange={(e) => setRackCode(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
              />
              <input
                required
                placeholder="Назва стелажа"
                value={rackName}
                onChange={(e) => setRackName(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              />
              <input
                required
                placeholder="Локація"
                value={rackLocation}
                onChange={(e) => setRackLocation(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              />
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="number"
                  min={1}
                  max={12}
                  value={rowsCount}
                  onChange={(e) => setRowsCount(Number(e.target.value))}
                  className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                />
                <input
                  type="number"
                  min={1}
                  max={12}
                  value={colsCount}
                  onChange={(e) => setColsCount(Number(e.target.value))}
                  className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                />
                <input
                  type="number"
                  min={50}
                  max={2000}
                  value={defaultBaseline}
                  onChange={(e) => setDefaultBaseline(Number(e.target.value))}
                  className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                />
              </div>
              <input
                required
                value={bleMac}
                onChange={(e) => setBleMac(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
              />
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 rounded-xl bg-sky-600 text-white font-semibold"
              >
                {t("save")}
              </button>
            </form>
          </div>
        </div>
      )}

      {issuedTokenModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-amber-500/40 bg-white dark:bg-[#0E1629] p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-amber-500">
                ESP32 X-Device-Token ({issuedTokenModal.code})
              </h3>
              <button type="button" onClick={() => setIssuedTokenModal(null)}>
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            <div className="p-3 rounded-xl bg-slate-950 text-emerald-400 font-mono text-xs break-all border border-slate-800">
              {issuedTokenModal.token}
            </div>
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard.writeText(issuedTokenModal.token);
                notify("info", "Copied X-Device-Token");
              }}
              className="w-full py-2 rounded-xl bg-sky-600 text-white text-xs font-semibold"
            >
              Copy Token
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
