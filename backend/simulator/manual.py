import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from smartcore.types import OnOff


@dataclass(frozen=True)
class Press:
    at: datetime
    device_code: str
    state: OnOff


@dataclass(frozen=True)
class ButtonChart:
    name: str
    placeholder: bool
    presses: tuple[Press, ...]


def load_chart(path: Path, day: date, tz: str) -> ButtonChart:
    data = json.loads(path.read_text(encoding="utf-8"))
    zone = ZoneInfo(tz)
    presses = tuple(
        sorted(
            (
                Press(
                    at=datetime.combine(day, time.fromisoformat(p["at"]), zone).astimezone(UTC),
                    device_code=p["device"],
                    state=p["state"],
                )
                for p in data["presses"]
            ),
            key=lambda p: p.at,
        )
    )
    placeholder = data.get("placeholder", False)
    return ButtonChart(name=data["name"], placeholder=placeholder, presses=presses)


def states_at(chart: ButtonChart, device_codes: Iterable[str], at: datetime) -> dict[str, OnOff]:
    """Device states after every press up to and including at; devices start off."""
    states: dict[str, OnOff] = dict.fromkeys(device_codes, "off")
    for press in chart.presses:
        if press.at > at:
            break
        if press.device_code in states:
            states[press.device_code] = press.state
    return states
