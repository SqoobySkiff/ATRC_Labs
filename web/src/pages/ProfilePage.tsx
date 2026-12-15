import { useState } from "react";
import { Download, ShieldAlert, UserCircle } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { GdprExportOut } from "../types/api";

export function ProfilePage() {
  const { user, locale, notify, logout, t } = useApp();
  const [exportPreview, setExportPreview] = useState<GdprExportOut | null>(null);
  const [confirmWord, setConfirmWord] = useState("");
  const [busy, setBusy] = useState(false);

  if (!user) return null;

  const handleGdprExport = async () => {
    setBusy(true);
    try {
      const data = await api.auth.exportGdpr();
      setExportPreview(data);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `smartrack-gdpr-${user.public_label}.json`;
      a.click();
      URL.revokeObjectURL(url);
      notify("success", "GDPR Art. 15/20 Export downloaded");
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Export failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAnonymize = async () => {
    if (confirmWord.trim() !== "DELETE") return;
    setBusy(true);
    try {
      const res = await api.auth.anonymizeMe();
      notify("info", res.message);
      logout();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Anonymize failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6 w-full">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{t("profileTitle")}</h1>
        <p className="text-xs text-slate-500 mt-1">
          Privacy-by-Design · GDPR Articles 5, 15, 17, 20
        </p>
      </div>

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-6 space-y-4">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-sky-500/15 border border-sky-500/30 flex items-center justify-center">
            <UserCircle className="w-7 h-7 text-sky-500" />
          </div>
          <div>
            <h2 className="text-lg font-bold">{user.full_name}</h2>
            <div className="text-xs font-mono text-slate-400">
              {user.public_label} · {user.role} · {user.email}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs pt-2">
          <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-950/70">
            <div className="text-slate-500">Locale</div>
            <div className="font-mono font-bold mt-0.5 uppercase">{user.preferred_locale}</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-950/70">
            <div className="text-slate-500">Units</div>
            <div className="font-mono font-bold mt-0.5">{user.unit_system}</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-950/70">
            <div className="text-slate-500">Timezone</div>
            <div className="font-mono font-bold mt-0.5">{user.timezone}</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-950/70">
            <div className="text-slate-500">Created</div>
            <div className="font-mono font-bold mt-0.5">{user.created_at.local}</div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-6 space-y-4">
          <h3 className="text-sm font-bold">{t("exportGdprBtn")}</h3>
        <button
          type="button"
          disabled={busy}
          onClick={() => void handleGdprExport()}
          className="px-4 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-2"
        >
          <Download className="w-4 h-4" />
          {t("exportGdprBtn")}
        </button>

        {exportPreview && (
          <pre className="p-3 rounded-xl bg-slate-950 text-sky-300 text-[11px] font-mono max-h-60 overflow-auto">
            {JSON.stringify(exportPreview, null, 2)}
          </pre>
        )}
      </div>

      <div className="rounded-2xl border border-rose-500/40 bg-rose-500/5 p-6 space-y-3">
        <h3 className="text-sm font-bold text-rose-500 flex items-center gap-2">
          <ShieldAlert className="w-4 h-4" />
          {t("anonymizeBtn")}
        </h3>
        <p className="text-xs text-slate-500">
          {locale === "uk"
            ? "Для підтвердження незворотного знеособлення акаунта введіть слово DELETE:"
            : "Type DELETE to confirm irreversible GDPR account anonymization:"}
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            value={confirmWord}
            onChange={(e) => setConfirmWord(e.target.value)}
            placeholder="DELETE"
            className="px-3 py-2 rounded-xl border border-rose-500/40 bg-white dark:bg-slate-950 font-mono text-xs"
          />
          <button
            type="button"
            disabled={busy || confirmWord.trim() !== "DELETE"}
            onClick={() => void handleAnonymize()}
            className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-white text-xs font-semibold"
          >
            {t("anonymizeBtn")}
          </button>
        </div>
      </div>
      </div>
    </div>
  );
}
