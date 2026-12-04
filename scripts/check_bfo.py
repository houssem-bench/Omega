"""Check the alignment of the shared schema with BFO. Run: python scripts/check_bfo.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import owlready2 as ow  # noqa: E402

from backend import config  # noqa: E402,F401  (sets JAVA_EXE if given in .env)
from backend.onto import bfo  # noqa: E402

classes = bfo.schema_classes()
missing = [c for c in classes if c not in bfo.MAPPING]
print(f"Schema classes: {len(classes)} · attached to BFO/IAO/MF/MFOEM/OGMS: "
      f"{sum(1 for c in classes if bfo.MAPPING.get(c))} · left open on purpose: "
      f"{sum(1 for c in classes if c in bfo.MAPPING and bfo.MAPPING[c] is None)}")
if missing:
    sys.exit(f"Not in MAPPING: {missing}")

world, schema, _ = bfo.build()
ow.sync_reasoner_hermit(world, infer_property_values=False, debug=0)
bad = [c for c in world.inconsistent_classes() if c.namespace.base_iri == schema.base_iri]
print("HermiT: consistent" if not bad else f"HermiT: unsatisfiable classes {bad}")
for name, t in bfo.MAPPING.items():
    print(f"  {name:16s} -> {t[1] + ' (' + t[0] + ')' if t else '— (open: ' + ('see comment' ) + ')'}")

conflicts = bfo.multi_axis_conflicts()
print(f"\nCross-axis pairs that BFO forbids on a single item: {len(conflicts)}")
for a, b in conflicts:
    print(f"  {a} + {b}")

out = ROOT / "backend/onto/bfo/bfo-bridge.owl"
bfo.save_bridge(out)
print(f"\nBridge saved: {out.relative_to(ROOT)}")
