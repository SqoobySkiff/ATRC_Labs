import { FormEvent, useCallback, useEffect, useState } from "react";
import { CalendarClock, CheckCircle2, Plus, RefreshCw, X, XCircle } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { BookingOut, CellOut, ItemOut } from "../types/api";

interface BookingsPageProps {
  cells: CellOut[];
  items: ItemOut[];
  onSchemeRefresh: () => Promise<void>;
}

const BOOKING_STATUSES = ["ALL", "ACTIVE", "CONFIRMED", "COMPLETED", "CANCELLED", "EXPIRED"];

export function BookingsPage({ cells, items, onSchemeRefresh }: BookingsPageProps) {
  const { locale, notify, t } = useApp();
  const [bookings, setBookings] = useState<BookingOut[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [modalOpen, setModalOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const [cellId, setCellId] = useState<string>("");
  const [itemId, setItemId] = useState<string>("");
  const [durationHours, setDurationHours] = useState<number>(2);

  const loadBookings = useCallback(async () => {
    try {
      const data = await api.bookings.list(statusFilter === "ALL" ? undefined : statusFilter);
      setBookings(data);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load bookings");
    }
  }, [statusFilter, notify]);

  useEffect(() => {
    void loadBookings();
  }, [loadBookings]);

  useEffect(() => {
    if (cells.length > 0 && !cellId) setCellId(cells[0].id);
    const active = items.filter((i) => i.is_active);
    if (active.length > 0 && !itemId) setItemId(active[0].id);
  }, [cells, items, cellId, itemId]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!cellId || !itemId) return;
    setBusy(true);
    try {
      const now = new Date();
      await api.bookings.create({
        cell_id: cellId,
        item_id: itemId,
        start_time: new Date(now.getTime() - 10 * 1000).toISOString(),
        end_time: new Date(now.getTime() + durationHours * 3600 * 1000).toISOString(),
      });
      notify("success", locale === "uk" ? "Бронювання створено" : "Booking created");
      setModalOpen(false);
      await Promise.all([loadBookings(), onSchemeRefresh()]);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Booking failed");
    } finally {
      setBusy(false);
    }
  };

  const handlePlacement = async (
    id: string,
    eventType: "PLACEMENT_CONFIRMED" | "REMOVAL_CONFIRMED"
  ) => {
    setBusy(true);
    try {
      const res = await api.bookings.confirmPlacement(id, eventType);
      notify(
        "success",
        `${eventType} (${res.booking_status})`,
        `sensor_verified=${String(res.sensor_verified)}`
      );
      await Promise.all([loadBookings(), onSchemeRefresh()]);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Placement error");
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async (id: string) => {
    setBusy(true);
    try {
      await api.bookings.cancel(id);
      notify("info", locale === "uk" ? "Бронювання скасовано" : "Booking cancelled");
      await Promise.all([loadBookings(), onSchemeRefresh()]);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Cancel failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("bookingsTitle")}</h1>
          <p className="text-xs text-slate-500 mt-1">
            {locale === "uk"
              ? "Повний життєвий цикл бронювання з перевіркою габаритів комірки"
              : "Reservation lifecycle with sensor height verification"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadBookings()}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5 text-sky-500" />
            {t("refresh")}
          </button>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="px-3.5 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1.5 shadow"
          >
            <Plus className="w-4 h-4" />
            {t("newBookingBtn").replace("+ ", "")}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {BOOKING_STATUSES.map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setStatusFilter(st)}
            className={`px-3 py-1.5 rounded-xl text-xs font-mono font-semibold border transition ${
              statusFilter === st
                ? "bg-sky-600 text-white border-sky-500"
                : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-500 hover:text-slate-900 dark:hover:text-white"
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {bookings.length === 0 ? (
          <div className="md:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/60 p-10 text-center text-sm text-slate-500">
            {t("noData")}
          </div>
        ) : (
          bookings.map((b) => (
            <div
              key={b.id}
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5 flex flex-col justify-between gap-4 shadow"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded-lg bg-sky-500/15 text-sky-500 border border-sky-500/30 font-mono text-xs font-bold">
                      {b.cell_code ?? "?"}
                    </span>
                    <span className="font-mono text-xs text-slate-400">{b.booked_by_label}</span>
                  </div>
                  <h3 className="text-base font-bold mt-2">{b.item_name ?? b.item_id}</h3>
                </div>
                <span
                  className={`text-[11px] font-mono font-bold px-2.5 py-0.5 rounded-full border ${
                    b.status === "CONFIRMED"
                      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                      : b.status === "ACTIVE"
                        ? "bg-sky-500/15 text-sky-400 border-sky-500/30"
                        : "bg-slate-500/15 text-slate-400 border-slate-500/30"
                  }`}
                >
                  {b.status}
                </span>
              </div>

              <div className="text-xs font-mono text-slate-500 space-y-1">
                <div className="flex items-center gap-2">
                  <CalendarClock className="w-3.5 h-3.5 text-sky-500" />
                  <span>
                    {b.start_time.local} → {b.end_time.local}
                  </span>
                </div>
              </div>

              {(b.status === "ACTIVE" || b.status === "CONFIRMED") && (
                <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
                  {b.status === "ACTIVE" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handlePlacement(b.id, "PLACEMENT_CONFIRMED")}
                      className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      {t("confirmPlacement")}
                    </button>
                  )}
                  {b.status === "CONFIRMED" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handlePlacement(b.id, "REMOVAL_CONFIRMED")}
                      className="px-3 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      {t("confirmRemoval")}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleCancel(b.id)}
                    className="px-3 py-1.5 rounded-xl border border-rose-500/40 text-rose-500 hover:bg-rose-500/10 text-xs font-semibold flex items-center gap-1.5"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    {t("cancelBooking")}
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-white dark:bg-[#0E1629] p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">{t("newBookingBtn")}</h3>
              <button type="button" onClick={() => setModalOpen(false)}>
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-500 mb-1">Cell</label>
                <select
                  value={cellId}
                  onChange={(e) => setCellId(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                >
                  {cells.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.cell_code} (max {c.baseline.mm - 20} mm · {c.logical_status})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-500 mb-1">Equipment</label>
                <select
                  value={itemId}
                  onChange={(e) => setItemId(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
                >
                  {items
                    .filter((i) => i.is_active)
                    .map((i) => (
                      <option key={i.id} value={i.id}>
                        [{i.sku}] {i.name} ({i.expected_height.display_value}{" "}
                        {i.expected_height.display_unit})
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-500 mb-1">
                  {locale === "uk" ? "Тривалість (год)" : "Duration (hours)"}
                </label>
                <input
                  type="number"
                  min={1}
                  max={24}
                  value={durationHours}
                  onChange={(e) => setDurationHours(Number(e.target.value))}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-semibold"
              >
                {t("save")}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
