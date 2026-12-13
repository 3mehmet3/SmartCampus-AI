import re
from pathlib import Path

HTML = (Path(__file__).resolve().parents[2] / "app" / "static" / "index.html").read_text(
    encoding="utf-8"
)
SCRIPT = HTML[HTML.index("<script>") : HTML.index("</script>")]


def test_dashboard_reads_backend_through_one_data_layer():
    for path in [
        'istek("/maket")',
        'istek("/rooms")',
        'istek("/decisions?limit=30")',
        'istek("/rule-changes?status=all")',
        'istek("/comparison")',
        'istek("/llm/suggestions", "POST")',
        "istek(`/rule-changes/${id}/${fiil}`, \"POST\")",
        "istek(`/llm/explain/${id}`, \"POST\")",
    ]:
        assert path in SCRIPT, path
    assert SCRIPT.count("fetch(") == 1
    assert 'const API = "/api/v1"' in SCRIPT
    for verb in ["approve", "reject", "revert"]:
        assert f'"{verb}", n)' in SCRIPT


def test_dashboard_polls_and_times_out_as_specified():
    assert "const YOKLAMA_MS = 2000" in SCRIPT
    assert re.search(r"const TELEMETRI_ESIK_S = \d+;", SCRIPT)
    assert "const LLM_ZAMAN_ASIMI_MS = 8000" in SCRIPT
    assert "Math.random" not in SCRIPT


def test_every_forced_state_has_mock_data():
    durumlar = '["normal", "baglanti-yok", "llm-hata", "manuel", "yukleniyor"]'
    assert f"const DURUMLAR = {durumlar}" in SCRIPT
    assert "const MOCK = DURUMLAR.includes(DURUM)" in SCRIPT
    assert "const api = MOCK ? sahteApi(DURUM) : gercekApi" in SCRIPT


def test_dashboard_is_self_contained_and_never_injects_html():
    assert "http" not in HTML
    assert "<script src" not in HTML
    assert "@import" not in HTML
    assert "innerHTML" not in HTML
    assert "insertAdjacentHTML" not in HTML
    for leftover in ["x-dc", "sc-if", "sc-for", "{{", "DCLogic", "support.js", "data-props"]:
        assert leftover not in HTML, leftover
    for area in ["AMFI", "SINIF", "LAB", "KORIDOR"]:
        assert f'data-oda="{area}"' in HTML


def test_only_advisor_requests_write():
    assert SCRIPT.count('"POST"') == 3
    for path in ["/ingest", "/komut"]:
        assert path not in SCRIPT


def test_suggestion_cards_show_measured_effect():
    assert "c.measured_effect" in SCRIPT
    for key in ["energy_wh_estimated", "false_off_count", "vacant_on_minutes"]:
        assert f'"{key}"' in SCRIPT
    for verdict in ["better", "neutral", "worse"]:
        assert f'data-hukum="{verdict}"' in HTML


def test_reduced_motion_is_kept():
    assert "@media (prefers-reduced-motion:reduce)" in HTML
