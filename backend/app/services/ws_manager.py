from collections import defaultdict
import logging
from fastapi import WebSocket

logger = logging.getLogger("smartrack.ws")

class WebSocketConnectionManager:

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, rack_key: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[rack_key].add(websocket)

    def disconnect(self, rack_key: str, websocket: WebSocket) -> None:
        if rack_key in self._connections:
            self._connections[rack_key].discard(websocket)
            if not self._connections[rack_key]:
                del self._connections[rack_key]

    async def broadcast(self, rack_keys: list[str], event_payload: dict) -> None:
        stale: list[tuple[str, WebSocket]] = []
        for key in rack_keys:
            for ws in list(self._connections.get(key, set())):
                try:
                    await ws.send_json(event_payload)
                except Exception as exc:
                    logger.warning("Помилка надсилання WebSocket-події клієнту: %s", exc)
                    stale.append((key, ws))
        for key, ws in stale:
            self.disconnect(key, ws)

ws_manager = WebSocketConnectionManager()
