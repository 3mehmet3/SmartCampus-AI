import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from advisor.client import LLMClient
from advisor.service import suggest
from simulator.context import suggestion_context
from simulator.effect import Effect, measure_change
from simulator.manual import ButtonChart
from simulator.offline import run
from simulator.scenario import Scenario
from smartcore.metrics import compare
from smartcore.rule_changes import approve, propose, reject, revert
from smartcore.types import (
    Campus,
    ComparisonReport,
    MetricsReport,
    RuleChange,
    RuleConfig,
    Suggestion,
)

RULES_FILE = "rules.json"
CHANGES_FILE = "rule_changes.json"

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


async def story(
    scenario: Scenario,
    seed: int,
    chart: ButtonChart,
    campus: Campus,
    client: LLMClient,
    state_dir: Path,
    ask: Callable[[str], str],
    say: Callable[[str], None],
    now: Callable[[], datetime],
) -> ComparisonReport:
    """Run, ask the LLM for suggestions, approve each with e/h, run again and compare."""
    rules, changes = load_state(state_dir, campus)
    before = list(rules.values())
    report, smart = before_after(scenario, seed, chart, campus, before)
    say(comparison_table(report))

    result = await suggest(suggestion_context(smart, rules), rules, client)
    if result["status"] != "ok":
        say(f"{result['message']} ({result['call']['status']})")
        return report

    approved = 0
    for s in result["accepted"]:
        change = propose(rules[s["rule_code"]], s, max((c.id for c in changes), default=0) + 1)
        say(describe(change.id, s))
        effect = measure_change(
            scenario,
            seed,
            campus,
            list(rules.values()),
            change.rule_code,
            change.old_params,
            change.new_params,
        )
        say(describe_effect(effect))
        if ask("Onaylıyor musunuz? (e/h) ").strip().lower() == "e":
            rules[change.rule_code], change = approve(rules[change.rule_code], change, now())
            approved += 1
            say(f"#{change.id} onaylandı: {change.rule_code} v{rules[change.rule_code].version}")
        else:
            change = reject(change, now())
            say(f"#{change.id} reddedildi")
        changes.append(change)
    save_state(state_dir, rules, changes)

    if approved:
        report, _ = before_after(scenario, seed, chart, campus, before, list(rules.values()))
        say(comparison_table(report))
    return report


def revert_change(state_dir: Path, campus: Campus, change_id: int, now: datetime) -> RuleConfig:
    rules, changes = load_state(state_dir, campus)
    i = next((i for i, c in enumerate(changes) if c.id == change_id), None)
    if i is None:
        raise KeyError(f"no rule change #{change_id}")
    rule, changes[i] = revert(rules[changes[i].rule_code], changes[i], now)
    rules[rule.code] = rule
    save_state(state_dir, rules, changes)
    return rule


VERDICTS = {"better": "iyileştirir", "neutral": "etkisiz", "worse": "kötüleştirir"}


def describe_effect(e: Effect) -> str:
    b, a = e["before"], e["after"]
    return (
        f"Simülasyonda ölçülen etki ({e['scenario']}, seed {e['seed']}): "
        f"enerji {_cell(b['energy_wh_estimated'])} → {_cell(a['energy_wh_estimated'])} Wh · "
        f"hatalı kapatma {_cell(b['false_off_count'])} → {_cell(a['false_off_count'])} · "
        f"boşken açık {_cell(b['vacant_on_minutes'])} → {_cell(a['vacant_on_minutes'])} dk · "
        f"{VERDICTS[e['verdict']]}"
    )


def describe(change_id: int, s: Suggestion) -> str:
    where = s["room_code"] or "tüm odalar"
    evidence = ", ".join(
        f"{e['room_code']} {e['metric']}={_cell(e['value'])}" for e in s["evidence"]
    )
    return "\n".join(
        [
            f"Öneri #{change_id}: {s['rule_code']} {s['param']} ({where}) "
            f"{_cell(s['current_value'])} → {_cell(s['proposed_value'])}",
            f"  Gerekçe: {s['rationale']}",
            f"  Kanıt: {evidence}",
            f"  Beklenen etki: {s['expected_effect']}",
        ]
    )


def load_state(state_dir: Path, campus: Campus) -> tuple[dict[str, RuleConfig], list[RuleChange]]:
    rules = {r.code: r for r in campus.rules}
    rules_path, changes_path = state_dir / RULES_FILE, state_dir / CHANGES_FILE
    if rules_path.is_file():
        saved = json.loads(rules_path.read_text(encoding="utf-8"))
        rules = {code: replace(r, **saved.get(code, {})) for code, r in rules.items()}
    changes = []
    if changes_path.is_file():
        changes = [_change(c) for c in json.loads(changes_path.read_text(encoding="utf-8"))]
    return rules, changes


def save_state(state_dir: Path, rules: dict[str, RuleConfig], changes: list[RuleChange]) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    saved = {code: {"version": r.version, "params": dict(r.params)} for code, r in rules.items()}
    _write(state_dir / RULES_FILE, saved)
    _write(state_dir / CHANGES_FILE, [asdict(c) for c in changes])


def _write(path: Path, data: object) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False, default=datetime.isoformat)
    path.write_text(text + "\n", encoding="utf-8")


def _change(raw: dict) -> RuleChange:
    stamps = ("approved_at", "rejected_at", "reverted_at")
    return RuleChange(
        **{k: datetime.fromisoformat(v) if k in stamps and v else v for k, v in raw.items()}
    )
