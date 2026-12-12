import re
from pathlib import Path

HTML = (Path(__file__).resolve().parents[2] / "app" / "static" / "index.html").read_text(
    encoding="utf-8"
)


def test_dashboard_uses_phase3_endpoints():
    for path in [
        "/maket",
        "/rooms",
        "/decisions?limit=20",
        "/rule-changes?status=all",
        "/comparison",
        "/llm/explain/${id}",
        "/llm/suggestions",
        "/rule-changes/${id}/${verb}",
    ]:
        assert path in HTML, path
    for verb in ["approve", "reject", "revert"]:
        assert f'"{verb}")' in HTML
    assert 'const API = "/api/v1"' in HTML
    assert "const REFRESH_MS = 3000" in HTML


def test_dashboard_is_self_contained_and_never_injects_html():
    assert not re.search(r"""(src|href)=["']?https?:""", HTML)
    assert "innerHTML" not in HTML
    assert "insertAdjacentHTML" not in HTML
    for area in ["AMFI", "SINIF", "LAB", "KORIDOR"]:
        assert area in HTML
