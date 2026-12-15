import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { Printer, X } from "lucide-react";
import { useApp } from "../context/AppContext";
import { CellOut, RackOut } from "../types/api";

interface QrPrintModalProps {
  rack: RackOut | null;
  cells: CellOut[];
  onClose: () => void;
}

export function QrPrintModal({ rack, cells, onClose }: QrPrintModalProps) {
  const { locale, t } = useApp();
  const [qrImages, setQrImages] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!rack || cells.length === 0) return;
    let active = true;
    void Promise.all(
      cells.map(async (c) => {
        const url = await QRCode.toDataURL(c.qr_uri, {
          width: 180,
          margin: 1,
          color: { dark: "#000000", light: "#ffffff" },
        });
        return [c.id, url] as const;
      })
    ).then((pairs) => {
      if (active) {
        setQrImages(Object.fromEntries(pairs));
      }
    });
    return () => {
      active = false;
    };
  }, [rack, cells]);

  if (!rack) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
      <div className="print-only-sheet w-full max-w-4xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white text-slate-900 shadow-2xl overflow-hidden max-h-[92vh] flex flex-col">
        <div className="no-print px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div>
            <h3 className="text-lg font-extrabold">{t("printQrBtn")}</h3>
            <p className="text-xs text-slate-500">
              {rack.name} ({rack.code} · {rack.rows_count}×{rack.cols_count})
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => window.print()}
              className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Printer className="w-4 h-4" />
              {locale === "uk" ? "Друкувати" : "Print"}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-2 rounded-lg text-slate-500 hover:bg-slate-200"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="p-6 overflow-y-auto grid grid-cols-2 sm:grid-cols-4 gap-4">
          {cells.map((cell) => (
            <div
              key={cell.id}
              className="border-2 border-dashed border-slate-300 rounded-xl p-4 flex flex-col items-center text-center bg-white"
            >
              <div className="text-[11px] font-mono font-bold uppercase text-slate-500">
                {rack.code}
              </div>
              <div className="text-2xl font-extrabold font-mono text-slate-900 mb-2">
                {cell.cell_code}
              </div>
              {qrImages[cell.id] && (
                <img src={qrImages[cell.id]} alt={cell.cell_code} className="w-32 h-32" />
              )}
              <div className="mt-2 text-[10px] font-mono text-slate-600 break-all">
                {cell.qr_token}
              </div>
              <div className="mt-1 text-[10px] font-semibold text-slate-500">
                Max H: {cell.max_height.display_value} {cell.max_height.display_unit}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
