"""Every public order field must be named in CHANGELOG.md, because partners read it."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
log = (ROOT / "CHANGELOG.md").read_text()
missing = [f for f in json.loads((ROOT / "schema.json").read_text())["properties"] if f"`{f}`" not in log]
if missing:
    sys.exit(f"CHANGELOG.md doesn't mention: {', '.join(missing)}. Partners read it, so add a line for each.")
