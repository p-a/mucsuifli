import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def resource(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def tool(name):
    return ROOT / "bin" / (name + (".exe" if os.name == "nt" else ""))
