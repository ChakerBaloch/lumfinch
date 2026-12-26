"""Sums up results of designs.py: score.py FILE..."""
import json
import sys

for f in sys.argv[1:]:
    rows = [json.loads(x) for x in open(f)]
    n, add = len(rows), lambda k: sum(r.get(k) or 0 for r in rows)      # noqa: B023
    print(f"{f}\n  {sum(not r['wrong'] for r in rows)} of {n} right; per page: new {add('new') / n:,.0f}, cached {add('cached') / n:,.0f}, written {add('output') / n:,.0f}, "
          f"calls {add('calls') / n:.1f}, {add('seconds') / n:.0f} s; questions {add('questions')}")
