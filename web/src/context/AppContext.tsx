import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, setUnauthorizedHandler } from "../api/client";
import { TRANSLATIONS } from "../i18n/translations";
import { Locale, ThemeMode, UnitSystem, UserOut } from "../types/api";

export interface ToastItem {
  id: number;
  type: "success" | "error" | "info" | "warning";
  title: string;
  detail?: string;
}

interface AppContextValue {
  token: string | null;
  user: UserOut | null;
  loadingUser: boolean;
  locale: Locale;
  unitSystem: UnitSystem;
  theme: ThemeMode;
  toasts: ToastItem[];
  setLocale: (next: Locale) => void;
  setUnitSystem: (next: UnitSystem) => void;
  toggleTheme: () => void;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    gdpr_consent: boolean;
  }) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
  notify: (type: ToastItem["type"], title: string, detail?: string) => void;
  dismissToast: (id: number) => void;
  t: (key: string) => string;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

let nextToastId = 1;

export function AppProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("srk_token"));
  const [user, setUser] = useState<UserOut | null>(null);
  const [loadingUser, setLoadingUser] = useState<boolean>(Boolean(localStorage.getItem("srk_token")));
  const [locale, setLocaleState] = useState<Locale>(
    () => (localStorage.getItem("srk_locale") as Locale | null) ?? "uk"
  );
  const [unitSystem, setUnitSystemState] = useState<UnitSystem>(
    () => (localStorage.getItem("srk_unit") as UnitSystem | null) ?? "metric"
  );
  const [theme, setTheme] = useState<ThemeMode>(
    () => (localStorage.getItem("srk_theme") as ThemeMode | null) ?? "dark"
  );
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    localStorage.setItem("srk_theme", theme);
  }, [theme]);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback(
    (type: ToastItem["type"], title: string, detail?: string) => {
      const id = nextToastId++;
      setToasts((prev) => [...prev.slice(-4), { id, type, title, detail }]);
      window.setTimeout(() => dismissToast(id), 4500);
    },
    [dismissToast]
  );

  const logout = useCallback(() => {
    localStorage.removeItem("srk_token");
    setToken(null);
    setUser(null);
    setLoadingUser(false);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      logout();
    });
    return () => setUnauthorizedHandler(null);
  }, [logout]);

  const refreshUser = useCallback(async () => {
    const activeToken = localStorage.getItem("srk_token");
    if (!activeToken) {
      setUser(null);
      setLoadingUser(false);
      return;
    }
    try {
      const me = await api.auth.getMe();
      setUser(me);
    } catch {
      logout();
    } finally {
      setLoadingUser(false);
    }
  }, [logout]);

  useEffect(() => {
    if (token) {
      setLoadingUser(true);
      void refreshUser();
    } else {
      setLoadingUser(false);
    }
  }, [token, refreshUser]);

  const setLocale = useCallback((next: Locale) => {
    localStorage.setItem("srk_locale", next);
    setLocaleState(next);
  }, []);

  const setUnitSystem = useCallback((next: UnitSystem) => {
    localStorage.setItem("srk_unit", next);
    setUnitSystemState(next);
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.auth.login(email, password);
    localStorage.setItem("srk_token", res.access_token);
    setToken(res.access_token);
    const me = await api.auth.getMe();
    setUser(me);
  }, []);

  const register = useCallback(
    async (payload: {
      email: string;
      full_name: string;
      password: string;
      gdpr_consent: boolean;
    }) => {
      await api.auth.register({
        ...payload,
        preferred_locale: locale,
        unit_system: unitSystem,
      });
      await login(payload.email, payload.password);
    },
    [locale, unitSystem, login]
  );

  const t = useCallback(
    (key: string) => TRANSLATIONS[locale][key] ?? key,
    [locale]
  );

  return (
    <AppContext.Provider
      value={{
        token,
        user,
        loadingUser,
        locale,
        unitSystem,
        theme,
        toasts,
        setLocale,
        setUnitSystem,
        toggleTheme,
        login,
        register,
        logout,
        refreshUser,
        notify,
        dismissToast,
        t,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside AppProvider");
  }
  return ctx;
}
