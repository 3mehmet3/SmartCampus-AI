"""Bridge to the maket's ESP32: GET /veri normalized and stored; dashboard commands (V23)."""

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any, Literal, get_args

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import session_factory
from app.models import MaketSample

log = logging.getLogger(__name__)

ROOMS = ("AMFI", "KORIDOR", "SINIF", "LAB")
FAN_ROOMS = ("AMFI", "LAB")
EXPERIMENTS = (
    "Manuel",
    "Klasik",
    "Kural tabanlı",
    "YZ (öğrenmeden)",
    "YZ (öğrendikten sonra)",
    "Backend (kural motoru)",
)
# Real seconds per simulated hour per experiment row (firmware SIM_SAAT_SN, BACKEND_SIM_SAAT_SN).
SIM_HOUR_S = (20.0, 20.0, 20.0, 20.0, 20.0, 40.0)
MODEL_HOURS = tuple(range(8, 16))
TIMEOUT_S = 2.0
CACHE_S = 1.0
MAX_GAP_S = 10.0
Command = Literal[
    "klasik",
    "kural",
    "yz",
    "backend",
    "sim",
    "gercek",
    "gun0",
    "gun1",
    "gun2",
    "gun3",
    "gun4",
    "baslat",
    "durdur",
    "egit",
    "modelsifirla",
    "sayacsifirla",
]
COMMANDS = get_args(Command)


class MaketOffline(Exception):
    pass


def school_day_wh(wh: float | None, row: int) -> float | None:
    """Energy of a maket run scaled to a real 8-hour school day."""
    if wh is None:
        return None
    return round(wh * 3600 / SIM_HOUR_S[row], 1)


def experiment(row: int, kova: dict[str, Any]) -> dict[str, Any]:
    return {
        "label": EXPERIMENTS[row],
        "wh": kova.get("wh"),
        "school_day_wh": school_day_wh(kova.get("wh"), row),
        "wasted_room_min": kova.get("bosa"),
        "dark_room_min": kova.get("karanlik"),
        "minutes": kova.get("dk"),
        "done": kova.get("tamam"),
    }


def lost(row: dict[str, Any]) -> bool:
    """An experiment row the maket no longer holds (rebooted or counters reset)."""
    return not row.get("done") and not row.get("minutes") and not row.get("wh")


def keep_finished(
    experiments: list[dict[str, Any]], stored: dict[int, tuple[datetime, dict[str, Any]]]
) -> list[dict[str, Any]]:
    """Lost rows show their last stored result instead."""
    kept = []
    for i, row in enumerate(experiments):
        if lost(row) and i in stored:
            at, kova = stored[i]
            row = {**experiment(i, kova), "stored_at": at.isoformat()}
        kept.append(row)
    return kept


async def stored_experiments(session: AsyncSession) -> dict[int, tuple[datetime, dict[str, Any]]]:
    """Per experiment row, the kova of the latest sample in which it was finished."""
    found = {}
    for i in range(len(EXPERIMENTS)):
        kova = MaketSample.raw["kova"][i]
        # The manual row never finishes; any measured energy counts.
        finished = kova["wh"].as_float() > 0 if i == 0 else kova["tamam"].as_boolean()
        row = (
            await session.execute(
                select(MaketSample.fetched_at, kova)
                .where(finished)
                .order_by(MaketSample.fetched_at.desc())
                .limit(1)
            )
        ).first()
        if row is not None:
            found[i] = (row[0], row[1])
    return found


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
    link = raw.get("backend") or {}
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
        "backend_link": {
            "ok": link.get("ok"),
            "status_code": link.get("kod"),
            "requests": link.get("istek"),
            "errors": link.get("hata"),
            "url": link.get("adres"),
        },
        "power": {"ma": raw.get("mA"), "v": raw.get("V"), "w": raw.get("W")},
        "rooms": rooms,
        "sensors": {
            "motion": s.get("hareket"),
            "light_raw": s.get("isik"),
            "temperature_c": s.get("sic"),
            "humidity_pct": s.get("nem"),
        },
        "experiments": [
            experiment(i, k) for i, k in enumerate((raw.get("kova") or [])[: len(EXPERIMENTS)])
        ],
        "model_hours": list(MODEL_HOURS),
    }


class MaketBridge:
    """Fetches /veri at most once per CACHE_S; keeps the last successful answer as received."""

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
        self.last_reading: tuple[datetime, dict[str, Any]] | None = None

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
                raw = response.json()
                data = normalize(raw)
        except (httpx.HTTPError, ValueError, AttributeError, TypeError) as exc:
            result: dict[str, Any] = {"connected": False, "error": type(exc).__name__}
        else:
            self.last_reading = (now, raw)
            result = {"connected": True, "fetched_at": now.isoformat(), **data}
        self._last, self._last_at = result, now
        return result

    async def command(self, name: str) -> None:
        """GET /komut?c=name, as the ESP32's own panel does; the next snapshot is fetched fresh."""
        if name not in COMMANDS:
            raise ValueError(f"unknown command {name}")
        if not self.url:
            raise MaketOffline("ESP32_URL tanımlı değil")
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_S, transport=self._transport) as http:
                response = await http.get(f"{self.url}/komut", params={"c": name})
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise MaketOffline(type(exc).__name__) from exc
        self._last = None


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return int(value) if math.isfinite(value) and value == int(value) else None


def _float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def sample_from(at: datetime, raw: dict[str, Any]) -> MaketSample:
    """Columns are best-effort; a field of an unexpected type becomes NULL, raw keeps it."""
    data = normalize(raw)
    return MaketSample(
        fetched_at=at,
        mode=data["mode"],
        control=_text(data["control"]),
        environment=_text(data["environment"]),
        running=data["running"],
        sim_day=_int(data["sim_clock"]["day"]),
        sim_minute=_int(data["sim_clock"]["minute"]),
        power_w=_float(data["power"]["w"]),
        voltage_v=_float(data["power"]["v"]),
        current_ma=_float(data["power"]["ma"]),
        raw=raw,
    )


async def save_sample(at: datetime, raw: dict[str, Any]) -> None:
    async with session_factory()() as session:
        session.add(sample_from(at, raw))
        await session.commit()


async def power_history(session: AsyncSession, since: datetime) -> list[tuple[datetime, float]]:
    rows = await session.execute(
        select(MaketSample.fetched_at, MaketSample.power_w)
        .where(MaketSample.fetched_at >= since, MaketSample.power_w.is_not(None))
        .order_by(MaketSample.fetched_at)
    )
    return [(at, w) for at, w in rows]


def energy_wh(points: Sequence[tuple[datetime, float]], max_gap_s: float = MAX_GAP_S) -> float:
    """Left-rectangle integral; a gap longer than max_gap_s (maket offline) adds nothing."""
    total = 0.0
    for (prev_at, prev_w), (at, _) in zip(points, points[1:], strict=False):
        gap_s = (at - prev_at).total_seconds()
        if 0 < gap_s <= max_gap_s:
            total += prev_w * gap_s / 3600
    return total


Writer = Callable[[datetime, dict[str, Any]], Awaitable[None]]


async def poll(
    bridge: MaketBridge,
    write: Writer,
    interval_s: float,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Stores every new successful reading; logs only when the state changes; never raises."""
    connected: bool | None = None
    written: tuple[datetime, dict[str, Any]] | None = None
    failing = False
    while True:
        try:
            result = await bridge.snapshot()
            if result["connected"] != connected:
                connected = result["connected"]
                if connected:
                    log.warning("maket connected: %s", bridge.url)
                else:
                    log.warning("maket not connected (%s): %s", result.get("error"), bridge.url)
            reading = bridge.last_reading
            if connected and reading is not None and reading is not written:
                await write(*reading)
                written = reading
                if failing:
                    log.warning("maket samples are stored again")
                failing = False
        except Exception:
            if not failing:
                log.exception("maket sample could not be stored")
            failing = True
        await sleep(interval_s)


def start_polling(
    bridge: MaketBridge, interval_s: float, write: Writer = save_sample
) -> asyncio.Task[None] | None:
    if not bridge.url:
        return None
    return asyncio.create_task(poll(bridge, write, interval_s), name="maket-poll")


async def stop_polling(task: asyncio.Task[None] | None) -> None:
    if task is None:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
