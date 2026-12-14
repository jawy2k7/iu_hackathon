#!/usr/bin/env python3
"""Run benchmarks / teacher runs on Kaggle instead of GitHub Actions (no Actions quota needed).

Needs: `pip install kaggle`, env KAGGLE_USERNAME, and a Kaggle API token (KAGGLE_API_TOKEN, or KAGGLE_KEY, or
~/.kaggle/kaggle.json). Code never leaves Kaggle as public: the bundle is a PRIVATE dataset, kernels are PRIVATE.

  python3 tools/kaggle_bench.py bundle                       # build nest (glibc + static musl), upload/refresh dataset
  python3 tools/kaggle_bench.py launch --set synth --time 600 --limit 10 --shards 5 --tag teacher-synth
  python3 tools/kaggle_bench.py status --tag teacher-synth --shards 5
  python3 tools/kaggle_bench.py collect --tag teacher-synth --shards 5 [--wait] [-o ai/data/teacher_synth.csv]

`launch` = `bench/run.py --set S --time T --shard i/K --limit L --jobs J` on K private CPU kernels (4 cores, 12 h cap).
`collect` downloads each kernel's <tag>.shard*.csv + run_info.json and merges into bench/results/<tag>.csv (or -o).
`--dry-run` writes every file to /tmp/kaggle_bench/ without calling Kaggle (used by the tests).
"""
import argparse, csv, glob, json, os, re, shutil, subprocess, sys, tarfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE = os.environ.get("KAGGLE_BENCH_STAGE", "/tmp/kaggle_bench")
DATASET_SLUG = "fabric-nesting-bundle"
KAGGLE_CPU_CAP_S = 12 * 3600
# files shipped to Kaggle (no .git, no target/, no secrets): what bench/run.py + the checker need
BUNDLE_PATHS = ["bench/run.py", "bench/smoke.txt", "bench/synth50.txt", "bench/val200.txt", "bench/concave130.txt", "bench/many.txt", "bench/star50.txt", "bench/ltu50.txt", "checker", "data/train", "data/synth"]
FIELDS = ["file", "n", "n_ub", "valid", "time_s", "strategy", "t_best"]


def user():
    u = os.environ.get("KAGGLE_USERNAME")
    if not u and os.path.exists(os.path.expanduser("~/.kaggle/kaggle.json")):
        u = json.load(open(os.path.expanduser("~/.kaggle/kaggle.json"))).get("username")
    if not u:
        sys.exit("set KAGGLE_USERNAME (your Kaggle user name)")
    return u


def kaggle(*args, dry=False, check=True):
    cmd = ["kaggle", *args]
    print("+", " ".join(cmd), flush=True)
    if dry:
        return ""
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"kaggle failed ({r.returncode}): {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def kernel_slug(tag, i):
    return slug(f"fn {tag} s{i}")[:50]


def build_binaries():
    out = {}
    for target, name in ((None, "nest-gnu"), ("x86_64-unknown-linux-musl", "nest-musl")):
        cmd = ["cargo", "build", "--release"] + (["--target", target] if target else [])
        subprocess.run(cmd, cwd=ROOT, check=True)
        out[name] = os.path.join(ROOT, "target", *( [target] if target else []), "release", "nest")
    return out


def cmd_bundle(a):
    d = os.path.join(STAGE, "dataset")
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    bins = {} if a.no_build else build_binaries()
    tar_path = os.path.join(d, "bundle.tar.gz")
    with tarfile.open(tar_path, "w:gz") as t:
        for p in BUNDLE_PATHS:
            t.add(os.path.join(ROOT, p), arcname=p, filter=lambda ti: None if ("/node_modules" in ti.name or "__pycache__" in ti.name) else ti)
        for name, path in bins.items():
            t.add(path, arcname=f"bin/{name}")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        meta = os.path.join(STAGE, "BUNDLE_COMMIT"); open(meta, "w").write(sha + "\n")
        t.add(meta, arcname="BUNDLE_COMMIT")
    md = {"title": DATASET_SLUG, "id": f"{user()}/{DATASET_SLUG}", "licenses": [{"name": "other"}]}
    json.dump(md, open(os.path.join(d, "dataset-metadata.json"), "w"), indent=1)
    print(f"bundle {os.path.getsize(tar_path) / 1e6:.1f} MB at commit {sha[:8]}")
    exists = False
    if not a.dry_run:
        exists = subprocess.run(["kaggle", "datasets", "status", md["id"]], capture_output=True, text=True).returncode == 0
    if exists:
        kaggle("datasets", "version", "-p", d, "-m", f"commit {sha[:8]}", dry=a.dry_run)
    else:
        kaggle("datasets", "create", "-p", d, dry=a.dry_run)  # private unless --public is passed


def shard_files(a):
    import importlib.util
    spec = importlib.util.spec_from_file_location("benchrun", os.path.join(ROOT, "bench/run.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.files_for(a.set)


def push_failed(out):
    """`kaggle kernels push` exits 0 even when Kaggle refuses the run (e.g. concurrent session cap)."""
    return bool(re.search(r"push error|error:|maximum .*session", out or "", re.I)) and "successfully pushed" not in (out or "")


def cmd_launch(a):
    files = shard_files(a)
    tpl = open(os.path.join(ROOT, "kaggle/kernel.py")).read()
    only = {int(x) for x in a.only.split(",")} if a.only else set(range(a.shards))
    failed = []
    for i in range(a.shards):
        if i not in only:
            continue
        n = len(files[i::a.shards])
        if a.limit: n = min(n, a.limit)
        est = n * a.time * 1.12 / a.jobs * (len(json.loads(a.variants)) if a.variants else 1) + 600
        if est > KAGGLE_CPU_CAP_S * 0.92:
            sys.exit(f"shard {i}: ~{est / 3600:.1f} h > Kaggle 12 h cap; use more --shards or a --limit")
        params = {"set": a.set, "time": a.time, "jobs": a.jobs, "tag": a.tag, "shard": f"{i}/{a.shards}",
                  "limit": a.limit, "extra": a.extra, "save_outputs": a.save_outputs,
                  "variants": json.loads(a.variants) if a.variants else None}
        kd = os.path.join(STAGE, "kernels", kernel_slug(a.tag, i))
        shutil.rmtree(kd, ignore_errors=True); os.makedirs(kd)
        open(os.path.join(kd, "kernel.py"), "w").write(tpl.replace("__PARAMS__", json.dumps(params)))
        md = {"id": f"{user()}/{kernel_slug(a.tag, i)}", "title": kernel_slug(a.tag, i), "code_file": "kernel.py",
              "language": "python", "kernel_type": "script", "is_private": True, "enable_gpu": False,
              "enable_tpu": False, "enable_internet": True, "dataset_sources": [f"{user()}/{DATASET_SLUG}"],
              "competition_sources": [], "kernel_sources": []}
        if a.accelerator:  # many-core host on the GPU/TPU weekly quota, outside the 1-session CPU cap if Kaggle allows
            md["machine_shape"] = a.accelerator
            md["enable_tpu" if a.accelerator.lower().startswith("tpu") else "enable_gpu"] = True
        json.dump(md, open(os.path.join(kd, "kernel-metadata.json"), "w"), indent=1)
        print(f"shard {i}: {n} files, ~{est / 3600:.1f} h")
        out = kaggle("kernels", "push", "-p", kd, *(["--accelerator", a.accelerator] if a.accelerator else []), dry=a.dry_run)
        print(out.strip())
        if push_failed(out):
            failed.append(i)
    if failed:
        sys.exit(f"Kaggle refused shards {failed}; relaunch them later with --only (account may allow 1 batch session at a time)")


def status_of(ref, dry):
    out = kaggle("kernels", "status", ref, dry=dry, check=False)
    m = re.search(r'status "?(?:KernelWorkerStatus\.)?(\w+)', out or "", re.I)
    return (m.group(1).lower() if m else (out or "unknown").strip()[-80:])


def cmd_status(a):
    st = {}
    for i in range(a.shards):
        ref = f"{user()}/{kernel_slug(a.tag, i)}"
        st[i] = status_of(ref, a.dry_run)
        print(f"shard {i}: {st[i]}")
    return st


def merge(csvs, dest):
    best = {}
    for f in csvs:
        for r in csv.DictReader(open(f)):
            key = (r["valid"] == "True", int(r["n"]))
            if r["file"] not in best or key > (best[r["file"]]["valid"] == "True", int(best[r["file"]]["n"])):
                best[r["file"]] = r
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    with open(dest, "w", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS); w.writeheader()
        for k in sorted(best): w.writerow({c: best[k].get(c, "") for c in FIELDS})
    rows = list(best.values())
    s = {"files": len(rows), "valid": sum(r["valid"] == "True" for r in rows), "sum_n": sum(int(r["n"]) for r in rows),
         "sum_n_ub": sum(int(r["n_ub"]) for r in rows), "max_time": max((float(r["time_s"]) for r in rows), default=0)}
    print(json.dumps(s), "->", dest)
    return s


def cmd_collect(a):
    while True:
        st = cmd_status(a)
        if not a.wait or a.dry_run or all(v.replace("_", "") in ("complete", "error", "cancelacknowledged") for v in st.values()):
            break
        time.sleep(300)
    csvs = []
    for i in range(a.shards):
        od = os.path.join(STAGE, "out", a.tag, f"s{i}")
        os.makedirs(od, exist_ok=True)
        if st[i] == "complete" or a.dry_run:
            kaggle("kernels", "output", f"{user()}/{kernel_slug(a.tag, i)}", "-p", od, dry=a.dry_run, check=False)
        found = glob.glob(os.path.join(od, f"{a.tag}*.csv"))
        if not found:
            print(f"shard {i}: no csv ({st[i]})")
        csvs += found
        info = os.path.join(od, "run_info.json")
        if os.path.exists(info):
            print(f"shard {i}:", open(info).read().replace("\n", " ")[:300])
    if not csvs:
        sys.exit("nothing to merge yet")
    return merge(csvs, a.out or os.path.join(ROOT, "bench/results", f"{a.tag}.csv"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bundle"); b.add_argument("--no-build", action="store_true")
    for name in ("launch", "status", "collect"):
        p = sub.add_parser(name)
        p.add_argument("--tag", required=True); p.add_argument("--shards", type=int, default=5)
        if name == "launch":
            p.add_argument("--set", default="smoke"); p.add_argument("--time", type=float, default=100)
            p.add_argument("--jobs", type=int, default=2); p.add_argument("--limit", type=int, default=0)
            p.add_argument("--extra", default="--threads 2"); p.add_argument("--save-outputs", action="store_true")
            p.add_argument("--variants", default="", help='JSON [[tag, extra], ...]: A/B runs on the same machine, one after the other')
            p.add_argument("--accelerator", default="", help="e.g. TpuV5E8 or NvidiaTeslaT4 (uses GPU/TPU quota)")
            p.add_argument("--only", default="", help="comma list of shard indices to push (default: all)")
        if name == "collect":
            p.add_argument("--wait", action="store_true"); p.add_argument("-o", "--out", default="")
    for p in [b] + [sub.choices[n] for n in ("launch", "status", "collect")]:
        p.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    {"bundle": cmd_bundle, "launch": cmd_launch, "status": cmd_status, "collect": cmd_collect}[a.cmd](a)


if __name__ == "__main__":
    main()
