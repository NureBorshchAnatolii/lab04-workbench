import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def command(extra: list[str] | None = None) -> list[str]:
    return [sys.executable, "-m", "streamlit", "run", str(ROOT / "streamlit_app.py"), *(extra or [])]


def main() -> None:
    raise SystemExit(subprocess.call(command(sys.argv[1:]), cwd=ROOT))
