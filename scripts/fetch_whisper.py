"""Compatibility entry point; verified downloads live in the server package."""
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    sys.argv[1:1] = ["--dir", str(ROOT / "models/whisper/small")]
    runpy.run_path(str(ROOT / "backend/app/tools/fetch_whisper.py"), run_name="__main__")
