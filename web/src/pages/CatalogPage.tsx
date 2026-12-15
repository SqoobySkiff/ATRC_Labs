import { FormEvent, useState } from "react";
import { Package, Pencil, Plus, Ruler, Search, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { ItemOut } from "../types/api";

interface CatalogPageProps {
  items: ItemOut[];
  onRefresh: () => Promise<void>;
}

export function CatalogPage({ items, onRefresh }: CatalogPageProps) {
  const { user, locale, notify, t } = useApp();
  const [query, setQuery] = useState("");
  const [modalMode, setModalMode] = useState<"create" | "edit" | null>(null);
  const [editingItem, setEditingItem] = useState<ItemOut | null>(null);
  const [busy, setBusy] = useState(false);

  const [sku, setSku] = useState("");
  const [nameUk, setNameUk] = useState("");
  const [nameEn, setNameEn] = useState("");
  const [category, setCategory] = useState("Вимірювальні прилади");
  const [heightMm, setHeightMm] = useState(80);
  const [tolMm, setTolMm] = useState(15);
  const [description, setDescription] = useState("");

  const canManage = user?.role === "ADMIN" || user?.role === "LAB_MANAGER";

  const filtered = items.filter((item) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      item.name.toLowerCase().includes(q) ||
      item.sku.toLowerCase().includes(q) ||
      item.category.toLowerCase().includes(q)
    );
  });

  const openCreate = () => {
    setModalMode("create");
    setEditingItem(null);
    setSku("");
    setNameUk("");
    setNameEn("");
    setCategory("Вимірювальні прилади");
    setHeightMm(80);
    setTolMm(15);
    setDescription("");
  };

  const openEdit = (item: ItemOut) => {
    setModalMode("edit");
    setEditingItem(item);
    setSku(item.sku);
    setNameUk(item.name_uk);
    setNameEn(item.name_en);
    setCategory(item.category);
    setHeightMm(item.expected_height.mm);
    setTolMm(item.height_tolerance.mm);
    setDescription(item.description ?? "");
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (modalMode === "create") {
        await api.items.create({
          sku: sku.trim(),
          name_uk: nameUk.trim(),
          name_en: nameEn.trim(),
          category: category.trim(),
          expected_height_mm: heightMm,
          height_tolerance_mm: tolMm,
          description: description.trim() || undefined,
        });
        notify("success", locale === "uk" ? "Прилад додано" : "Item created");
      } else if (modalMode === "edit" && editingItem) {
        await api.items.update(editingItem.id, {
          name_uk: nameUk.trim(),
          name_en: nameEn.trim(),
          category: category.trim(),
          expected_height_mm: heightMm,
          height_tolerance_mm: tolMm,
          description: description.trim() || undefined,
        });
        notify("success", locale === "uk" ? "Прилад оновлено" : "Item updated");
      }
      setModalMode(null);
      await onRefresh();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Operation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleDeactivate = async (item: ItemOut) => {
    setBusy(true);
    try {
      await api.items.deactivate(item.id);
      notify("info", `${item.sku} deactivated`);
      await onRefresh();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Deactivate failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("catalogTitle")}</h1>
          <p className="text-xs text-slate-500 mt-1">
            {locale === "uk"
              ? "Еталонні габаритні профілі обладнання для валідації DISC_06"
              : "Reference vertical clearance profiles used by DISC_06 validation"}
          </p>
        </div>
        {canManage && (
          <button
            type="button"
            onClick={openCreate}
            className="px-3.5 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1.5 shadow"
          >
            <Plus className="w-4 h-4" />
            {t("addItemBtn").replace("+ ", "")}
          </button>
        )}
      </div>

      <div className="relative">
        <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="SKU / Name / Category..."
          className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs focus:outline-none focus:ring-2 focus:ring-sky-500"
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-4 2xl:gap-5">
        {filtered.map((item) => (
          <div
            key={item.id}
            className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5 flex flex-col justify-between gap-4 shadow"
          >
            <div>
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="px-2.5 py-0.5 rounded-lg bg-sky-500/15 text-sky-500 border border-sky-500/30 font-mono text-[11px] font-bold">
                  {item.sku}
                </span>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                  {item.category}
                </span>
              </div>
              <h3 className="text-base font-bold flex items-center gap-2">
                <Package className="w-4 h-4 text-sky-500 shrink-0" />
                <span>{item.name}</span>
              </h3>
              {item.description && (
                <p className="text-xs text-slate-500 mt-1.5">{item.description}</p>
              )}
            </div>

            <div className="pt-3 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-mono font-semibold text-emerald-500">
                <Ruler className="w-3.5 h-3.5" />
                {item.expected_height.display_value} ± {item.height_tolerance.display_value}{" "}
                {item.expected_height.display_unit}
              </div>

              {canManage && (
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => openEdit(item)}
                    className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:border-sky-500 text-slate-400 hover:text-sky-400"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleDeactivate(item)}
                    className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:border-rose-500 text-slate-400 hover:text-rose-400"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {modalMode && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-white dark:bg-[#0E1629] p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">
                {modalMode === "create" ? t("addItemBtn") : editingItem?.sku}
              </h3>
              <button type="button" onClick={() => setModalMode(null)}>
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            <form onSubmit={handleSubmit} className="space-y-3 text-xs">
              {modalMode === "create" && (
                <input
                  required
                  placeholder="SKU (напр. PSU-KORAD-06)"
                  value={sku}
                  onChange={(e) => setSku(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                />
              )}
              <input
                required
                placeholder="Назва (UK)"
                value={nameUk}
                onChange={(e) => setNameUk(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              />
              <input
                required
                placeholder="Name (EN)"
                value={nameEn}
                onChange={(e) => setNameEn(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              />
              <input
                required
                placeholder="Категорія"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              />
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-500 mb-1">Height (mm)</label>
                  <input
                    type="number"
                    min={10}
                    max={1800}
                    value={heightMm}
                    onChange={(e) => setHeightMm(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-slate-500 mb-1">Tolerance (mm)</label>
                  <input
                    type="number"
                    min={5}
                    max={150}
                    value={tolMm}
                    onChange={(e) => setTolMm(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                  />
                </div>
              </div>
              <input
                placeholder="Опис (опціонально)"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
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
    </div>
  );
}
