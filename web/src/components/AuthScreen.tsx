import { FormEvent, useState } from "react";
import { ArrowRight, Cpu, Globe, Moon, Shield, Sun, UserCheck, Wrench } from "lucide-react";
import { useApp } from "../context/AppContext";

interface PresetAccount {
  roleKey: string;
  email: string;
  password: string;
  accent: string;
  badge: string;
  icon: typeof Shield;
}

const DEMO_PRESETS: PresetAccount[] = [
  {
    roleKey: "roleADMIN",
    email: "admin@nure.ua",
    password: "AdminPass123!",
    accent: "border-rose-500/40 hover:border-rose-400 bg-rose-500/10 text-rose-400",
    badge: "ADMIN",
    icon: Shield,
  },
  {
    roleKey: "roleLAB_MANAGER",
    email: "manager@nure.ua",
    password: "ManagerPass123!",
    accent: "border-amber-500/40 hover:border-amber-400 bg-amber-500/10 text-amber-400",
    badge: "LAB_MANAGER",
    icon: Cpu,
  },
  {
    roleKey: "roleTECHNICIAN",
    email: "tech@nure.ua",
    password: "TechPass123!",
    accent: "border-sky-500/40 hover:border-sky-400 bg-sky-500/10 text-sky-400",
    badge: "TECHNICIAN",
    icon: Wrench,
  },
  {
    roleKey: "roleMEMBER",
    email: "vadym.karban@nure.ua",
    password: "StudentPass123!",
    accent: "border-emerald-500/40 hover:border-emerald-400 bg-emerald-500/10 text-emerald-400",
    badge: "MEMBER",
    icon: UserCheck,
  },
];

export function AuthScreen() {
  const { locale, setLocale, theme, toggleTheme, login, register, notify, t } = useApp();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [gdprConsent, setGdprConsent] = useState(true);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (mode === "login") {
        await login(email.trim(), password);
      } else {
        await register({
          email: email.trim(),
          full_name: fullName.trim(),
          password,
          gdpr_consent: gdprConsent,
        });
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Authentication error");
    } finally {
      setBusy(false);
    }
  };

  const handlePresetLogin = async (preset: PresetAccount) => {
    setBusy(true);
    setEmail(preset.email);
    setPassword(preset.password);
    try {
      await login(preset.email, preset.password);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Authentication error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-[#070B14] bg-lab-grid flex flex-col justify-between p-4 sm:p-8">
      <div className="max-w-6xl 2xl:max-w-7xl w-full mx-auto flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-sky-500/25">
            <Cpu className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="font-bold tracking-tight text-lg text-slate-900 dark:text-white">
              SmartRack
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              {t("brandSubtitle")} · NURE ПЗПІ-24-2
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setLocale(locale === "uk" ? "en" : "uk")}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 text-xs font-semibold hover:border-sky-500/50 transition"
          >
            <Globe className="w-3.5 h-3.5 text-sky-500" />
            {locale.toUpperCase()}
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label="Toggle theme"
            className="p-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 hover:border-sky-500/50 transition"
          >
            {theme === "dark" ? (
              <Sun className="w-4 h-4 text-amber-400" />
            ) : (
              <Moon className="w-4 h-4 text-slate-700" />
            )}
          </button>
        </div>
      </div>

      <div className="max-w-6xl 2xl:max-w-7xl w-full mx-auto my-8 grid grid-cols-1 lg:grid-cols-12 gap-6 2xl:gap-8 items-stretch">
        <div className="lg:col-span-6 rounded-2xl border border-slate-200 dark:border-slate-800/90 bg-white/90 dark:bg-slate-900/80 backdrop-blur-xl p-6 sm:p-8 shadow-2xl">
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 dark:text-white">
            {t("loginTitle")}
          </h1>
          <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
            {t("loginSubtitle")}
          </p>

          <div className="mt-6 inline-flex p-1 rounded-xl bg-slate-100 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`px-4 py-1.5 rounded-lg text-sm font-semibold transition ${
                mode === "login"
                  ? "bg-sky-600 text-white shadow"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              {t("tabLogin")}
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`px-4 py-1.5 rounded-lg text-sm font-semibold transition ${
                mode === "register"
                  ? "bg-sky-600 text-white shadow"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              {t("tabRegister")}
            </button>
          </div>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {mode === "register" && (
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-1.5">
                  {t("fullName")}
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Олександр Коваленко"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm focus:outline-none focus:ring-2 focus:ring-sky-500"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-1.5">
                {t("email")}
              </label>
              <input
                type="email"
                required
                autoComplete="off"
                placeholder="name@nure.ua"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-1.5">
                {t("password")}
              </label>
              <input
                type="password"
                required
                autoComplete="new-password"
                placeholder="••••••••"
                minLength={mode === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
              />
            </div>

            {mode === "register" && (
              <label className="flex items-start gap-2.5 text-xs text-slate-600 dark:text-slate-400 cursor-pointer">
                <input
                  type="checkbox"
                  checked={gdprConsent}
                  onChange={(e) => setGdprConsent(e.target.checked)}
                  className="mt-0.5 rounded border-slate-400 text-sky-600 focus:ring-sky-500"
                />
                <span>{t("gdprAgree")}</span>
              </label>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500 text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-lg shadow-sky-500/20 disabled:opacity-60 transition"
            >
              <span>{mode === "login" ? t("signInBtn") : t("registerBtn")}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        </div>

        <div className="lg:col-span-6 rounded-2xl border border-slate-200 dark:border-slate-800/90 bg-white/80 dark:bg-slate-900/65 backdrop-blur-xl p-6 sm:p-8 flex flex-col justify-between">
          <div>
            <div className="text-xs font-bold uppercase tracking-widest text-sky-500 mb-2">
              RBAC · FastAPI JWT
            </div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white mb-4">
              {t("quickPresets")}
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {DEMO_PRESETS.map((preset) => {
                const Icon = preset.icon;
                return (
                  <button
                    key={preset.badge}
                    type="button"
                    disabled={busy}
                    onClick={() => void handlePresetLogin(preset)}
                    className={`group text-left p-4 rounded-xl border transition-all ${preset.accent} disabled:opacity-60`}
                  >
                    <div className="flex items-center justify-between mb-2">
                      <Icon className="w-5 h-5" />
                      <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-black/20 dark:bg-white/10">
                        {preset.badge}
                      </span>
                    </div>
                    <div className="font-bold text-sm text-slate-900 dark:text-white">
                      {t(preset.roleKey)}
                    </div>
                    <div className="mt-1 text-xs font-mono opacity-80 truncate">
                      {preset.email}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-6 p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-slate-950/70 text-xs text-slate-600 dark:text-slate-400 space-y-1.5">
            <div className="font-semibold text-slate-800 dark:text-slate-200">
              Hardware Rack: <span className="font-mono text-sky-500">rack-lab-01 (1×4)</span>
            </div>
            <div>ESP32-WROOM-32 + PCA9548A + 4× VL53L0X · WebSocket Live Telemetry · Google Gemini AI</div>
          </div>
        </div>
      </div>

      <div className="text-center text-xs text-slate-500 dark:text-slate-500">
        SmartRack Control Room · Privacy-by-Design 1D Distance Accounting
      </div>
    </div>
  );
}
