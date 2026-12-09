"""Validate catalog completeness without connecting to any target."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
records = catalog["playbooks"]
ids = [record["id"] for record in records]
paths = [record["path"] for record in records]
assert len(ids) == len(set(ids)), "Duplicate ID"
assert len(paths) == len(set(paths)), "Duplicate path"
actual = {str(path.relative_to(root)) for path in (root / "playbooks").rglob("*.yml")}
assert set(paths) == actual, "Catalog and filesystem differ"
for record in records:
    assert record["kind"] in {"diagnose", "maintain"}
    assert record["path"] == f"playbooks/{record['id']}.yml"
    if record["kind"] == "maintain":
        assert record.get("opt_in", "").startswith("sasd_allow_")
print(f"Catalog OK: {len(records)} playbooks")
