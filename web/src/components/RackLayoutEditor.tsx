import { useEffect, useState } from "react";
import {
  ArrowLeftRight,
  Check,
  FlipHorizontal2,
  Grid2x2,
  Hand,
  Minus,
  Plus,
  Radio,
  RotateCcw,
  Save,
  SkipForward,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { CellOut, RackOut } from "../types/api";

export interface SensorMotionEntry {
  distanceMm: number;
  heightMm: number;
  atMs: number;
}

export type SensorMotionMap = Record<string, SensorMotionEntry>;

interface DraftCell {
  cell_id: string;
  cell_code: string;
  row_index: number;
  col_index: number;
  sensor_code: string;
  baselineMm: number;
  lastDistanceMm: number | null;
  physicalState: string;
}

interface RackLayoutEditorProps {
  rack: RackOut;
  cells: CellOut[];
  motionBySensor: SensorMotionMap;
  onSaved: () => Promise<void>;
  onCancel: () => void;
}

type EditorMode = "sensors" | "geometry";

export function RackLayoutEditor({
  rack,
  cells,
  motionBySensor,
  onSaved,
  onCancel,
}: RackLayoutEditorProps) {
  const { locale, notify, t } = useApp();
  const [mode, setMode] = useState<EditorMode>("sensors");
  const [rowsCount, setRowsCount] = useState<number>(rack.rows_count);
  const [colsCount, setColsCount] = useState<number>(rack.cols_count);
  const [draftCells, setDraftCells] = useState<DraftCell[]>(() =>
    [...cells]
      .sort((a, b) => a.row_index - b.row_index || a.col_index - b.col_index)
      .map((c) => ({
        cell_id: c.id,
        cell_code: c.cell_code,
        row_index: c.row_index,
        col_index: c.col_index,
        sensor_code: c.sensor_code || c.cell_code,
        baselineMm: c.baseline.mm,
        lastDistanceMm: c.last_distance?.mm ?? null,
        physicalState: c.physical_state,
      }))
  );
  const [selectedCellId, setSelectedCellId] = useState<string | null>(null);
  const [dragCellId, setDragCellId] = useState<string | null>(null);
  const [saving, setSaving] = useState<boolean>(false);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  const [wizardActive, setWizardActive] = useState<boolean>(false);
  const [wizardIndex, setWizardIndex] = useState<number>(0);
  const [wizardStepStartMs, setWizardStepStartMs] = useState<number>(0);
  const [wizardAssignedSensors, setWizardAssignedSensors] = useState<string[]>([]);

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 400);
    return () => window.clearInterval(id);
  }, []);

  const orderedDraft = [...draftCells].sort(
    (a, b) => a.row_index - b.row_index || a.col_index - b.col_index
  );
  const wizardTargetCell = wizardActive ? orderedDraft[wizardIndex] ?? null : null;

  const swapSensorsBetweenCells = (firstId: string, secondId: string) => {
    if (firstId === secondId) return;
    setDraftCells((prev) => {
      const first = prev.find((c) => c.cell_id === firstId);
      const second = prev.find((c) => c.cell_id === secondId);
      if (!first || !second) return prev;
      return prev.map((c) => {
        if (c.cell_id === firstId) {
          return {
            ...c,
            sensor_code: second.sensor_code,
            baselineMm: second.baselineMm,
            lastDistanceMm: second.lastDistanceMm,
            physicalState: second.physicalState,
          };
        }
        if (c.cell_id === secondId) {
          return {
            ...c,
            sensor_code: first.sensor_code,
            baselineMm: first.baselineMm,
            lastDistanceMm: first.lastDistanceMm,
            physicalState: first.physicalState,
          };
        }
        return c;
      });
    });
  };

  const assignSensorToTargetCell = (targetId: string, desiredSensorCode: string) => {
    setDraftCells((prev) => {
      const target = prev.find((c) => c.cell_id === targetId);
      const donor = prev.find((c) => c.sensor_code === desiredSensorCode);
      if (!target || !donor || target.cell_id === donor.cell_id) return prev;
      return prev.map((c) => {
        if (c.cell_id === target.cell_id) {
          return {
            ...c,
            sensor_code: donor.sensor_code,
            baselineMm: donor.baselineMm,
            lastDistanceMm: donor.lastDistanceMm,
            physicalState: donor.physicalState,
          };
        }
        if (c.cell_id === donor.cell_id) {
          return {
            ...c,
            sensor_code: target.sensor_code,
            baselineMm: target.baselineMm,
            lastDistanceMm: target.lastDistanceMm,
            physicalState: target.physicalState,
          };
        }
        return c;
      });
    });
  };

  const moveOrSwapGeometrySlot = (sourceId: string, targetRow: number, targetCol: number) => {
    setDraftCells((prev) => {
      const source = prev.find((c) => c.cell_id === sourceId);
      if (!source) return prev;
      if (source.row_index === targetRow && source.col_index === targetCol) return prev;
      const occupant = prev.find((c) => c.row_index === targetRow && c.col_index === targetCol);
      return prev.map((c) => {
        if (c.cell_id === sourceId) {
          return { ...c, row_index: targetRow, col_index: targetCol };
        }
        if (occupant && c.cell_id === occupant.cell_id) {
          return { ...c, row_index: source.row_index, col_index: source.col_index };
        }
        return c;
      });
    });
  };

  useEffect(() => {
    if (!wizardActive || !wizardTargetCell) return;
    const candidates = Object.entries(motionBySensor)
      .filter(
        ([sensorCode, info]) =>
          info.atMs > wizardStepStartMs && !wizardAssignedSensors.includes(sensorCode)
      )
      .sort((a, b) => a[1].atMs - b[1].atMs);

    if (candidates.length === 0) return;

    const [detectedSensor] = candidates[0];
    assignSensorToTargetCell(wizardTargetCell.cell_id, detectedSensor);
    const nextAssigned = [...wizardAssignedSensors, detectedSensor];
    setWizardAssignedSensors(nextAssigned);
    notify(
      "info",
      locale === "uk"
        ? `${wizardTargetCell.cell_code} ← датчик ${detectedSensor}`
        : `${wizardTargetCell.cell_code} ← sensor ${detectedSensor}`
    );

    if (wizardIndex + 1 >= orderedDraft.length) {
      setWizardActive(false);
      notify(
        "success",
        locale === "uk"
          ? "Майстер завершено! Перевірте схему та натисніть «Зберегти схему»."
          : "Wizard completed! Review and click Save Layout."
      );
      return;
    }

    const nextIdx = wizardIndex + 1;
    setWizardIndex(nextIdx);
    setWizardStepStartMs(Date.now() + 900);
  }, [motionBySensor, wizardActive, wizardIndex, wizardStepStartMs, wizardAssignedSensors, wizardTargetCell, orderedDraft.length, locale, notify]);

  const handleStartWizard = () => {
    setMode("sensors");
    setSelectedCellId(null);
    setWizardAssignedSensors([]);
    setWizardIndex(0);
    setWizardStepStartMs(Date.now());
    setWizardActive(true);
  };

  const handleMirrorRows = () => {
    if (mode === "sensors") {
      setDraftCells((prev) => {
        const byRow = new Map<number, DraftCell[]>();
        prev.forEach((c) => {
          const list = byRow.get(c.row_index) ?? [];
          list.push(c);
          byRow.set(c.row_index, list);
        });
        const next: DraftCell[] = [];
        byRow.forEach((rowCells) => {
          const sorted = [...rowCells].sort((a, b) => a.col_index - b.col_index);
          const n = sorted.length;
          sorted.forEach((cell, idx) => {
            const mirror = sorted[n - 1 - idx];
            next.push({
              ...cell,
              sensor_code: mirror.sensor_code,
              baselineMm: mirror.baselineMm,
              lastDistanceMm: mirror.lastDistanceMm,
              physicalState: mirror.physicalState,
            });
          });
        });
        return next;
      });
    } else {
      setDraftCells((prev) =>
        prev.map((c) => ({ ...c, col_index: colsCount - c.col_index + 1 }))
      );
    }
    setSelectedCellId(null);
  };

  const handleResetOneToOne = () => {
    setDraftCells((prev) => {
      const byCode = new Map<string, DraftCell>();
      prev.forEach((c) => byCode.set(c.sensor_code, c));
      return prev.map((c) => {
        const match = byCode.get(c.cell_code);
        if (!match) return c;
        return {
          ...c,
          sensor_code: match.sensor_code,
          baselineMm: match.baselineMm,
          lastDistanceMm: match.lastDistanceMm,
          physicalState: match.physicalState,
        };
      });
    });
    setSelectedCellId(null);
  };

  const handleResizeGrid = (deltaRows: number, deltaCols: number) => {
    const nextRows = Math.max(1, Math.min(8, rowsCount + deltaRows));
    const nextCols = Math.max(1, Math.min(8, colsCount + deltaCols));
    const maxOccupiedRow = Math.max(...draftCells.map((c) => c.row_index));
    const maxOccupiedCol = Math.max(...draftCells.map((c) => c.col_index));
    if (nextRows < maxOccupiedRow || nextCols < maxOccupiedCol) {
      notify(
        "warning",
        locale === "uk"
          ? `Спочатку перемістіть комірки з рядка ${maxOccupiedRow} / стовпця ${maxOccupiedCol}`
          : `Move cells out of row ${maxOccupiedRow} / col ${maxOccupiedCol} before shrinking`
      );
      return;
    }
    setRowsCount(nextRows);
    setColsCount(nextCols);
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.racks.updateLayout(rack.id, {
        rows_count: rowsCount,
        cols_count: colsCount,
        transfer_sensor_calibration: true,
        cells: draftCells.map((c) => ({
          cell_id: c.cell_id,
          row_index: c.row_index,
          col_index: c.col_index,
          sensor_code: c.sensor_code,
        })),
      });
      notify("success", t("layoutSavedMsg"));
      await onSaved();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save rack layout");
    } finally {
      setSaving(false);
    }
  };

  const maxSlots: Array<{ row: number; col: number }> = [];
  for (let r = 1; r <= rowsCount; r += 1) {
    for (let c = 1; c <= colsCount; c += 1) {
      maxSlots.push({ row: r, col: c });
    }
  }

  return (
    <div className="rounded-2xl border-2 border-sky-500/45 bg-white/95 dark:bg-[#0B1325]/95 p-5 shadow-2xl space-y-5">
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-4">
        <div>
          <h2 className="text-lg font-extrabold tracking-tight flex items-center gap-2 text-slate-900 dark:text-white">
            <ArrowLeftRight className="w-5 h-5 text-sky-500" />
            {t("layoutEditorTitle")}
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            {mode === "sensors"
              ? locale === "uk"
                ? "Перетягніть або послідовно клікніть 2 комірки, щоб поміняти їхні фізичні датчики ESP32 (базові калібрування перенесуться автоматично)."
                : "Drag & drop or click two cells to swap their physical ESP32 sensors (baselines transfer automatically)."
              : locale === "uk"
                ? "Перетягніть комірку або клікніть комірку → цільовий слот, щоб перемістити її у 2D-сітці (ряди × стовпці)."
                : "Drag a cell or click cell → target slot to rearrange compartments in the 2D grid."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-900 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => {
                setMode("sensors");
                setSelectedCellId(null);
              }}
              className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 transition ${
                mode === "sensors"
                  ? "bg-sky-600 text-white shadow"
                  : "text-slate-500 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <ArrowLeftRight className="w-3.5 h-3.5" />
              {t("layoutModeSensors")}
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("geometry");
                setSelectedCellId(null);
              }}
              className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 transition ${
                mode === "geometry"
                  ? "bg-sky-600 text-white shadow"
                  : "text-slate-500 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <Grid2x2 className="w-3.5 h-3.5" />
              {t("layoutModeGeometry")}
            </button>
          </div>

          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 text-xs font-mono">
            <span className="text-slate-500">{t("layoutRowsLabel")}:</span>
            <button
              type="button"
              onClick={() => handleResizeGrid(-1, 0)}
              className="p-0.5 rounded hover:bg-slate-200 dark:hover:bg-slate-800"
            >
              <Minus className="w-3.5 h-3.5" />
            </button>
            <span className="font-bold text-sky-500">{rowsCount}</span>
            <button
              type="button"
              onClick={() => handleResizeGrid(1, 0)}
              className="p-0.5 rounded hover:bg-slate-200 dark:hover:bg-slate-800"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
            <span className="text-slate-500 ml-2">{t("layoutColsLabel")}:</span>
            <button
              type="button"
              onClick={() => handleResizeGrid(0, -1)}
              className="p-0.5 rounded hover:bg-slate-200 dark:hover:bg-slate-800"
            >
              <Minus className="w-3.5 h-3.5" />
            </button>
            <span className="font-bold text-sky-500">{colsCount}</span>
            <button
              type="button"
              onClick={() => handleResizeGrid(0, 1)}
              className="p-0.5 rounded hover:bg-slate-200 dark:hover:bg-slate-800"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={wizardActive ? () => setWizardActive(false) : handleStartWizard}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold flex items-center gap-1.5 border transition ${
              wizardActive
                ? "bg-amber-500/20 text-amber-400 border-amber-500/40 animate-pulse"
                : "bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-500 shadow"
            }`}
          >
            <Hand className="w-3.5 h-3.5" />
            {wizardActive ? t("layoutWaveStopBtn") : t("layoutWaveBtn")}
          </button>

          <button
            type="button"
            onClick={handleMirrorRows}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-sky-500 text-xs font-semibold flex items-center gap-1.5 transition"
          >
            <FlipHorizontal2 className="w-3.5 h-3.5 text-sky-500" />
            {t("layoutMirrorBtn")}
          </button>

          <button
            type="button"
            onClick={handleResetOneToOne}
            className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-sky-500 text-xs font-semibold flex items-center gap-1.5 transition"
          >
            <RotateCcw className="w-3.5 h-3.5 text-slate-400" />
            {t("layoutResetBtn")}
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold flex items-center gap-1.5 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
          >
            <X className="w-3.5 h-3.5" />
            {t("layoutCancelBtn")}
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => void handleSave()}
            className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5 shadow-lg shadow-emerald-600/20 transition"
          >
            <Save className="w-3.5 h-3.5" />
            {t("layoutSaveBtn")}
          </button>
        </div>
      </div>

      {wizardActive && wizardTargetCell && (
        <div className="p-4 rounded-xl border border-indigo-500/50 bg-indigo-500/10 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-indigo-500/20 border border-indigo-400/40 flex items-center justify-center">
              <Hand className="w-5 h-5 text-indigo-300 animate-bounce" />
            </div>
            <div>
              <div className="text-sm font-bold text-indigo-200">
                {locale === "uk"
                  ? `Крок ${wizardIndex + 1}/${orderedDraft.length}: Піднесіть руку до фізичної комірки «${wizardTargetCell.cell_code}»`
                  : `Step ${wizardIndex + 1}/${orderedDraft.length}: Wave your hand inside physical compartment "${wizardTargetCell.cell_code}"`}
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                {locale === "uk"
                  ? "Очікування спрацювання ToF-датчика VL53L0X (затримайте руку на ~3 сек)..."
                  : "Waiting for VL53L0X ToF detection (~3 sec hold)..."}
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              if (wizardIndex + 1 >= orderedDraft.length) {
                setWizardActive(false);
              } else {
                setWizardIndex((i) => i + 1);
                setWizardStepStartMs(Date.now());
              }
            }}
            className="px-3 py-1.5 rounded-lg border border-indigo-400/40 text-xs font-semibold text-indigo-200 hover:bg-indigo-500/20 flex items-center gap-1.5"
          >
            <SkipForward className="w-3.5 h-3.5" />
            {locale === "uk" ? "Пропустити" : "Skip"}
          </button>
        </div>
      )}

      <div
        className="grid grid-cols-1 sm:grid-cols-2 md:[grid-template-columns:var(--editor-cols)] gap-4"
        style={{ ["--editor-cols" as string]: `repeat(${colsCount}, minmax(0, 1fr))` }}
      >
        {maxSlots.map((slot) => {
          const cell = draftCells.find(
            (c) => c.row_index === slot.row && c.col_index === slot.col
          );

          if (!cell) {
            return (
              <button
                key={`slot-${slot.row}-${slot.col}`}
                type="button"
                onDragOver={(e) => {
                  if (mode === "geometry") e.preventDefault();
                }}
                onDrop={() => {
                  if (mode === "geometry" && dragCellId) {
                    moveOrSwapGeometrySlot(dragCellId, slot.row, slot.col);
                    setDragCellId(null);
                    setSelectedCellId(null);
                  }
                }}
                onClick={() => {
                  if (mode === "geometry" && selectedCellId) {
                    moveOrSwapGeometrySlot(selectedCellId, slot.row, slot.col);
                    setSelectedCellId(null);
                  }
                }}
                className={`min-h-[170px] rounded-2xl border-2 border-dashed flex flex-col items-center justify-center gap-1.5 text-xs font-mono transition ${
                  mode === "geometry" && selectedCellId
                    ? "border-sky-500/70 bg-sky-500/10 text-sky-400 hover:bg-sky-500/20"
                    : "border-slate-300 dark:border-slate-800 bg-slate-100/40 dark:bg-slate-950/40 text-slate-500"
                }`}
              >
                <span>
                  ({slot.row},{slot.col})
                </span>
                <span className="text-[11px]">{t("layoutEmptySlot")}</span>
              </button>
            );
          }

          const isSelected = selectedCellId === cell.cell_id;
          const isWizardTarget = wizardTargetCell?.cell_id === cell.cell_id;
          const motion = motionBySensor[cell.sensor_code];
          const hasRecentMotion = motion !== undefined && nowMs - motion.atMs <= 3000;
          const isRemapped = cell.sensor_code !== cell.cell_code;

          return (
            <div
              key={cell.cell_id}
              draggable
              onDragStart={() => setDragCellId(cell.cell_id)}
              onDragEnd={() => setDragCellId(null)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => {
                if (!dragCellId || dragCellId === cell.cell_id) return;
                if (mode === "sensors") {
                  swapSensorsBetweenCells(dragCellId, cell.cell_id);
                } else {
                  moveOrSwapGeometrySlot(dragCellId, slot.row, slot.col);
                }
                setDragCellId(null);
                setSelectedCellId(null);
              }}
              onClick={() => {
                if (wizardActive) return;
                if (!selectedCellId) {
                  setSelectedCellId(cell.cell_id);
                  return;
                }
                if (selectedCellId === cell.cell_id) {
                  setSelectedCellId(null);
                  return;
                }
                if (mode === "sensors") {
                  swapSensorsBetweenCells(selectedCellId, cell.cell_id);
                } else {
                  moveOrSwapGeometrySlot(selectedCellId, slot.row, slot.col);
                }
                setSelectedCellId(null);
              }}
              className={`min-h-[170px] rounded-2xl border-2 p-4 cursor-pointer select-none transition-all flex flex-col justify-between ${
                isWizardTarget
                  ? "border-indigo-400 bg-indigo-500/15 ring-2 ring-indigo-400/50"
                  : hasRecentMotion
                    ? "border-amber-400 bg-amber-500/15 ring-2 ring-amber-400/40"
                    : isSelected
                      ? "border-sky-400 bg-sky-500/15 ring-2 ring-sky-400/50 scale-[1.01]"
                      : "border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/90 hover:border-sky-500/70"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-xl font-extrabold font-mono text-slate-900 dark:text-white">
                    {cell.cell_code}
                  </span>
                  <span className="text-[11px] font-mono text-slate-500">
                    ({cell.row_index},{cell.col_index})
                  </span>
                </div>
                {hasRecentMotion ? (
                  <span className="px-2 py-0.5 rounded-full bg-amber-500/20 border border-amber-400/50 text-amber-300 text-[10px] font-mono font-bold animate-pulse">
                    {t("layoutMotionDetected")}
                  </span>
                ) : isSelected ? (
                  <span className="px-2 py-0.5 rounded-full bg-sky-500 text-white text-[10px] font-bold flex items-center gap-1">
                    <Check className="w-3 h-3" />
                    {locale === "uk" ? "Обрано" : "Selected"}
                  </span>
                ) : null}
              </div>

              <div className="my-3 p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#070B14] space-y-1.5">
                <div className="flex items-center justify-between text-xs font-mono">
                  <span className="text-slate-500 flex items-center gap-1.5">
                    <Radio className="w-3.5 h-3.5 text-sky-400" />
                    {t("layoutSensorLabel")}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-md font-extrabold ${
                      isRemapped
                        ? "bg-sky-500/20 text-sky-400 border border-sky-500/40"
                        : "bg-emerald-500/15 text-emerald-400 border border-emerald-500/30"
                    }`}
                  >
                    {cell.sensor_code}
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                  <span>{t("baseline")}:</span>
                  <span>{cell.baselineMm} mm</span>
                </div>
                <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                  <span>{t("distance")}:</span>
                  <span>
                    {cell.lastDistanceMm !== null ? `${cell.lastDistanceMm} mm` : "—"}
                  </span>
                </div>
              </div>

              <div className="text-[10px] font-mono text-slate-500 text-center">
                {mode === "sensors"
                  ? locale === "uk"
                    ? "Drag або клік для обміну датчиками"
                    : "Drag or click to swap sensors"
                  : locale === "uk"
                    ? "Drag або клік для переміщення"
                    : "Drag or click to reposition"}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
