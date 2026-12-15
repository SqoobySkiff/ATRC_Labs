import { FormEvent, useEffect, useState } from "react";
import QRCode from "qrcode";
import { Check, Copy, QrCode, Sliders, X } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { CalibrationLogOut, CellOut, CellQrLookupOut, ItemOut } from "../types/api";

interface CellInspectorModalProps {
  cell: CellOut | null;
  items: ItemOut[];
  initialTab?: "overview" | "book" | "calibrate";
  onClose: () => void;
  onUpdated: () => Promise<void>;
}

export function CellInspectorModal({
  cell,
  items,
  initialTab = "overview",
  onClose,
  onUpdated,
}: CellInspectorModalProps) {
  const { user, locale, notify, t } = useApp();
  const [tab, setTab] = useState<"overview" | "book" | "calibrate">(initialTab);
  const [qrDataUrl, setQrDataUrl] = useState<string>("");
  const [qrLookup, setQrLookup] = useState<CellQrLookupOut | null>(null);
  const [calibLogs, setCalibLogs] = useState<CalibrationLogOut[]>([]);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);

  const [selectedItemId, setSelectedItemId] = useState<string>("");
  const [durationHours, setDurationHours] = useState<number>(2);

  const [baselineMm, setBaselineMm] = useState<number>(300);
  const [deltaMm, setDeltaMm] = useState<number>(25);
  const [hystMm, setHystMm] = useState<number>(10);
  const [debounceMs, setDebounceMs] = useState<number>(3000);

  const canCalibrate =
    user?.role === "ADMIN" || user?.role === "LAB_MANAGER" || user?.role === "TECHNICIAN";

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab, cell?.id]);

  useEffect(() => {
    if (!cell) return;
    setBaselineMm(cell.baseline.mm);
    setDeltaMm(cell.threshold_delta.mm);
    setHystMm(cell.hysteresis.mm);
    setDebounceMs(cell.debounce_ms);

    const activeItems = items.filter((i) => i.is_active);
    if (activeItems.length > 0 && !selectedItemId) {
      setSelectedItemId(activeItems[0].id);
    }

    void QRCode.toDataURL(cell.qr_uri, {
      width: 200,
      margin: 1,
      color: { dark: "#0f172a", light: "#ffffff" },
    }).then(setQrDataUrl);

    void api.cells
      .lookupByQr(cell.qr_token)
      .then(setQrLookup)
      .catch(() => setQrLookup(null));

    void api.cells
      .listCalibrationLogs(cell.id)
      .then(setCalibLogs)
      .catch(() => setCalibLogs([]));
  }, [cell, items, selectedItemId]);

  if (!cell) return null;

  const handleCopyUri = async () => {
    await navigator.clipboard.writeText(cell.qr_uri);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  const handleConfirmPlacement = async (
    eventType: "PLACEMENT_CONFIRMED" | "REMOVAL_CONFIRMED"
  ) => {
    if (!qrLookup?.active_booking_id) return;
    setBusy(true);
    try {
      const res = await api.bookings.confirmPlacement(qrLookup.active_booking_id, eventType);
      notify(
        "success",
        `${cell.cell_code}: ${res.event_type}`,
        `sensor_verified=${String(res.sensor_verified)}`
      );
      await onUpdated();
      const refreshed = await api.cells.lookupByQr(cell.qr_token);
      setQrLookup(refreshed);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Operation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCreateBooking = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedItemId) return;
    setBusy(true);
    try {
      const now = new Date();
      const start = new Date(now.getTime() - 10 * 1000).toISOString();
      const end = new Date(now.getTime() + durationHours * 3600 * 1000).toISOString();
      await api.bookings.create({
        cell_id: cell.id,
        item_id: selectedItemId,
        start_time: start,
        end_time: end,
      });
      notify(
        "success",
        locale === "uk" ? `Комірку ${cell.cell_code} заброньовано` : `Cell ${cell.cell_code} booked`
      );
      await onUpdated();
      onClose();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Booking failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCalibrate = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.cells.calibrate(cell.id, {
        baseline_mm: baselineMm,
        threshold_delta_mm: deltaMm,
        hysteresis_mm: hystMm,
        debounce_ms: debounceMs,
      });
      notify(
        "success",
        locale === "uk"
          ? `Калібрування ${cell.cell_code} збережено (WEB_ADMIN)`
          : `Calibration ${cell.cell_code} saved (WEB_ADMIN)`
      );
      const logs = await api.cells.listCalibrationLogs(cell.id);
      setCalibLogs(logs);
      await onUpdated();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Calibration failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#0E1629] shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div>
            <div className="text-xs font-mono uppercase tracking-widest text-sky-500">
              {cell.rack_code} · Row {cell.row_index} Col {cell.col_index}
            </div>
            <h3 className="text-xl font-extrabold text-slate-900 dark:text-white">
              {locale === "uk" ? `Комірка ${cell.cell_code}` : `Cell ${cell.cell_code}`} ·{" "}
              <span className="font-mono text-sm text-sky-400">{cell.fsm_state}</span>
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="px-6 pt-3 border-b border-slate-200 dark:border-slate-800 flex gap-2">
          <button
            type="button"
            onClick={() => setTab("overview")}
            className={`px-3 py-2 text-xs font-semibold border-b-2 transition ${
              tab === "overview"
                ? "border-sky-500 text-sky-500"
                : "border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            }`}
          >
            <span className="flex items-center gap-1.5">
              <QrCode className="w-3.5 h-3.5" />
              {locale === "uk" ? "Огляд та QR" : "Overview & QR"}
            </span>
          </button>
          <button
            type="button"
            onClick={() => setTab("book")}
            className={`px-3 py-2 text-xs font-semibold border-b-2 transition ${
              tab === "book"
                ? "border-sky-500 text-sky-500"
                : "border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            }`}
          >
            {t("bookNowBtn")}
          </button>
          {canCalibrate && (
            <button
              type="button"
              onClick={() => setTab("calibrate")}
              className={`px-3 py-2 text-xs font-semibold border-b-2 transition ${
                tab === "calibrate"
                  ? "border-sky-500 text-sky-500"
                  : "border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
              }`}
            >
              <span className="flex items-center gap-1.5">
                <Sliders className="w-3.5 h-3.5" />
                {locale === "uk" ? "Калібрування та логи" : "Calibration & Logs"}
              </span>
            </button>
          )}
        </div>

        <div className="p-6 overflow-y-auto space-y-5">
          {tab === "overview" && (
            <div className="grid grid-cols-1 sm:grid-cols-12 gap-5 items-start">
              <div className="sm:col-span-5 flex flex-col items-center p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70">
                {qrDataUrl && (
                  <img
                    src={qrDataUrl}
                    alt={cell.qr_token}
                    className="w-40 h-40 rounded-lg bg-white p-2 shadow"
                  />
                )}
                <div className="mt-3 text-[11px] font-mono text-slate-500 text-center break-all">
                  {cell.qr_token}
                </div>
                <button
                  type="button"
                  onClick={() => void handleCopyUri()}
                  className="mt-2 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-semibold flex items-center gap-1.5 hover:border-sky-500 transition"
                >
                  {copied ? (
                    <Check className="w-3.5 h-3.5 text-emerald-500" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                  {copied ? "Copied!" : "Copy QR URI"}
                </button>
              </div>

              <div className="sm:col-span-7 space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">{t("baseline")}</div>
                    <div className="font-mono text-base font-bold mt-0.5">
                      {cell.baseline.display_value} {cell.baseline.display_unit}
                    </div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">{t("distance")}</div>
                    <div className="font-mono text-base font-bold text-sky-500 mt-0.5">
                      {cell.last_distance
                        ? `${cell.last_distance.display_value} ${cell.last_distance.display_unit}`
                        : "—"}
                    </div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">{t("height")}</div>
                    <div className="font-mono text-base font-bold text-emerald-500 mt-0.5">
                      {cell.estimated_object_height
                        ? `${cell.estimated_object_height.display_value} ${cell.estimated_object_height.display_unit}`
                        : "0"}
                    </div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">{t("debounce")}</div>
                    <div className="font-mono text-base font-bold mt-0.5">{cell.debounce_ms} ms</div>
                  </div>
                </div>

                <div className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 space-y-2">
                  <div className="font-bold text-slate-800 dark:text-slate-200">
                    {locale === "uk" ? "Активне бронювання" : "Active Booking"}
                  </div>
                  {qrLookup?.active_booking_id ? (
                    <>
                      <div>
                        <span className="text-slate-500">Status: </span>
                        <span className="font-mono font-bold text-sky-500">
                          {qrLookup.active_booking_status}
                        </span>
                      </div>
                      {qrLookup.expected_item_name && (
                        <div>
                          <span className="text-slate-500">Item: </span>
                          <span className="font-semibold">{qrLookup.expected_item_name}</span>{" "}
                          {qrLookup.expected_item_height && (
                            <span className="font-mono text-slate-400">
                              ({qrLookup.expected_item_height.display_value}{" "}
                              {qrLookup.expected_item_height.display_unit})
                            </span>
                          )}
                        </div>
                      )}
                      <div className="pt-2 flex flex-wrap gap-2">
                        {qrLookup.active_booking_status === "ACTIVE" && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void handleConfirmPlacement("PLACEMENT_CONFIRMED")}
                            className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                          >
                            {t("confirmPlacement")}
                          </button>
                        )}
                        {qrLookup.active_booking_status === "CONFIRMED" && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void handleConfirmPlacement("REMOVAL_CONFIRMED")}
                            className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white font-semibold"
                          >
                            {t("confirmRemoval")}
                          </button>
                        )}
                      </div>
                    </>
                  ) : (
                    <div className="text-slate-500">
                      {locale === "uk" ? "Немає активного бронювання" : "No active booking"}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {tab === "book" && (
            <form onSubmit={handleCreateBooking} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-500 mb-1.5">
                  {locale === "uk" ? "Обладнання з каталогу" : "Equipment Item"}
                </label>
                <select
                  value={selectedItemId}
                  onChange={(e) => setSelectedItemId(e.target.value)}
                  required
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm"
                >
                  {items
                    .filter((i) => i.is_active)
                    .map((item) => (
                      <option key={item.id} value={item.id}>
                        [{item.sku}] {item.name} ({item.expected_height.display_value}{" "}
                        {item.expected_height.display_unit})
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-500 mb-1.5">
                  {locale === "uk" ? "Тривалість бронювання (год)" : "Duration (hours)"}
                </label>
                <input
                  type="number"
                  min={1}
                  max={24}
                  value={durationHours}
                  onChange={(e) => setDurationHours(Number(e.target.value))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm font-mono"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-sm font-semibold transition"
              >
                {t("bookNowBtn")} ({cell.cell_code})
              </button>
            </form>
          )}

          {tab === "calibrate" && canCalibrate && (
            <div className="space-y-5">
              <form onSubmit={handleCalibrate} className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Baseline (mm)
                  </label>
                  <input
                    type="number"
                    min={50}
                    max={2000}
                    value={baselineMm}
                    onChange={(e) => setBaselineMm(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Delta (mm)
                  </label>
                  <input
                    type="number"
                    min={10}
                    max={200}
                    value={deltaMm}
                    onChange={(e) => setDeltaMm(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Hyst (mm)
                  </label>
                  <input
                    type="number"
                    min={2}
                    max={50}
                    value={hystMm}
                    onChange={(e) => setHystMm(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Debounce (ms)
                  </label>
                  <input
                    type="number"
                    min={500}
                    max={60000}
                    step={100}
                    value={debounceMs}
                    onChange={(e) => setDebounceMs(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                  />
                </div>
                <div className="col-span-2 sm:col-span-4">
                  <button
                    type="submit"
                    disabled={busy}
                    className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold transition"
                  >
                    {t("save")} (WEB_ADMIN)
                  </button>
                </div>
              </form>

              <div>
                <div className="text-xs font-bold mb-2">
                  {locale === "uk" ? "Журнал калібрувань датчика" : "Sensor Calibration History"}
                </div>
                <div className="max-h-48 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-800">
                  <table className="w-full text-xs">
                    <thead className="bg-slate-100 dark:bg-slate-900 text-slate-500">
                      <tr>
                        <th className="text-left p-2">Source</th>
                        <th className="text-left p-2">Prev → New</th>
                        <th className="text-left p-2">σ</th>
                        <th className="text-left p-2">Time</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 dark:divide-slate-800 font-mono">
                      {calibLogs.length === 0 ? (
                        <tr>
                          <td colSpan={4} className="p-3 text-center text-slate-500 font-sans">
                            {t("noData")}
                          </td>
                        </tr>
                      ) : (
                        calibLogs.map((log) => (
                          <tr key={log.id}>
                            <td className="p-2 font-bold text-sky-500">{log.source}</td>
                            <td className="p-2">
                              {log.prev_baseline_mm.mm} → {log.new_baseline_mm.mm} mm
                            </td>
                            <td className="p-2">
                              {log.sample_sigma_mm !== null ? log.sample_sigma_mm.toFixed(2) : "—"}
                            </td>
                            <td className="p-2 text-slate-500">{log.calibrated_at.local}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
