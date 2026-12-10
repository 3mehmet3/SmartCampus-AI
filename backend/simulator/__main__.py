import argparse
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from simulator.manual import load_chart
from simulator.offline import run
from simulator.scenario import load_scenario
from smartcore.campus import load_campus

DEFAULT_SCENARIO = Path(__file__).resolve().parent / "scenarios" / "demo.json"


def default_chart_path(scenario_path: Path) -> Path:
    return scenario_path.with_name(f"{scenario_path.stem}.manual.json")


def cmd_run(args: argparse.Namespace) -> int:
    campus = load_campus()
    scenario = load_scenario(args.scenario, campus.timezone)
    chart = None
    if args.mode == "manual":
        chart_path = args.chart or default_chart_path(args.scenario)
        if not chart_path.is_file():
            print(f"error: button chart not found: {chart_path}", file=sys.stderr)
            return 2
        day = scenario.start.astimezone(ZoneInfo(campus.timezone)).date()
        chart = load_chart(chart_path, day, campus.timezone)
        if chart.placeholder:
            print(
                f"warning: {chart_path.name} is a placeholder chart; "
                "manual results are sample usage only",
                file=sys.stderr,
            )
    out = args.out or Path("runs") / f"{scenario.name}-{args.mode}-{args.seed}"

    total = run(scenario, args.mode, args.seed, out, campus=campus, chart=chart).report["total"]
    print(f"{args.mode} {scenario.name} seed={args.seed}")
    print(f"energy_wh_estimated: {total['energy_wh_estimated']}")
    print(f"false_off_count: {total['false_off_count']}")
    print(f"vacant_on_minutes: {total['vacant_on_minutes']}")
    print(f"toggle_count: {total['toggle_count']}")
    print(f"out: {out}")
    return 0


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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
