"""Compare two headline.json files. Usage: compare_runs.py REFERENCE NEW"""
import json, sys

a, b = (json.load(open(p)) for p in sys.argv[1:3])
gaps = {k: abs(a[k] - b[k]) for k in a if k in b}
missing = set(a) ^ set(b)
worst = max(gaps, key=gaps.get)
print(f"{len(gaps)} numbers compared, {sum(g == 0 for g in gaps.values())} bit-identical, largest gap {gaps[worst]:.3g} ({worst}), keys missing: {len(missing)}")
sys.exit(bool(missing) or gaps[worst] > 1e-6)
