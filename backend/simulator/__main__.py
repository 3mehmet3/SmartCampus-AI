import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from advisor.client import client_from_env
from simulator.http import run_http
from simulator.manual import ButtonChart, load_chart
from simulator.offline import run
from simulator.scenario import Scenario, load_scenario
from simulator.story import revert_change, story
from smartcore.campus import load_campus
from smartcore.types import Campus, StaleChange

DEFAULT_SCENARIO = Path(__file__).resolve().parent / "scenarios" / "demo.json"
STATE_DIR = Path("runs")


def default_chart_path(scenario_path: Path) -> Path:
    return scenario_path.with_name(f"{scenario_path.stem}.manual.json")


def cmd_run(args: argparse.Namespace) -> int:
    campus = load_campus()
    scenario = load_scenario(args.scenario, campus.timezone)
    chart = None
    if args.mode == "manual":
        chart = manual_chart(args, scenario, campus)
        if chart is None:
            return 2
    out = args.out or Path("runs") / f"{scenario.name}-{args.mode}-{args.seed}"

    total = run(scenario, args.mode, args.seed, out, campus=campus, chart=chart).report["total"]
    print(f"{args.mode} {scenario.name} seed={args.seed}")
    print(f"energy_wh_estimated: {total['energy_wh_estimated']}")
    print(f"false_off_count: {total['false_off_count']}")
    print(f"vacant_on_minutes: {total['vacant_on_minutes']}")
    print(f"toggle_count: {total['toggle_count']}")
    print(f"out: {out}")
    return 0


def manual_chart(
    args: argparse.Namespace, scenario: Scenario, campus: Campus
) -> ButtonChart | None:
    chart_path = args.chart or default_chart_path(args.scenario)
    if not chart_path.is_file():
        print(f"error: button chart not found: {chart_path}", file=sys.stderr)
        return None
    day = scenario.start.astimezone(ZoneInfo(campus.timezone)).date()
    chart = load_chart(chart_path, day, campus.timezone)
    if chart.placeholder:
        print(
            f"warning: {chart_path.name} is a placeholder chart; "
            "manual results are sample usage only",
            file=sys.stderr,
        )
    return chart


def cmd_story(args: argparse.Namespace) -> int:
    campus = load_campus()
    scenario = load_scenario(args.scenario, campus.timezone)
    chart = manual_chart(args, scenario, campus)
    if chart is None:
        return 2
    client = client_from_env()
    asyncio.run(
        story(scenario, args.seed, chart, campus, client, args.state, input, print, _now)
    )
    return 0


def cmd_revert(args: argparse.Namespace) -> int:
    try:
        rule = revert_change(args.state, load_campus(), args.change_id, _now())
    except (KeyError, StaleChange) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"#{args.change_id} geri alındı: {rule.code} v{rule.version}")
    return 0


def cmd_http(args: argparse.Namespace) -> int:
    api_key = os.environ.get("INGEST_API_KEY")
    if not api_key:
        print("error: INGEST_API_KEY is not set", file=sys.stderr)
        return 2
    campus = load_campus()
    scenario = load_scenario(args.scenario, campus.timezone)

    async def send() -> None:
        async with httpx.AsyncClient(base_url=args.url, timeout=10) as client:
            result = await run_http(scenario, args.seed, campus, client, api_key, args.speed)
        print(
            f"packets: {result.packets} accepted: {result.accepted} "
            f"duplicates: {result.duplicates} rejected: {len(result.rejected)}"
        )

    try:
        asyncio.run(send())
    except httpx.HTTPError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def _now() -> datetime:
    return datetime.now(UTC)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m simulator")
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="run a scenario offline and write metrics")
    run_parser.add_argument("--mode", choices=["smart", "manual"], required=True)
    run_parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    run_parser.add_argument("--seed", type=int, default=42)
    run_parser.add_argument("--out", type=Path, help="default: runs/<scenario>-<mode>-<seed>")
    run_parser.add_argument("--chart", type=Path, help="default: <scenario>.manual.json")
    run_parser.set_defaults(func=cmd_run)

    story_parser = commands.add_parser(
        "story", help="manual and smart runs, llm suggestions with e/h approval, before/after table"
    )
    story_parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    story_parser.add_argument("--seed", type=int, default=42)
    story_parser.add_argument("--chart", type=Path, help="default: <scenario>.manual.json")
    story_parser.add_argument("--state", type=Path, default=STATE_DIR, help="default: runs")
    story_parser.set_defaults(func=cmd_story)

    revert_parser = commands.add_parser("revert", help="undo an approved rule change")
    revert_parser.add_argument("change_id", type=int)
    revert_parser.add_argument("--state", type=Path, default=STATE_DIR, help="default: runs")
    revert_parser.set_defaults(func=cmd_revert)

    http_parser = commands.add_parser("http", help="send the scenario to the ingest endpoint")
    http_parser.add_argument("--url", default="http://localhost:8000")
    http_parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    http_parser.add_argument("--seed", type=int, default=42)
    http_parser.add_argument(
        "--speed", type=float, default=60, help="simulated seconds per real second; 0: no wait"
    )
    http_parser.set_defaults(func=cmd_http)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
