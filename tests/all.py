"""Runs all tests, two files at a time."""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLOW = ["test_studio", "test_agent"]


def run(name):
    return subprocess.run([sys.executable, "-m", "unittest", "-v", name], cwd=HERE, capture_output=True, text=True)


names = sorted((p.stem for p in HERE.glob("test_*.py")), key=lambda n: (n not in SLOW, n))
with ThreadPoolExecutor(2) as pool:
    done = list(pool.map(run, names))
for d in done:
    print(d.stderr if d.returncode else "".join(x + "\n" for x in d.stderr.splitlines() if x.endswith("ok")), end="")
total = sum(int(n) for d in done for n in re.findall(r"Ran (\d+) test", d.stderr))
failed = [n for n, d in zip(names, done) if d.returncode]
print(f"\n{total} tests,", f"SOME FAILED: {', '.join(failed)}" if failed else "all passed")
sys.exit(any(d.returncode for d in done))
