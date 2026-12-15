import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import { AuthScreen } from "./components/AuthScreen";
import { Layout, NavTab } from "./components/Layout";
import { AppProvider, useApp } from "./context/AppContext";
import { useRackWebSocket } from "./hooks/useRackWebSocket";
import { AdminPage } from "./pages/AdminPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { BookingsPage } from "./pages/BookingsPage";
import { CatalogPage } from "./pages/CatalogPage";
import { DiscrepanciesPage } from "./pages/DiscrepanciesPage";
import { LiveRackPage } from "./pages/LiveRackPage";
import { ProfilePage } from "./pages/ProfilePage";
import {
  ItemOut,
  RackOut,
  RackSchemeOut,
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
  const [openDiscrepanciesCount, setOpenDiscrepanciesCount] = useState<number>(0);
  const [highlightedCellCode, setHighlightedCellCode] = useState<string | null>(null);

  const selectedRackCode =
    racks.find((r) => r.id === selectedRackId)?.code ?? scheme?.rack.code ?? null;

  const refreshSchemeOnly = useCallback(async (rackId: string) => {
    if (!rackId) return;
    const [nextScheme, nextTransitions] = await Promise.all([
      api.racks.getScheme(rackId),
      api.telemetry.listTransitions(30),
    ]);
    setScheme(nextScheme);
    setTransitions(nextTransitions);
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

      if (event.event === "CELL_DISTANCE_UPDATED" && event.cell_code) {
        setScheme((prev) => {
          if (!prev) return prev;
          const factor = unitSystem === "imperial" ? 25.4 : 1;
          const unitLabel = unitSystem === "imperial" ? "in" : locale === "uk" ? "мм" : "mm";
          const nextDistMm = event.distance_mm ?? 0;
          const nextHeightMm = event.estimated_object_height_mm ?? event.estimated_height_mm ?? 0;

          return {
            ...prev,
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
