import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Archive,
  Database,
  Download,
  FileKey2,
  Key,
  Plus,
  RefreshCw,
  RotateCw,
  ScrollText,
  Settings,
  ShieldBan,
  Trash2,
  Upload,
  Users,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import {
  AuditLogOut,
  BackupMetadataOut,
  CertificateIssuedOut,
  CertificateOut,
  RackOut,
  RetentionPurgeResponse,
  SystemExportOut,
  SystemHealthOverviewOut,
  SystemSettingOut,
  UserOut,
} from "../types/api";

interface AdminPageProps {
  racks: RackOut[];
}

type AdminSubTab = "health" | "users" | "settings" | "backups" | "certs" | "audit";

export function AdminPage({ racks }: AdminPageProps) {
  const { user, locale, notify, t } = useApp();
  const isAdmin = user?.role === "ADMIN";
  const [subTab, setSubTab] = useState<AdminSubTab>(isAdmin ? "health" : "users");
  const [busy, setBusy] = useState(false);

  const [health, setHealth] = useState<SystemHealthOverviewOut | null>(null);
  const [usersList, setUsersList] = useState<UserOut[]>([]);
  const [settingsList, setSettingsList] = useState<SystemSettingOut[]>([]);
  const [backups, setBackups] = useState<BackupMetadataOut[]>([]);
  const [certs, setCerts] = useState<CertificateOut[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogOut[]>([]);
  const [purgeResult, setPurgeResult] = useState<RetentionPurgeResponse | null>(null);

  const [newUserEmail, setNewUserEmail] = useState("");
  const [newUserName, setNewUserName] = useState("");
  const [newUserPass, setNewUserPass] = useState("");
  const [newUserRole, setNewUserRole] = useState("TECHNICIAN");
  const [resetModalUser, setResetModalUser] = useState<UserOut | null>(null);
  const [resetPwd, setResetPwd] = useState("");

  const [settingDrafts, setSettingDrafts] = useState<Record<string, string>>({});

  const [importJson, setImportJson] = useState("");
  const [importChecksum, setImportChecksum] = useState("");

  const [certCn, setCertCn] = useState("rack-lab-01.smartrack.local");
  const [certType, setCertType] = useState<"IOT_DEVICE" | "SERVER_TLS">("IOT_DEVICE");
  const [certDays, setCertDays] = useState(365);
  const [issuedCertPem, setIssuedCertPem] = useState<CertificateIssuedOut | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [u, s] = await Promise.all([api.auth.listUsers(), api.settings.list()]);
      setUsersList(u);
      setSettingsList(s);
      const drafts: Record<string, string> = {};
      for (const row of s) {
        drafts[row.key] = JSON.stringify(row.value_json, null, 2);
      }
      setSettingDrafts(drafts);

      if (isAdmin) {
        const [h, b, c, a] = await Promise.all([
          api.admin.systemHealth(),
          api.admin.listBackups(),
          api.admin.listCertificates(),
          api.admin.listAuditLogs(undefined, 80),
        ]);
        setHealth(h);
        setBackups(b);
        setCerts(c);
        setAuditLogs(a);
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load admin data");
    }
  }, [isAdmin, notify]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateUser = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.admin.createUser({
        email: newUserEmail.trim(),
        full_name: newUserName.trim(),
        password: newUserPass,
        role: newUserRole,
      });
      notify("success", "User created");
      setNewUserEmail("");
      setNewUserName("");
      setNewUserPass("");
      await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Create user failed");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleUserStatus = async (target: UserOut) => {
    setBusy(true);
    try {
      await api.admin.setUserStatus(target.id, !target.is_active);
      notify("info", `${target.email}: active=${String(!target.is_active)}`);
      await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Status update failed");
    } finally {
      setBusy(false);
    }
  };

  const handleResetPassword = async (e: FormEvent) => {
    e.preventDefault();
    if (!resetModalUser) return;
    setBusy(true);
    try {
      const res = await api.admin.resetPassword(resetModalUser.id, resetPwd);
      notify("success", res.message);
      setResetModalUser(null);
      setResetPwd("");
      await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Reset failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveSetting = async (key: string) => {
    setBusy(true);
    try {
      const parsed = JSON.parse(settingDrafts[key]) as Record<string, unknown>;
      await api.settings.update(key, parsed);
      notify("success", `Updated ${key}`);
      await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Invalid JSON or permission");
    } finally {
      setBusy(false);
    }
  };

  const downloadBundleJson = (bundle: SystemExportOut, filename: string) => {
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleCreateBackup = async () => {
    setBusy(true);
    try {
      const b = await api.admin.createBackup();
      notify("success", `Backup ${b.backup_id}`, `SHA-256: ${b.sha256_checksum.slice(0, 16)}...`);
      await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Backup failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExportSystem = async () => {
    setBusy(true);
    try {
      const bundle = await api.admin.exportBundle();
      downloadBundleJson(bundle, `smartrack-export-${new Date().toISOString().slice(0, 10)}.json`);
      setImportChecksum(bundle.sha256_checksum);
      setImportJson(JSON.stringify(bundle.data, null, 2));
      notify("success", "Export ready", `SHA-256: ${bundle.sha256_checksum.slice(0, 16)}...`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Export failed");
    } finally {
      setBusy(false);
    }
  };

  const handleImportBundle = async (dryRun: boolean) => {
    setBusy(true);
    try {
      const parsed = JSON.parse(importJson) as Record<string, unknown>;
      const dataObj = (parsed.data as Record<string, unknown> | undefined) ?? parsed;
      const sha =
        importChecksum.trim() ||
        (typeof parsed.sha256_checksum === "string" ? parsed.sha256_checksum : undefined);
      const res = await api.admin.importBundle({
        sha256_checksum: sha || null,
        dry_run: dryRun,
        data: dataObj,
      });
      notify(
        "success",
        res.message,
        `settings=${res.settings_upserted}, items=${res.items_created + res.items_updated}, dry=${String(res.dry_run)}`
      );
      if (!dryRun) await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Import validation failed");
    } finally {
      setBusy(false);
    }
  };

  const handlePurge = async (dryRun: boolean) => {
    setBusy(true);
    try {
      const res = await api.admin.purgeExpired({ dry_run: dryRun, telemetry_retention_days: 30 });
      setPurgeResult(res);
      notify("info", res.message, `readings=${res.telemetry_readings_affected}`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Purge failed");
    } finally {
      setBusy(false);
    }
  };

  const handleIssueCert = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const cert = await api.admin.issueCertificate({
        common_name: certCn.trim(),
        cert_type: certType,
        validity_days: certDays,
        rack_id: racks[0]?.id ?? null,
      });
      setIssuedCertPem(cert);
      notify("success", `X.509 Issued: ${cert.serial_number}`);
      await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Issue cert failed");
    } finally {
      setBusy(false);
    }
  };

  const subTabs: Array<{ id: AdminSubTab; label: string; icon: typeof Database; adminOnly: boolean }> = [
    { id: "health", label: locale === "uk" ? "Стан системи" : "System Health", icon: Database, adminOnly: true },
    { id: "users", label: locale === "uk" ? "Користувачі" : "Users", icon: Users, adminOnly: false },
    { id: "settings", label: locale === "uk" ? "Налаштування" : "Settings", icon: Settings, adminOnly: false },
    { id: "backups", label: locale === "uk" ? "Бекапи і Purge" : "Backups & Purge", icon: Archive, adminOnly: true },
    { id: "certs", label: locale === "uk" ? "Сертифікати X.509" : "X.509 Certs", icon: FileKey2, adminOnly: true },
    { id: "audit", label: locale === "uk" ? "Аудит-лог" : "Audit Log", icon: ScrollText, adminOnly: true },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("adminTitle")}</h1>
          <p className="text-xs text-slate-500 mt-1">
            PostgreSQL 14 tables · RBAC · SHA-256 Backups · ECDSA P-256 X.509
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadData()}
          className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold flex items-center gap-1.5"
        >
          <RefreshCw className="w-3.5 h-3.5 text-sky-500" />
          {t("refresh")}
        </button>
      </div>

      <div className="flex flex-wrap gap-2">
        {subTabs
          .filter((tab) => !tab.adminOnly || isAdmin)
          .map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setSubTab(tab.id)}
                className={`px-3.5 py-2 rounded-xl text-xs font-semibold flex items-center gap-2 border transition ${
                  subTab === tab.id
                    ? "bg-sky-600 text-white border-sky-500 shadow"
                    : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-500 hover:text-slate-900 dark:hover:text-white"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            );
          })}
      </div>

      {subTab === "health" && health && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="p-4 rounded-2xl border border-emerald-500/30 bg-emerald-500/5">
              <div className="text-[11px] text-emerald-500">Status</div>
              <div className="text-xl font-extrabold font-mono mt-1 uppercase">{health.status}</div>
            </div>
            <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70">
              <div className="text-[11px] text-slate-500">Racks Online</div>
              <div className="text-xl font-extrabold font-mono mt-1">
                {health.racks_online} / {health.racks_total}
              </div>
            </div>
            <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70">
              <div className="text-[11px] text-slate-500">Open Discrepancies</div>
              <div className="text-xl font-extrabold font-mono text-rose-500 mt-1">
                {health.open_discrepancies}
              </div>
            </div>
            <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70">
              <div className="text-[11px] text-slate-500">WS Connections</div>
              <div className="text-xl font-extrabold font-mono text-sky-500 mt-1">
                {health.active_ws_connections}
              </div>
            </div>
            <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70">
              <div className="text-[11px] text-slate-500">Active X.509</div>
              <div className="text-xl font-extrabold font-mono text-emerald-500 mt-1">
                {health.active_certificates}
              </div>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5">
            <h2 className="text-sm font-bold mb-3">
              PostgreSQL 14 Tables Row Counts ({health.checked_at.local})
            </h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-7 gap-3">
              {Object.entries(health.table_row_counts).map(([tbl, count]) => (
                <div
                  key={tbl}
                  className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70"
                >
                  <div className="text-[11px] font-mono text-slate-500 break-all">{tbl}</div>
                  <div className="text-lg font-extrabold font-mono text-sky-500 mt-0.5">{count}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {subTab === "users" && (
        <div className="space-y-5">
          {isAdmin && (
            <form
              onSubmit={handleCreateUser}
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-4 grid grid-cols-1 sm:grid-cols-5 gap-3 text-xs items-end"
            >
              <input
                required
                type="email"
                placeholder="email@nure.ua"
                value={newUserEmail}
                onChange={(e) => setNewUserEmail(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
              />
              <input
                required
                placeholder="Повне ім'я"
                value={newUserName}
                onChange={(e) => setNewUserName(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              />
              <input
                required
                minLength={8}
                type="password"
                placeholder="Пароль (8+)"
                value={newUserPass}
                onChange={(e) => setNewUserPass(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
              />
              <select
                value={newUserRole}
                onChange={(e) => setNewUserRole(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
              >
                <option value="ADMIN">ADMIN</option>
                <option value="LAB_MANAGER">LAB_MANAGER</option>
                <option value="TECHNICIAN">TECHNICIAN</option>
                <option value="MEMBER">MEMBER</option>
              </select>
              <button
                type="submit"
                disabled={busy}
                className="py-2 px-4 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-semibold flex items-center justify-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" />
                {locale === "uk" ? "Створити" : "Create User"}
              </button>
            </form>
          )}

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-100 dark:bg-slate-950 text-slate-500">
                <tr>
                  <th className="text-left p-3">Label</th>
                  <th className="text-left p-3">Email</th>
                  <th className="text-left p-3">Name</th>
                  <th className="text-left p-3">Role</th>
                  <th className="text-left p-3">Active</th>
                  {isAdmin && <th className="text-right p-3">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {usersList.map((u) => (
                  <tr key={u.id}>
                    <td className="p-3 font-mono font-bold text-sky-500">{u.public_label}</td>
                    <td className="p-3 font-mono">{u.email}</td>
                    <td className="p-3">{u.full_name}</td>
                    <td className="p-3 font-mono font-bold">{u.role}</td>
                    <td className="p-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          u.is_active
                            ? "bg-emerald-500/15 text-emerald-500"
                            : "bg-rose-500/15 text-rose-500"
                        }`}
                      >
                        {u.is_active ? "ACTIVE" : "BLOCKED"}
                      </span>
                    </td>
                    {isAdmin && (
                      <td className="p-3 text-right space-x-2">
                        <button
                          type="button"
                          onClick={() => void handleToggleUserStatus(u)}
                          className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 hover:border-amber-500 text-[11px] font-semibold"
                        >
                          {u.is_active ? "Block" : "Activate"}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setResetModalUser(u);
                            setResetPwd("");
                          }}
                          className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 hover:border-sky-500 text-[11px] font-semibold inline-flex items-center gap-1"
                        >
                          <Key className="w-3 h-3" />
                          Reset
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "settings" && (
        <div className="space-y-4">
          {settingsList.map((s) => (
            <div
              key={s.key}
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-mono text-sm font-bold text-sky-500">{s.key}</span>
                  <p className="text-xs text-slate-500 mt-0.5">{s.description_uk}</p>
                </div>
                {isAdmin && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleSaveSetting(s.key)}
                    className="px-3.5 py-1.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold"
                  >
                    {t("save")}
                  </button>
                )}
              </div>
              <textarea
                rows={4}
                disabled={!isAdmin}
                value={settingDrafts[s.key] ?? ""}
                onChange={(e) =>
                  setSettingDrafts((prev) => ({ ...prev, [s.key]: e.target.value }))
                }
                className="w-full p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 font-mono text-xs"
              />
            </div>
          ))}
        </div>
      )}

      {subTab === "backups" && isAdmin && (
        <div className="space-y-5">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-bold">Backups & SHA-256 Export</h2>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleCreateBackup()}
                  className="px-3.5 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1.5"
                >
                  <Archive className="w-3.5 h-3.5" />
                  Create Backup
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleExportSystem()}
                  className="px-3.5 py-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 text-emerald-500 text-xs font-semibold flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Export JSON + SHA-256
                </button>
              </div>
            </div>

            <div className="space-y-2">
              {backups.map((b) => (
                <div
                  key={b.backup_id}
                  className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/70 flex flex-wrap items-center justify-between gap-2 text-xs font-mono"
                >
                  <div>
                    <span className="font-bold text-sky-500">{b.backup_id}</span> ·{" "}
                    <span>{b.size_bytes} B</span> ·{" "}
                    <span className="text-slate-500">sha256:{b.sha256_checksum.slice(0, 14)}...</span>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void api.admin
                        .downloadBackup(b.backup_id)
                        .then((bundle) => downloadBundleJson(bundle, b.filename))
                    }
                    className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 hover:border-sky-500 font-sans font-semibold"
                  >
                    Download
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5 space-y-3">
            <h2 className="text-sm font-bold flex items-center gap-2">
              <Upload className="w-4 h-4 text-sky-500" />
              Transactional Import (SHA-256 Verified)
            </h2>
            <input
              placeholder="sha256_checksum (64 hex)"
              value={importChecksum}
              onChange={(e) => setImportChecksum(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 font-mono text-xs"
            />
            <textarea
              rows={5}
              placeholder='{"system_settings": [...], "items": [...], "racks": [...]}'
              value={importJson}
              onChange={(e) => setImportJson(e.target.value)}
              className="w-full p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 font-mono text-xs"
            />
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleImportBundle(true)}
                className="px-3.5 py-2 rounded-xl border border-sky-500/40 text-sky-500 text-xs font-semibold"
              >
                Dry-Run Check
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleImportBundle(false)}
                className="px-3.5 py-2 rounded-xl bg-amber-600 text-white text-xs font-semibold"
              >
                Apply Import
              </button>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-5 space-y-3">
            <h2 className="text-sm font-bold flex items-center gap-2">
              <Trash2 className="w-4 h-4 text-rose-500" />
              Data Retention Purge (&gt;30 days telemetry)
            </h2>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handlePurge(true)}
                className="px-3.5 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold"
              >
                Dry-Run Preview
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handlePurge(false)}
                className="px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold"
              >
                Purge Expired Telemetry
              </button>
            </div>
            {purgeResult && (
              <div className="text-xs font-mono text-slate-400">
                dry_run={String(purgeResult.dry_run)} · telemetry={purgeResult.telemetry_readings_affected} ·
                transitions={purgeResult.state_transitions_affected}
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === "certs" && isAdmin && (
        <div className="space-y-5">
          <form
            onSubmit={handleIssueCert}
            className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-4 grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs"
          >
            <input
              required
              value={certCn}
              onChange={(e) => setCertCn(e.target.value)}
              placeholder="Common Name"
              className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
            />
            <select
              value={certType}
              onChange={(e) => setCertType(e.target.value as "IOT_DEVICE" | "SERVER_TLS")}
              className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
            >
              <option value="IOT_DEVICE">IOT_DEVICE</option>
              <option value="SERVER_TLS">SERVER_TLS</option>
            </select>
            <input
              type="number"
              min={1}
              max={3650}
              value={certDays}
              onChange={(e) => setCertDays(Number(e.target.value))}
              className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
            />
            <button
              type="submit"
              disabled={busy}
              className="py-2 px-4 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-semibold"
            >
              + Issue X.509 (ECDSA P-256)
            </button>
          </form>

          <div className="space-y-3">
            {certs.map((c) => (
              <div
                key={c.id}
                className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 p-4 flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div className="space-y-1 font-mono">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-sky-500">{c.common_name}</span>
                    <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px]">
                      {c.cert_type}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        c.effective_status === "ACTIVE"
                          ? "bg-emerald-500/15 text-emerald-500"
                          : "bg-rose-500/15 text-rose-500"
                      }`}
                    >
                      {c.effective_status} ({c.days_remaining}d)
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    SN: {c.serial_number} · SHA256: {c.fingerprint_sha256.slice(0, 24)}...
                  </div>
                </div>

                {c.effective_status === "ACTIVE" && (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void api.admin.rotateCertificate(c.id, 365).then((res) => {
                          setIssuedCertPem(res);
                          void loadData();
                        })
                      }
                      className="px-3 py-1.5 rounded-xl border border-sky-500/40 text-sky-500 font-semibold flex items-center gap-1"
                    >
                      <RotateCw className="w-3.5 h-3.5" />
                      Rotate
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void api.admin.revokeCertificate(c.id).then(() => void loadData())
                      }
                      className="px-3 py-1.5 rounded-xl border border-rose-500/40 text-rose-500 font-semibold flex items-center gap-1"
                    >
                      <ShieldBan className="w-3.5 h-3.5" />
                      Revoke
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {subTab === "audit" && isAdmin && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-[#0E1629]/90 overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-100 dark:bg-slate-950 text-slate-500">
              <tr>
                <th className="text-left p-3">Action</th>
                <th className="text-left p-3">Target</th>
                <th className="text-left p-3">Details</th>
                <th className="text-left p-3">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800 font-mono">
              {auditLogs.map((a) => (
                <tr key={a.id}>
                  <td className="p-3 font-bold text-sky-500">{a.action_type}</td>
                  <td className="p-3">{a.target_entity}</td>
                  <td className="p-3 text-slate-400 max-w-md truncate">
                    {a.details_json ? JSON.stringify(a.details_json) : "—"}
                  </td>
                  <td className="p-3 text-slate-500">{a.created_at.local}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {resetModalUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="w-full max-w-sm rounded-2xl border border-slate-700 bg-white dark:bg-[#0E1629] p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold">Reset Password: {resetModalUser.email}</h3>
              <button type="button" onClick={() => setResetModalUser(null)}>
                <X className="w-4 h-4 text-slate-400" />
              </button>
            </div>
            <form onSubmit={handleResetPassword} className="space-y-3 text-xs">
              <input
                type="password"
                required
                minLength={8}
                placeholder="New password (8+ chars)"
                value={resetPwd}
                onChange={(e) => setResetPwd(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
              />
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2 rounded-xl bg-sky-600 text-white font-semibold"
              >
                {t("save")}
              </button>
            </form>
          </div>
        </div>
      )}

      {issuedCertPem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
          <div className="w-full max-w-2xl rounded-2xl border border-emerald-500/40 bg-white dark:bg-[#0E1629] p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-emerald-500">
                Issued X.509 PEM ({issuedCertPem.common_name})
              </h3>
              <button type="button" onClick={() => setIssuedCertPem(null)}>
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            <pre className="p-3 rounded-xl bg-slate-950 text-emerald-400 text-[11px] font-mono overflow-x-auto">
              {issuedCertPem.certificate_pem}
            </pre>
            <pre className="p-3 rounded-xl bg-slate-950 text-amber-400 text-[11px] font-mono overflow-x-auto">
              {issuedCertPem.private_key_pem}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
