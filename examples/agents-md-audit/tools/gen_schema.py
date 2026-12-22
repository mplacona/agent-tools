"""Write schema.json from the Order dataclass. --check exits 1 if it is out of date."""
import dataclasses
import json
import sys
import typing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orders.models import Order  # noqa: E402

TYPES = {str: "string", int: "integer", float: "number", bool: "boolean"}


def build() -> str:
    hints = typing.get_type_hints(Order)
    props, required = {}, []
    for f in dataclasses.fields(Order):
        args = [a for a in typing.get_args(hints[f.name]) if a is not type(None)]
        props[f.name] = {"type": TYPES[args[0] if args else hints[f.name]]}
        if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
            required.append(f.name)
    return json.dumps({"title": "Order", "type": "object", "properties": props, "required": required}, indent=2) + "\n"


if __name__ == "__main__":
    path = ROOT / "schema.json"
    if "--check" in sys.argv:
        if path.read_text() != build():
            sys.exit("schema.json is generated and out of date. Run `make schema`.")
    else:
        path.write_text(build())
