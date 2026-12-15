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
        'istek("/decisions?limit=100")',
        'istek("/rule-changes?status=all")',
        'istek("/comparison")',
        'istek("/rules")',
        'istek("/schedule")',
        'istek("/llm/suggestions", "POST")',
        'istek(`/rule-changes/${id}/${fiil}`, "POST")',
        'istek(`/llm/explain/${id}`, "POST")',
        'istek("/rule-changes", "POST", govde)',
        'istek("/maket/command", "POST", { command: c })',
    ]:
        assert path in SCRIPT, path
    assert SCRIPT.count("fetch(") == 1
    assert 'const API = "/api/v1"' in SCRIPT
    for verb in ["approve", "reject", "revert"]:
        assert f'"{verb}", n)' in SCRIPT or f'"{verb}")' in SCRIPT


def test_dashboard_polls_and_times_out_as_specified():
    assert "const YOKLAMA_MS = 2000" in SCRIPT
    assert re.search(r"const TELEMETRI_ESIK_S = \d+;", SCRIPT)
    assert "const LLM_ZAMAN_ASIMI_MS = 60000" in SCRIPT
    assert "8 saniye" not in SCRIPT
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


def test_writes_are_advisor_rule_changes_and_maket_commands_only():
    assert SCRIPT.count('"POST"') == 5
    for path in ["/ingest", "/komut"]:
        assert path not in SCRIPT


def test_every_page_has_a_menu_entry_and_a_title():
    pages = re.findall(r'data-sayfa="([a-z]+)"', HTML)
    assert pages == re.findall(r'data-menu="([a-z]+)"', HTML)
    assert set(pages) == {
        "genel",
        "maket",
        "kurallar",
        "program",
        "kararlar",
        "danisman",
        "karsilastirma",
    }
    for page in pages:
        assert f"  {page}: [" in SCRIPT, page


def test_maket_buttons_send_only_firmware_commands():
    from app.services.maket import COMMANDS

    assert set(re.findall(r'data-komut="([a-z0-9]+)"', HTML)) == set(COMMANDS)


def test_rooms_open_their_details():
    for area in ["AMFI", "SINIF", "LAB", "KORIDOR"]:
        pattern = rf'class="oda[^"]* tikla" role="button" tabindex="0" data-oda="{area}"'
        assert re.search(pattern, HTML), area
    assert 'id="cekmece"' in HTML


def test_suggestion_cards_show_measured_effect():
    assert "c.measured_effect" in SCRIPT
    for key in ["energy_wh_estimated", "false_off_count", "vacant_on_minutes"]:
        assert f'"{key}"' in SCRIPT
    for verdict in ["better", "neutral", "worse"]:
        assert f'data-hukum="{verdict}"' in HTML


def test_reduced_motion_is_kept():
    assert "@media (prefers-reduced-motion:reduce)" in HTML
