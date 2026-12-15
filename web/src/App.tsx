import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import { AuthScreen } from "./components/AuthScreen";
import { Layout, NavTab } from "./components/Layout";
import { AppProvider, useApp } from "./context/AppContext";
import { useRackWebSocket } from "./hooks/useRackWebSocket";
import { SensorMotionMap } from "./components/RackLayoutEditor";
import { AdminPage } from "./pages/AdminPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { BookingsPage } from "./pages/BookingsPage";
import { CatalogPage } from "./pages/CatalogPage";
import { DiscrepanciesPage } from "./pages/DiscrepanciesPage";
import { LiveRackPage } from "./pages/LiveRackPage";
import { ProfilePage } from "./pages/ProfilePage";
import {
  CellSignalHealthOut,
  ItemOut,
  RackOut,
  RackSchemeOut,
  RemoteCalibrationJobOut,
  StateTransitionOut,
  WsRackEvent,
} from "./types/api";

function DashboardShell() {
  const { user, loadingUser, locale, unitSystem, notify } = useApp();
  const [activeTab, setActiveTab] = useState<NavTab>("rack");
  const [racks, setRacks] = useState<RackOut[]>([]);
  const [selectedRackId, setSelectedRackId] = useState<string>("");
  const [scheme, setScheme] = useState<RackSchemeOut | null>(null);
  const [items, setItems] = useState<ItemOut[]>([]);
  const [transitions, setTransitions] = useState<StateTransitionOut[]>([]);
  const [sensorHealth, setSensorHealth] = useState<CellSignalHealthOut[]>([]);
  const [openDiscrepanciesCount, setOpenDiscrepanciesCount] = useState<number>(0);
  const [highlightedCellCode, setHighlightedCellCode] = useState<string | null>(null);
  const [motionBySensor, setMotionBySensor] = useState<SensorMotionMap>({});
  const [calibrationJob, setCalibrationJob] = useState<RemoteCalibrationJobOut | null>(null);

  const selectedRack = racks.find((r) => r.id === selectedRackId) ?? scheme?.rack ?? null;
  const selectedRackCode = selectedRack?.code ?? null;

  const refreshSchemeOnly = useCallback(async (rackId: string) => {
    if (!rackId) return;
    const [nextScheme, nextTransitions, nextSummary] = await Promise.all([
      api.racks.getScheme(rackId),
      api.telemetry.listTransitions(30),
      api.analytics.getRackSummary(rackId, 7).catch(() => null),
    ]);
    setScheme(nextScheme);
    setTransitions(nextTransitions);
    if (nextSummary) {
      setSensorHealth(nextSummary.sensor_health);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    if (!user) return;
    try {
      const [rackList, catalogItems, openDisc] = await Promise.all([
        api.racks.list(),
        api.items.list(false),
        api.discrepancies.list({ status: "OPEN" }),
      ]);
      setRacks(rackList);
      setItems(catalogItems);
      setOpenDiscrepanciesCount(openDisc.length);

      const targetId =
        rackList.some((r) => r.id === selectedRackId) && selectedRackId
          ? selectedRackId
          : rackList[0]?.id ?? "";
      if (targetId) {
        setSelectedRackId(targetId);
        await refreshSchemeOnly(targetId);
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load workspace");
    }
  }, [user, selectedRackId, refreshSchemeOnly, notify]);

  useEffect(() => {
    if (user) {
      void refreshAll();
    }
  }, [user, locale, unitSystem, refreshAll]);

  useEffect(() => {
    if (!user || !selectedRackId) return;
    const timer = window.setInterval(() => {
      void Promise.all([
        api.racks.list().then(setRacks).catch(() => undefined),
        refreshSchemeOnly(selectedRackId).catch(() => undefined),
      ]);
    }, 10000);
    return () => window.clearInterval(timer);
  }, [user, selectedRackId, refreshSchemeOnly]);

  useEffect(() => {
    setActiveTab("rack");
  }, [user?.id]);

  useEffect(() => {
    if (
      activeTab === "admin" &&
      user &&
      user.role !== "ADMIN" &&
      user.role !== "LAB_MANAGER"
    ) {
      setActiveTab("rack");
    }
  }, [activeTab, user]);

  const handleWsEvent = useCallback(
    (event: WsRackEvent) => {
      if (event.cell_code) {
        setHighlightedCellCode(event.cell_code);
        window.setTimeout(() => {
          setHighlightedCellCode((cur) => (cur === event.cell_code ? null : cur));
        }, 1200);
      }

      const nowIso = new Date().toISOString();
      setRacks((prev) =>
        prev.map((r) =>
          r.id === selectedRackId
            ? {
                ...r,
                status: "ONLINE",
                last_seen_at: r.last_seen_at
                  ? { ...r.last_seen_at, utc: nowIso }
                  : { utc: nowIso, local: nowIso, timezone: "UTC", text_direction: "ltr" },
              }
            : r
        )
      );

      if (event.event === "CELL_DISTANCE_UPDATED" && event.cell_code) {
        const nextDistMm = event.distance_mm ?? 0;
        const nextHeightMm = event.estimated_object_height_mm ?? event.estimated_height_mm ?? 0;
        const motionSensorKey = event.sensor_code ?? event.cell_code;
        if (motionSensorKey && (event.physical_state === "OCCUPIED" || nextHeightMm >= 25)) {
          setMotionBySensor((prev) => ({
            ...prev,
            [motionSensorKey]: {
              distanceMm: nextDistMm,
              heightMm: nextHeightMm,
              atMs: Date.now(),
            },
          }));
        }

        setScheme((prev) => {
          if (!prev) return prev;
          const factor = unitSystem === "imperial" ? 25.4 : 1;
          const unitLabel = unitSystem === "imperial" ? "in" : locale === "uk" ? "мм" : "mm";

          return {
            ...prev,
            rack: {
              ...prev.rack,
              status: "ONLINE",
              last_seen_at: prev.rack.last_seen_at
                ? { ...prev.rack.last_seen_at, utc: nowIso }
                : { utc: nowIso, local: nowIso, timezone: "UTC", text_direction: "ltr" },
            },
            cells: prev.cells.map((cell) =>
              cell.cell_code === event.cell_code
                ? {
                    ...cell,
                    last_distance: {
                      mm: nextDistMm,
                      display_value: Number((nextDistMm / factor).toFixed(unitSystem === "imperial" ? 2 : 0)),
                      display_unit: unitLabel,
                    },
                    estimated_object_height: {
                      mm: nextHeightMm,
                      display_value: Number((nextHeightMm / factor).toFixed(unitSystem === "imperial" ? 2 : 0)),
                      display_unit: unitLabel,
                    },
                    physical_state: event.physical_state ?? cell.physical_state,
                    logical_status: event.logical_status ?? cell.logical_status,
                    fsm_state: event.fsm_state ?? cell.fsm_state,
                    ui_color: event.ui_color ?? cell.ui_color,
                  }
                : cell
            ),
          };
        });
      } else if (event.event === "CALIBRATION_JOB_UPDATED" && event.job) {
        setCalibrationJob(event.job);
      } else if (event.event === "RACK_LAYOUT_UPDATED") {
        void refreshAll();
      } else if (
        event.event === "TRANSITION_OCCURRED" ||
        event.event === "CELL_CALIBRATED" ||
        event.event === "DISCREPANCY_DETECTED"
      ) {
        if (selectedRackId) {
          void refreshSchemeOnly(selectedRackId);
        }
        if (event.event === "DISCREPANCY_DETECTED") {
          setOpenDiscrepanciesCount((c) => c + 1);
          notify(
            "warning",
            `${event.cell_code ?? ""}: ${event.rule_code ?? "Discrepancy"}`,
            event.llm_explanation_uk
          );
        }
      }
    },
    [locale, unitSystem, selectedRackId, refreshSchemeOnly, notify]
  );

  const { connected, events, clearEvents } = useRackWebSocket(
    user ? selectedRackCode : null,
    handleWsEvent
  );

  if (loadingUser) {
    return (
      <div className="min-h-screen bg-[#070B14] text-slate-300 flex items-center justify-center font-mono text-sm">
        Connecting to SmartRack Control Room...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen />;
  }

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      wsConnected={connected}
      activeRack={selectedRack}
      cells={scheme?.cells ?? []}
      sensorHealth={sensorHealth}
      openDiscrepanciesCount={openDiscrepanciesCount}
    >
      {activeTab === "rack" && (
        <LiveRackPage
          racks={racks}
          selectedRackId={selectedRackId}
          onSelectRackId={(id) => {
            setSelectedRackId(id);
            void refreshSchemeOnly(id);
          }}
          scheme={scheme}
          items={items}
          transitions={transitions}
          sensorHealth={sensorHealth}
          motionBySensor={motionBySensor}
          calibrationJob={calibrationJob}
          onCalibrationJobChange={setCalibrationJob}
          wsEvents={events}
          onClearWsEvents={clearEvents}
          highlightedCellCode={highlightedCellCode}
          onRefresh={refreshAll}
        />
      )}

      {activeTab === "bookings" && (
        <BookingsPage
          cells={scheme?.cells ?? []}
          items={items}
          onSchemeRefresh={refreshAll}
        />
      )}

      {activeTab === "catalog" && (
        <CatalogPage items={items} onRefresh={refreshAll} />
      )}

      {activeTab === "discrepancies" && (
        <DiscrepanciesPage
          selectedRackId={selectedRackId}
          cells={scheme?.cells ?? []}
          onSchemeRefresh={refreshAll}
          onOpenCountChange={setOpenDiscrepanciesCount}
        />
      )}

      {activeTab === "analytics" && (
        <AnalyticsPage
          racks={racks}
          selectedRackId={selectedRackId}
          onSelectRackId={(id) => {
            setSelectedRackId(id);
            void refreshSchemeOnly(id);
          }}
        />
      )}

      {activeTab === "admin" && (
        <AdminPage racks={racks} />
      )}

      {activeTab === "profile" && <ProfilePage />}
    </Layout>
  );
}

export default function App() {
  return (
    <AppProvider>
      <DashboardShell />
    </AppProvider>
  );
}
