import {
  AnalyticsRecomputeResponse,
  AuditLogOut,
  BackupMetadataOut,
  BookingOut,
  CalibrationLogOut,
  CellOut,
  CellQrLookupOut,
  CertificateIssuedOut,
  CertificateOut,
  DiscrepancyDiagnoseResponse,
  DiscrepancyEvaluateResponse,
  DiscrepancyOut,
  DiscrepancyResolveResponse,
  GdprExportOut,
  ItemOut,
  Locale,
  LocalizedMessageOut,
  PlacementEventOut,
  RackAnalyticsSummaryOut,
  RackLayoutUpdateRequest,
  RackOut,
  RackSchemeOut,
  RackWithTokenOut,
  RemoteCalibrationJobOut,
  RetentionPurgeResponse,
  StateTransitionOut,
  SystemExportOut,
  SystemHealthOverviewOut,
  SystemImportResponse,
  SystemSettingOut,
  TokenResponse,
  UnitSystem,
  UsageAggregateOut,
  UserOut,
} from "../types/api";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  token?: string | null;
  locale?: Locale;
  unitSystem?: UnitSystem;
}

let onUnauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorizedHandler = handler;
}

function getContextHeaders(opts?: RequestOptions): Record<string, string> {
  const locale = opts?.locale ?? (localStorage.getItem("srk_locale") as Locale | null) ?? "uk";
  const unitSystem =
    opts?.unitSystem ?? (localStorage.getItem("srk_unit") as UnitSystem | null) ?? "metric";
  const token = opts?.token !== undefined ? opts.token : localStorage.getItem("srk_token");

  const headers: Record<string, string> = {
    "Accept-Language": locale,
    "X-Unit-System": unitSystem,
    "X-Timezone": "Europe/Kyiv",
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (opts?.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  return headers;
}

async function apiRequest<T>(path: string, opts?: RequestOptions): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    method: opts?.method ?? "GET",
    headers: getContextHeaders(opts),
    body: opts?.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });

  if (response.status === 401 && opts?.token !== null && !path.startsWith("/auth/login")) {
    onUnauthorizedHandler?.();
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = { detail: text };
  }

  if (!response.ok) {
    const errObj = parsed as Record<string, unknown> | null;
    const msg =
      (typeof errObj?.message === "string" && errObj.message) ||
      (typeof errObj?.detail === "string" && errObj.detail) ||
      `HTTP ${response.status}`;
    throw new ApiError(response.status, msg);
  }

  return parsed as T;
}

export const api = {
  auth: {
    login: (email: string, password: string) =>
      apiRequest<TokenResponse>("/auth/login", {
        method: "POST",
        body: { email, password },
        token: null,
      }),
    register: (payload: {
      email: string;
      full_name: string;
      password: string;
      preferred_locale: Locale;
      unit_system: UnitSystem;
      gdpr_consent: boolean;
    }) =>
      apiRequest<UserOut>("/auth/register", {
        method: "POST",
        body: { ...payload, timezone: "Europe/Kyiv" },
        token: null,
      }),
    getMe: () => apiRequest<UserOut>("/users/me"),
    exportGdpr: () => apiRequest<GdprExportOut>("/users/me/export"),
    anonymizeMe: () => apiRequest<LocalizedMessageOut>("/users/me", { method: "DELETE" }),
    listUsers: () => apiRequest<UserOut[]>("/users"),
    updateUser: (
      userId: string,
      payload: {
        full_name?: string;
        role?: string;
        preferred_locale?: string;
        unit_system?: string;
        is_active?: boolean;
      }
    ) => apiRequest<UserOut>(`/users/${userId}`, { method: "PATCH", body: payload }),
  },

  racks: {
    list: () => apiRequest<RackOut[]>("/racks"),
    create: (payload: {
      code: string;
      name: string;
      location: string;
      rows_count: number;
      cols_count: number;
      ble_mac_address: string;
      default_baseline_mm: number;
    }) => apiRequest<RackWithTokenOut>("/racks", { method: "POST", body: payload }),
    update: (rackId: string, payload: { name?: string; location?: string; status?: string }) =>
      apiRequest<RackOut>(`/racks/${rackId}`, { method: "PATCH", body: payload }),
    getScheme: (rackId: string) => apiRequest<RackSchemeOut>(`/racks/${rackId}/scheme`),
    updateLayout: (rackId: string, payload: RackLayoutUpdateRequest) =>
      apiRequest<RackSchemeOut>(`/racks/${rackId}/layout`, { method: "PUT", body: payload }),
    regenerateToken: (rackId: string) =>
      apiRequest<RackWithTokenOut>(`/racks/${rackId}/regenerate-device-token`, { method: "POST" }),
    startRemoteCalibration: (
      rackId: string,
      payload?: { only_empty?: boolean; cell_ids?: string[] }
    ) =>
      apiRequest<RemoteCalibrationJobOut>(`/racks/${rackId}/calibrate-remote`, {
        method: "POST",
        body: payload ?? { only_empty: true },
      }),
    getRemoteCalibration: (rackId: string) =>
      apiRequest<RemoteCalibrationJobOut | null>(`/racks/${rackId}/calibrate-remote`),
    cancelRemoteCalibration: (rackId: string) =>
      apiRequest<RemoteCalibrationJobOut | null>(`/racks/${rackId}/calibrate-remote`, {
        method: "DELETE",
      }),
  },

  cells: {
    lookupByQr: (qrToken: string) =>
      apiRequest<CellQrLookupOut>(`/cells/by-qr/${encodeURIComponent(qrToken)}`),
    update: (cellId: string, payload: { max_height_mm?: number; logical_status?: string }) =>
      apiRequest<CellOut>(`/cells/${cellId}`, { method: "PATCH", body: payload }),
    calibrate: (
      cellId: string,
      payload: {
        baseline_mm: number;
        threshold_delta_mm: number;
        hysteresis_mm: number;
        debounce_ms: number;
        sample_sigma_mm?: number | null;
      }
    ) =>
      apiRequest<CalibrationLogOut>(`/cells/${cellId}/calibration`, {
        method: "POST",
        body: { ...payload, source: "WEB_ADMIN" },
      }),
    listCalibrationLogs: (cellId: string) =>
      apiRequest<CalibrationLogOut[]>(`/cells/${cellId}/calibration-logs`),
  },

  items: {
    list: (includeInactive = false) =>
      apiRequest<ItemOut[]>(`/items?include_inactive=${includeInactive ? "true" : "false"}`),
    create: (payload: {
      sku: string;
      name_uk: string;
      name_en: string;
      category: string;
      expected_height_mm: number;
      height_tolerance_mm: number;
      description?: string;
    }) => apiRequest<ItemOut>("/items", { method: "POST", body: payload }),
    update: (
      itemId: string,
      payload: {
        name_uk?: string;
        name_en?: string;
        category?: string;
        expected_height_mm?: number;
        height_tolerance_mm?: number;
        description?: string;
        is_active?: boolean;
      }
    ) => apiRequest<ItemOut>(`/items/${itemId}`, { method: "PATCH", body: payload }),
    deactivate: (itemId: string) => apiRequest<void>(`/items/${itemId}`, { method: "DELETE" }),
  },

  bookings: {
    list: (status?: string) =>
      apiRequest<BookingOut[]>(`/bookings${status ? `?status=${encodeURIComponent(status)}` : ""}`),
    create: (payload: { cell_id: string; item_id: string; start_time: string; end_time: string }) =>
      apiRequest<BookingOut>("/bookings", { method: "POST", body: payload }),
    cancel: (bookingId: string) =>
      apiRequest<BookingOut>(`/bookings/${bookingId}/cancel`, { method: "PATCH" }),
    confirmPlacement: (
      bookingId: string,
      eventType: "QR_SCANNED" | "PLACEMENT_CONFIRMED" | "REMOVAL_CONFIRMED"
    ) =>
      apiRequest<PlacementEventOut>("/placements/confirm", {
        method: "POST",
        body: {
          booking_id: bookingId,
          event_type: eventType,
          source_channel: "WEB_CONSOLE",
        },
      }),
  },

  discrepancies: {
    list: (params?: { status?: string; rack_id?: string }) => {
      const qs = new URLSearchParams();
      if (params?.status) qs.set("status", params.status);
      if (params?.rack_id) qs.set("rack_id", params.rack_id);
      const q = qs.toString();
      return apiRequest<DiscrepancyOut[]>(`/discrepancies${q ? `?${q}` : ""}`);
    },
    evaluate: (rackId?: string) =>
      apiRequest<DiscrepancyEvaluateResponse>("/discrepancies/evaluate", {
        method: "POST",
        body: rackId ? { rack_id: rackId } : {},
      }),
    diagnose: (discrepancyId: string) =>
      apiRequest<DiscrepancyDiagnoseResponse>(`/discrepancies/${discrepancyId}/diagnose`, {
        method: "POST",
      }),
    resolve: (
      discrepancyId: string,
      payload: { status: "RESOLVED" | "IGNORED"; apply_suggested_fix: boolean; resolution_note?: string }
    ) =>
      apiRequest<DiscrepancyResolveResponse>(`/discrepancies/${discrepancyId}/resolve`, {
        method: "POST",
        body: payload,
      }),
  },

  analytics: {
    listAggregates: (limit = 100) =>
      apiRequest<UsageAggregateOut[]>(`/analytics/aggregates?limit=${limit}`),
    recompute: (payload: { period_date: string; rack_id?: string; include_hourly: boolean }) =>
      apiRequest<AnalyticsRecomputeResponse>("/analytics/aggregates/recompute", {
        method: "POST",
        body: payload,
      }),
    getRackSummary: (rackId: string, lookbackDays = 7) =>
      apiRequest<RackAnalyticsSummaryOut>(
        `/analytics/racks/${rackId}/summary?lookback_days=${lookbackDays}`
      ),
    exportCsvBlob: async (): Promise<Blob> => {
      const response = await fetch("/api/v1/analytics/aggregates/export", {
        headers: getContextHeaders(),
      });
      if (!response.ok) {
        throw new ApiError(response.status, `HTTP ${response.status}`);
      }
      return response.blob();
    },
  },

  telemetry: {
    listTransitions: (limit = 30) =>
      apiRequest<StateTransitionOut[]>(`/transitions?limit=${limit}`),
    health: () => apiRequest<{ status: string; database: string; timestamp_utc: string }>("/health"),
  },

  settings: {
    list: () => apiRequest<SystemSettingOut[]>("/settings"),
    update: (key: string, valueJson: Record<string, unknown>) =>
      apiRequest<SystemSettingOut>(`/settings/${encodeURIComponent(key)}`, {
        method: "PUT",
        body: { value_json: valueJson },
      }),
  },

  admin: {
    systemHealth: () => apiRequest<SystemHealthOverviewOut>("/admin/system/health"),
    createUser: (payload: {
      email: string;
      full_name: string;
      password: string;
      role: string;
    }) => apiRequest<UserOut>("/admin/users", { method: "POST", body: payload }),
    setUserStatus: (userId: string, isActive: boolean) =>
      apiRequest<UserOut>(`/admin/users/${userId}/status`, {
        method: "PATCH",
        body: { is_active: isActive },
      }),
    resetPassword: (userId: string, newPassword: string) =>
      apiRequest<LocalizedMessageOut>(`/admin/users/${userId}/reset-password`, {
        method: "POST",
        body: { new_password: newPassword },
      }),
    listAuditLogs: (actionType?: string, limit = 100) => {
      const qs = new URLSearchParams({ limit: String(limit) });
      if (actionType) qs.set("action_type", actionType);
      return apiRequest<AuditLogOut[]>(`/admin/audit-logs?${qs.toString()}`);
    },
    purgeExpired: (payload: {
      dry_run: boolean;
      telemetry_retention_days?: number;
      archive_retention_days?: number;
      include_archives?: boolean;
    }) =>
      apiRequest<RetentionPurgeResponse>("/admin/maintenance/purge-expired", {
        method: "POST",
        body: payload,
      }),
    createBackup: () => apiRequest<BackupMetadataOut>("/admin/backups", { method: "POST" }),
    listBackups: () => apiRequest<BackupMetadataOut[]>("/admin/backups"),
    downloadBackup: (backupId: string) =>
      apiRequest<SystemExportOut>(`/admin/backups/${encodeURIComponent(backupId)}`),
    exportBundle: () => apiRequest<SystemExportOut>("/admin/export"),
    importBundle: (payload: {
      sha256_checksum?: string | null;
      dry_run: boolean;
      data: Record<string, unknown>;
    }) => apiRequest<SystemImportResponse>("/admin/import", { method: "POST", body: payload }),
    listCertificates: () => apiRequest<CertificateOut[]>("/admin/certificates"),
    issueCertificate: (payload: {
      common_name: string;
      cert_type: "SERVER_TLS" | "IOT_DEVICE";
      validity_days: number;
      rack_id?: string | null;
    }) => apiRequest<CertificateIssuedOut>("/admin/certificates/issue", { method: "POST", body: payload }),
    rotateCertificate: (certId: string, validityDays: number) =>
      apiRequest<CertificateIssuedOut>(`/admin/certificates/${certId}/rotate`, {
        method: "POST",
        body: { validity_days: validityDays },
      }),
    revokeCertificate: (certId: string) =>
      apiRequest<CertificateOut>(`/admin/certificates/${certId}/revoke`, { method: "POST" }),
  },
};
