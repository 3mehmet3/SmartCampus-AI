import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]

PROBE = """
import sys
import smartcore.campus, smartcore.engine, smartcore.menu, smartcore.metrics
import smartcore.occupancy, smartcore.params, smartcore.rule_changes, smartcore.types
banned = ("app", "sqlalchemy", "fastapi", "httpx", "advisor", "simulator")
print(",".join(m for m in sys.modules if m.split(".")[0] in banned))
"""


def test_smartcore_imports_no_db_or_http():
    out = subprocess.run(
        [sys.executable, "-c", PROBE], cwd=BACKEND, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == ""
