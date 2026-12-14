#!/usr/bin/env python3
"""python viewer/gallery.py --solve [--time 30] data/train/set_000902.json ... → viewer/gallery/*.svg + gallery.json
Without --solve, pass pairs input.json:output.json. Then open viewer/index.html (serve the repo root,
e.g. `python -m http.server`, and browse /viewer/)."""
import argparse, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from render import render  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("items", nargs="+"); ap.add_argument("--solve", action="store_true"); ap.add_argument("--time", default="30")
a = ap.parse_args()
os.makedirs(os.path.join(HERE, "gallery"), exist_ok=True)
man_path = os.path.join(HERE, "gallery", "gallery.json")
man = json.load(open(man_path)) if os.path.exists(man_path) else []
for it in a.items:
    if a.solve:
        inp = it; out = tempfile.mktemp(suffix=".json")
        subprocess.run([os.path.join(ROOT, "target/release/nest"), inp, "-o", out, "--time", a.time], check=True, capture_output=True)
    else:
        inp, out = it.split(":")
    chk = json.loads(subprocess.run(["node", os.path.join(ROOT, "checker/check.mjs"), inp, out], capture_output=True, text=True).stdout)
    ub = json.loads(subprocess.run([os.path.join(ROOT, "target/release/nest"), "bound", inp], capture_output=True, text=True).stdout)["n_ub"]
    name = os.path.splitext(os.path.basename(inp))[0]
    svg = render(inp, out, 0.2, f"{name} n={chk['n']}/{ub} valid={chk['valid']}")
    open(os.path.join(HERE, "gallery", name + ".svg"), "w").write(svg)
    man = [m for m in man if m["name"] != name] + [{"name": name, "svg": name + ".svg", "n": chk["n"], "n_ub": ub, "valid": chk["valid"], "util": chk["util"]}]
    print(name, chk["n"], ub, chk["valid"])
json.dump(sorted(man, key=lambda m: m["name"]), open(man_path, "w"), indent=1)
