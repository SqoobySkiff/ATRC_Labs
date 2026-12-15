import { useCallback, useEffect, useRef, useState } from "react";
import { WsRackEvent } from "../types/api";

export interface LiveEventEntry {
  id: number;
  receivedAt: string;
  payload: WsRackEvent;
}

export function useRackWebSocket(
  rackCode: string | null,
  onEvent: (event: WsRackEvent) => void
) {
  const [connected, setConnected] = useState(false);
  const [events, setEvents] = useState<LiveEventEntry[]>([]);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;
  const seqRef = useRef(1);

  const clearEvents = useCallback(() => {
    setEvents([]);
  }, []);

  useEffect(() => {
    if (!rackCode) {
      setConnected(false);
      return;
    }

    let cancelled = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let backoffMs = 1500;

    const connect = () => {
      if (cancelled) return;
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws/v1/racks/${encodeURIComponent(rackCode)}/live`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (cancelled) return;
        setConnected(true);
        backoffMs = 1500;
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, 25000);
      };

      ws.onmessage = (msg) => {
        if (cancelled) return;
        try {
          const payload = JSON.parse(msg.data) as WsRackEvent;
          onEventRef.current(payload);
          const entry: LiveEventEntry = {
            id: seqRef.current++,
            receivedAt: new Date().toLocaleTimeString(),
            payload,
          };
          setEvents((prev) => [entry, ...prev].slice(0, 35));
        } catch {
          return;
        }
      };

      ws.onclose = () => {
        if (pingTimer !== null) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (cancelled) return;
        setConnected(false);
        reconnectTimer = window.setTimeout(() => {
          backoffMs = Math.min(backoffMs * 2, 10000);
          connect();
        }, backoffMs);
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      cancelled = true;
      setConnected(false);
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (pingTimer !== null) window.clearInterval(pingTimer);
      ws?.close();
    };
  }, [rackCode]);

  return { connected, events, clearEvents };
}
