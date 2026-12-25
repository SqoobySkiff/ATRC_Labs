import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Gauge,
  Loader2,
  Play,
  Radio,
  RotateCcw,
  X,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { CellOut, RackOut, RemoteCalibrationJobOut } from "../types/api";

interface RemoteCalibrationModalProps {
  open: boolean;
  rack: RackOut | null;
  cells: CellOut[];
  espOnline: boolean;
  externalJob: RemoteCalibrationJobOut | null;
  onJobChange: (job: RemoteCalibrationJobOut | null) => void;
  onRefreshRack: () => Promise<void>;
  onClose: () => void;
}

export function RemoteCalibrationModal({
  open,
  rack,
  cells,
  espOnline,
  externalJob,
  onJobChange,
  onRefreshRack,
  onClose,
}: RemoteCalibrationModalProps) {
  const { locale, notify, t } = useApp();
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [job, setJob] = useState<RemoteCalibrationJobOut | null>(externalJob);
  const [busy, setBusy] = useState(false);
  const [localFallbackMode, setLocalFallbackMode] = useState(false);
  const [elapsedQueuedSec, setElapsedQueuedSec] = useState(0);

  const orderedCells = [...cells].sort(
    (a, b) => a.row_index - b.row_index || a.col_index - b.col_index
  );

  useEffect(() => {
    if (!open) return;
    setSelectedIds(
      cells
        .filter((c) => c.physical_state === "EMPTY")
        .map((c) => c.id)
    );
    setLocalFallbackMode(false);
    if (rack) {
      void api.racks
        .getRemoteCalibration(rack.id)
        .then((existing) => {
          if (existing && (existing.status === "QUEUED" || existing.status === "RUNNING")) {
            setJob(existing);
            onJobChange(existing);
          } else {
            setJob(null);
          }
        })
        .catch(() => undefined);
    }
  }, [open, rack?.id]);

  useEffect(() => {
    if (externalJob && job && externalJob.job_id === job.job_id) {
      setJob(externalJob);
    }
  }, [externalJob]);

  useEffect(() => {
    if (!open || !rack || !job || localFallbackMode) return;
    if (job.status !== "QUEUED" && job.status !== "RUNNING") return;

    const pollTimer = window.setInterval(() => {
      void api.racks
        .getRemoteCalibration(rack.id)
        .then((latest) => {
          if (latest) {
            setJob(latest);
            onJobChange(latest);
            if (latest.status === "COMPLETED" || latest.status === "PARTIAL_FAILED") {
              void onRefreshRack();
            }
          }
        })
        .catch(() => undefined);
    }, 1200);

    return () => window.clearInterval(pollTimer);
  }, [open, rack, job?.job_id, job?.status, localFallbackMode, onJobChange, onRefreshRack]);

  useEffect(() => {
    if (!job || job.status !== "QUEUED") {
      setElapsedQueuedSec(0);
      return;
    }
    const tick = window.setInterval(() => {
      const createdMs = Date.parse(job.created_at_utc);
      if (Number.isFinite(createdMs)) {
        setElapsedQueuedSec(Math.max(0, Math.floor((Date.now() - createdMs) / 1000)));
      } else {
        setElapsedQueuedSec((s) => s + 1);
      }
    }, 1000);
    return () => window.clearInterval(tick);
  }, [job?.job_id, job?.status, job?.created_at_utc]);

  if (!open || !rack) return null;

  const isRunning = job !== null && (job.status === "QUEUED" || job.status === "RUNNING");
  const isFinished =
    job !== null &&
    (job.status === "COMPLETED" || job.status === "PARTIAL_FAILED" || job.status === "CANCELLED");

  const toggleCell = (cellId: string) => {
    setSelectedIds((prev) =>
      prev.includes(cellId) ? prev.filter((id) => id !== cellId) : [...prev, cellId]
    );
  };

  const handleStartRemoteJob = async () => {
    if (selectedIds.length === 0) return;
    setBusy(true);
    setLocalFallbackMode(false);
    try {
      const started = await api.racks.startRemoteCalibration(rack.id, {
        only_empty: false,
        cell_ids: selectedIds,
      });
      setJob(started);
      onJobChange(started);
      notify(
        "info",
        locale === "uk"
          ? `Команду калібрування (${started.total_cells} комірок) поставлено в чергу ESP32`
          : `Queued ESP32 calibration for ${started.total_cells} cells`
      );
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to start remote calibration");
    } finally {
      setBusy(false);
    }
  };

  const handleCancelJob = async () => {
    if (!rack) return;
    setBusy(true);
    try {
      const cancelled = await api.racks.cancelRemoteCalibration(rack.id);
      setJob(cancelled);
      onJobChange(cancelled);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to cancel job");
    } finally {
      setBusy(false);
    }
  };

  const handleApplyLiveFallback = async () => {
    const targets = orderedCells.filter(
      (c) => selectedIds.includes(c.id) && c.last_distance !== null
    );
    if (targets.length === 0) return;
    setBusy(true);
    setLocalFallbackMode(true);

    if (job && (job.status === "QUEUED" || job.status === "RUNNING")) {
      await api.racks.cancelRemoteCalibration(rack.id).catch(() => undefined);
    }

    const nowIso = new Date().toISOString();
    let localJob: RemoteCalibrationJobOut = {
      job_id: `live-${Date.now()}`,
      rack_id: rack.id,
      rack_code: rack.code,
      status: "RUNNING",
      total_cells: targets.length,
      completed_cells: 0,
      failed_cells: 0,
      progress_pct: 0,
      created_at_utc: nowIso,
      updated_at_utc: nowIso,
      cells: targets.map((c, idx) => ({
        cell_id: c.id,
        cell_code: c.cell_code,
        sensor_code: c.sensor_code || c.cell_code,
        status: idx === 0 ? "CALIBRATING" : "PENDING",
        prev_baseline_mm: c.baseline.mm,
        new_baseline_mm: null,
        sample_sigma_mm: null,
        error: null,
        finished_at_utc: null,
      })),
    };
    setJob(localJob);

    let done = 0;
    let failed = 0;
    for (let i = 0; i < targets.length; i += 1) {
      const cell = targets[i];
      const liveDist = cell.last_distance?.mm ?? cell.baseline.mm;
      try {
        await api.cells.calibrate(cell.id, {
          baseline_mm: liveDist,
          threshold_delta_mm: cell.threshold_delta.mm,
          hysteresis_mm: cell.hysteresis.mm,
          debounce_ms: cell.debounce_ms,
        });
        done += 1;
        localJob = {
          ...localJob,
          completed_cells: done,
          progress_pct: Math.round(((done + failed) / targets.length) * 100),
          cells: localJob.cells.map((entry, idx) =>
            idx === i
              ? {
                  ...entry,
                  status: "DONE",
                  new_baseline_mm: liveDist,
                  finished_at_utc: new Date().toISOString(),
                }
              : idx === i + 1
                ? { ...entry, status: "CALIBRATING" }
                : entry
          ),
        };
      } catch (err) {
        failed += 1;
        localJob = {
          ...localJob,
          failed_cells: failed,
          progress_pct: Math.round(((done + failed) / targets.length) * 100),
          cells: localJob.cells.map((entry, idx) =>
            idx === i
              ? {
                  ...entry,
                  status: "FAILED",
                  error: err instanceof Error ? err.message : "Failed",
                }
              : idx === i + 1
                ? { ...entry, status: "CALIBRATING" }
                : entry
          ),
        };
      }
      setJob(localJob);
    }

    localJob = {
      ...localJob,
      status: failed === 0 ? "COMPLETED" : "PARTIAL_FAILED",
      progress_pct: 100,
    };
    setJob(localJob);
    setBusy(false);
    await onRefreshRack();
    notify(
      failed === 0 ? "success" : "warning",
      locale === "uk"
        ? `Бази оновлено за поточними вимірами (${done}/${targets.length})`
        : `Baselines updated from live readings (${done}/${targets.length})`
    );
  };

  const fwParts = rack.firmware_version.split(".").map((p) => Number.parseInt(p, 10));
  const firmwareNeedsUpdate =
    fwParts.length < 2 ||
    Number.isNaN(fwParts[0]) ||
    Number.isNaN(fwParts[1]) ||
    fwParts[0] < 1 ||
    (fwParts[0] === 1 && fwParts[1] < 4);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#0B1325] shadow-2xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-sky-500/15 border border-sky-500/30 flex items-center justify-center">
              <Gauge className="w-5 h-5 text-sky-400" />
            </div>
            <div>
              <h3 className="text-base font-extrabold text-slate-900 dark:text-white">
                {t("remoteCalibTitle")}
              </h3>
              <div className="text-xs font-mono text-slate-500 flex flex-wrap items-center gap-2 mt-0.5">
                <span>{rack.code}</span>
                <span>·</span>
                <span className={espOnline ? "text-emerald-400 font-bold" : "text-rose-400 font-bold"}>
                  {espOnline ? "ESP32 ONLINE" : "ESP32 OFFLINE"}
                </span>
                <span>·</span>
                <span>FW {rack.firmware_version}</span>
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-5 max-h-[80vh] overflow-y-auto">
          {!job && (
            <>
              {firmwareNeedsUpdate && (
                <div className="p-3.5 rounded-xl border border-amber-500/40 bg-amber-500/10 text-xs text-amber-200 flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                  <div>
                    {locale === "uk"
                      ? `Зараз на ESP32 версія FW ${rack.firmware_version}. Для автоматичного 25-точкового калібрування через Wi-Fi завантаж прошивку v1.4.0 з firmware/smartrack_node/smartrack_node.ino (або скористайся кнопкою швидкого нуля з живих вимірів нижче).`
                      : `ESP32 is currently running FW ${rack.firmware_version}. Flash firmware v1.4.0 for wireless 25-sample Wi-Fi calibration, or use live zero calibration below.`}
                  </div>
                </div>
              )}

              <div>
                <div className="flex items-center justify-between mb-2.5">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                    {locale === "uk"
                      ? "Оберіть порожні комірки для обнулення"
                      : "Select empty compartments to zero-calibrate"}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedIds(
                        orderedCells
                          .filter((c) => c.physical_state === "EMPTY")
                          .map((c) => c.id)
                      )
                    }
                    className="text-xs font-semibold text-sky-400 hover:underline"
                  >
                    {locale === "uk" ? "Лише порожні" : "Empty only"}
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {orderedCells.map((c) => {
                    const checked = selectedIds.includes(c.id);
                    const isEmpty = c.physical_state === "EMPTY";
                    return (
                      <label
                        key={c.id}
                        className={`p-3 rounded-xl border cursor-pointer flex items-center justify-between gap-3 transition ${
                          checked
                            ? "border-sky-500/60 bg-sky-500/10"
                            : "border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 opacity-75"
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleCell(c.id)}
                            className="rounded border-slate-600 text-sky-500 focus:ring-sky-500"
                          />
                          <div>
                            <div className="text-sm font-extrabold font-mono text-slate-900 dark:text-white flex items-center gap-2">
                              <span>{c.cell_code}</span>
                              {c.sensor_code && c.sensor_code !== c.cell_code && (
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-400">
                                  ← {c.sensor_code}
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] font-mono text-slate-400">
                              {t("baseline")}: {c.baseline.mm} mm · {t("distance")}:{" "}
                              {c.last_distance ? `${c.last_distance.mm} mm` : "—"}
                            </div>
                          </div>
                        </div>

                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border ${
                            isEmpty
                              ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                              : "bg-amber-500/15 text-amber-400 border-amber-500/30"
                          }`}
                        >
                          {c.physical_state}
                        </span>
                      </label>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2 border-t border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  disabled={busy || selectedIds.length === 0}
                  onClick={() => void handleApplyLiveFallback()}
                  className="px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 hover:border-sky-500 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-40 transition"
                >
                  <Radio className="w-3.5 h-3.5 text-sky-400" />
                  {t("remoteCalibQuickFallbackBtn")}
                </button>
                <button
                  type="button"
                  disabled={busy || selectedIds.length === 0}
                  onClick={() => void handleStartRemoteJob()}
                  className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500 disabled:opacity-40 text-white text-xs font-semibold flex items-center gap-2 shadow-lg shadow-sky-600/25 transition"
                >
                  <Play className="w-3.5 h-3.5" />
                  {t("remoteCalibStartBtn")} ({selectedIds.length})
                </button>
              </div>
            </>
          )}

          {job && (
            <div className="space-y-4">
              <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-mono font-bold">
                    {isRunning ? (
                      <Loader2 className="w-4 h-4 text-sky-400 animate-spin" />
                    ) : job.status === "COMPLETED" ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 text-amber-400" />
                    )}
                    <span className="text-slate-900 dark:text-white">{job.status}</span>
                    <span className="text-slate-500">
                      · {job.completed_cells + job.failed_cells} / {job.total_cells}
                    </span>
                  </div>
                  <span className="text-lg font-extrabold font-mono text-sky-400">
                    {job.progress_pct}%
                  </span>
                </div>

                <div className="h-3.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden p-0.5">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      job.status === "COMPLETED"
                        ? "bg-gradient-to-r from-emerald-500 to-teal-400"
                        : job.status === "PARTIAL_FAILED" || job.status === "CANCELLED"
                          ? "bg-gradient-to-r from-amber-500 to-rose-500"
                          : "bg-gradient-to-r from-sky-500 via-indigo-500 to-cyan-400 animate-pulse"
                    }`}
                    style={{ width: `${Math.max(4, job.progress_pct)}%` }}
                  />
                </div>
              </div>

              {job.status === "QUEUED" && elapsedQueuedSec >= 6 && (
                <div className="p-3.5 rounded-xl border border-amber-500/40 bg-amber-500/10 text-xs space-y-2.5">
                  <div className="text-amber-200 flex items-start gap-2">
                    <Cpu className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                    <span>
                      {locale === "uk"
                        ? `ESP32 поки не забрала завдання (${elapsedQueuedSec}с). Переконайтесь, що плата підключена до Wi-Fi та прошита новою версією v1.4.0, або застосуйте поточні живі виміри датчиків негайно:`
                        : `ESP32 hasn't claimed the job yet (${elapsedQueuedSec}s). Ensure firmware v1.4.0 is flashed and online, or apply live sensor readings immediately:`}
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleApplyLiveFallback()}
                    className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-400/50 text-amber-200 font-semibold"
                  >
                    {t("remoteCalibQuickFallbackBtn")}
                  </button>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {job.cells.map((c) => {
                  const badgeClass =
                    c.status === "DONE"
                      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                      : c.status === "CALIBRATING"
                        ? "bg-sky-500/20 text-sky-300 border-sky-400/50 animate-pulse"
                        : c.status === "FAILED" || c.status === "CANCELLED"
                          ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
                          : "bg-slate-500/15 text-slate-400 border-slate-500/30";

                  return (
                    <div
                      key={c.cell_id}
                      className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 space-y-1.5"
                    >
                      <div className="flex items-center justify-between">
                        <div className="font-mono font-extrabold text-sm text-slate-900 dark:text-white flex items-center gap-1.5">
                          <span>{c.cell_code}</span>
                          {c.sensor_code !== c.cell_code && (
                            <span className="text-[10px] text-sky-400">({c.sensor_code})</span>
                          )}
                        </div>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border ${badgeClass}`}>
                          {c.status === "CALIBRATING"
                            ? locale === "uk"
                              ? "25 ВИБІРОК..."
                              : "25 SAMPLES..."
                            : c.status}
                        </span>
                      </div>

                      <div className="text-xs font-mono text-slate-400 flex items-center justify-between">
                        <span>
                          {c.prev_baseline_mm} mm →{" "}
                          <strong className="text-slate-900 dark:text-white">
                            {c.new_baseline_mm !== null ? `${c.new_baseline_mm} mm` : "..."}
                          </strong>
                        </span>
                        {c.sample_sigma_mm !== null && (
                          <span className="text-emerald-400">σ = {c.sample_sigma_mm.toFixed(2)} mm</span>
                        )}
                      </div>

                      {c.error && (
                        <div className="text-[11px] font-mono text-rose-400 flex items-center gap-1">
                          <XCircle className="w-3 h-3" />
                          {c.error}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
                {isRunning && !localFallbackMode && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleCancelJob()}
                    className="px-3.5 py-2 rounded-xl border border-rose-500/40 bg-rose-500/10 text-rose-400 hover:bg-rose-500/20 text-xs font-semibold transition"
                  >
                    {t("remoteCalibCancelBtn")}
                  </button>
                )}
                {isFinished && (
                  <button
                    type="button"
                    onClick={() => setJob(null)}
                    className="px-3.5 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold flex items-center gap-1.5 hover:border-sky-500 transition"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    {locale === "uk" ? "Нове калібрування" : "Run Again"}
                  </button>
                )}
                <button
                  type="button"
                  onClick={onClose}
                  className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold transition"
                >
                  {t("close")}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
