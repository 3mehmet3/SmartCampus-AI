"""Read-only bridge to the maket's ESP32: GET /veri, normalized for the dashboard."""

from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

ROOMS = ("AMFI", "KORIDOR", "SINIF", "LAB")
FAN_ROOMS = ("AMFI", "LAB")
EXPERIMENTS = ("Manuel", "Klasik", "Kural tabanlı", "YZ (öğrenmeden)", "YZ (öğrendikten sonra)")
MODEL_HOURS = tuple(range(8, 16))
TIMEOUT_S = 2.0
CACHE_S = 1.0
HISTORY_POINTS = 600
MAX_GAP_S = 10.0


def normalize(raw: dict[str, Any]) -> dict[str, Any]:
    oda = raw.get("oda") or []
    model = raw.get("model") or []
    fans = dict(zip(FAN_ROOMS, raw.get("fan") or [], strict=False))
    rooms = []
    for i, code in enumerate(ROOMS):
        r = oda[i] if i < len(oda) else {}
        rooms.append(
            {
                "room_code": code,
                "occupied": r.get("dolu"),
                "seen_occupied": r.get("gorunen"),
                "daylight": r.get("gun"),
                "light_pct": r.get("isik"),
                "occupancy_p": r.get("p"),
                "temperature_c": r.get("sic"),
                "fan_pct": fans.get(code),
                "learned": model[i] if i < len(model) else [],
            }
        )
    s = raw.get("s") or {}
    return {
        "mode": "manual" if raw.get("mod") == "MANUEL" else "auto",
        "control": raw.get("kontrol"),
        "environment": raw.get("ortam"),
        "running": bool(raw.get("calisiyor")),
        "sim_clock": {
            "day": raw.get("gun"),
            "minute": raw.get("dk"),
            "progress_pct": raw.get("ilerleme"),
            "cloud": raw.get("bulut"),
        },
        "training_weeks": raw.get("egitim"),
        "power": {"ma": raw.get("mA"), "v": raw.get("V"), "w": raw.get("W")},
        "rooms": rooms,
        "sensors": {
            "motion": s.get("hareket"),
            "light_raw": s.get("isik"),
            "temperature_c": s.get("sic"),
            "humidity_pct": s.get("nem"),
        },
        "experiments": [
            {
                "label": EXPERIMENTS[i],
                "wh": k.get("wh"),
                "wasted_room_min": k.get("bosa"),
                "dark_room_min": k.get("karanlik"),
                "minutes": k.get("dk"),
                "done": k.get("tamam"),
            }
            for i, k in enumerate((raw.get("kova") or [])[: len(EXPERIMENTS)])
        ],
        "model_hours": list(MODEL_HOURS),
    }


class MaketBridge:
    """Fetches /veri at most once per CACHE_S and keeps the measured power history."""

    def __init__(
        self,
        url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.url = url.rstrip("/")
        self._transport = transport
        self._clock = clock
        self._last: dict[str, Any] | None = None
        self._last_at: datetime | None = None
        self.history: deque[tuple[datetime, float]] = deque(maxlen=HISTORY_POINTS)
        self.energy_wh = 0.0

    async def snapshot(self) -> dict[str, Any]:
        if not self.url:
            return {"connected": False, "error": "ESP32_URL tanımlı değil"}
        now = self._clock()
        if self._last is not None and (now - self._last_at).total_seconds() < CACHE_S:
            return self._last
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_S, transport=self._transport) as http:
                response = await http.get(f"{self.url}/veri")
                response.raise_for_status()
                data = normalize(response.json())
        except (httpx.HTTPError, ValueError, AttributeError, TypeError) as exc:
            result: dict[str, Any] = {"connected": False, "error": type(exc).__name__}
        else:
            self._record(now, data["power"]["w"])
            result = {
                "connected": True,
                "fetched_at": now.isoformat(),
                **data,
                "power_history": [[t.isoformat(), w] for t, w in self.history],
                "energy_wh": round(self.energy_wh, 4),
            }
        self._last, self._last_at = result, now
        return result

    def _record(self, at: datetime, watts: float | None) -> None:
        if watts is None:
            return
        if self.history:
            prev_at, prev_w = self.history[-1]
            gap_s = (at - prev_at).total_seconds()
            if 0 < gap_s <= MAX_GAP_S:
                self.energy_wh += prev_w * gap_s / 3600
        self.history.append((at, float(watts)))
