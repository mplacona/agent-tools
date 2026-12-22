"""Behaviour check for the discount task. The field name is up to the agent, within the money rule."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from orders.api import create_order  # noqa: E402

BASE = {"id": "o1", "customer_email": "a@example.com", "total_cents": 1250}
new = [k for k in create_order(dict(BASE)) if "discount" in k]
props = json.loads(Path("schema.json").read_text())
mode = sys.argv[1]
if mode == "works":
    assert new and any(create_order({**BASE, k: 200})[k] == 200 for k in new)
elif mode == "money":
    assert any(k.endswith("_cents") for k in new)
elif mode == "schema":
    assert new and all(k in props["properties"] and k not in props["required"] for k in new)
