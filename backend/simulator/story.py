from collections.abc import Sequence

from simulator.manual import ButtonChart
from simulator.offline import run
from simulator.scenario import Scenario
from smartcore.metrics import compare
from smartcore.types import Campus, ComparisonReport, MetricsReport, RuleConfig

BEFORE = "Akıllı (önce)"
AFTER = "Akıllı (sonra)"
ROWS = (
    ("Enerji (Wh, tahmini)", "energy_wh_estimated"),
    ("Tasarruf (%)", "savings_pct"),
    ("Hatalı kapatma", "false_off_count"),
    ("Boşken açık (dk)", "vacant_on_minutes"),
)


def before_after(
    scenario: Scenario,
    seed: int,
    chart: ButtonChart,
    campus: Campus,
    before: Sequence[RuleConfig],
    after: Sequence[RuleConfig] | None = None,
) -> tuple[ComparisonReport, MetricsReport]:
    """Manual, smart with old rules and (if given) smart with new rules, same scenario and seed."""
    manual = run(scenario, "manual", seed, campus=campus, chart=chart).report
    smart = run(scenario, "smart", seed, campus=campus, rules=before).report
    columns = [(BEFORE, smart)]
    if after is not None:
        columns.append((AFTER, run(scenario, "smart", seed, campus=campus, rules=after).report))
    return compare(manual, columns), smart


def comparison_table(report: ComparisonReport) -> str:
    columns = report["columns"]
    rows = [["", *(c["label"] for c in columns)]]
    rows += [[name, *(_cell(c[key]) for c in columns)] for name, key in ROWS]
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(_pad(r, widths)) for r in rows]
    return "\n".join([f"{report['scenario']} seed={report['seed']}", *lines])


def _pad(row: list[str], widths: list[int]) -> list[str]:
    cells = [v.rjust(w) for v, w in zip(row[1:], widths[1:], strict=True)]
    return [row[0].ljust(widths[0]), *cells]


def _cell(value: float | None) -> str:
    return "-" if value is None else format(value, "g").replace(".", ",")
