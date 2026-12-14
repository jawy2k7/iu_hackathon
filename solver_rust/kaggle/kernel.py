# Kaggle kernel for fabric-nesting benchmarks (generated per shard by tools/kaggle_bench.py; PARAMS is filled in).
# Runs offline from the private dataset bundle: picks a working `nest` binary, finds Node, self-tests the
# checker, then runs bench/run.py for one shard and leaves <tag>.csv (+ optional outputs) in /kaggle/working.
import glob, json, os, shutil, subprocess, sys, tarfile, time

PARAMS = json.loads(r'''__PARAMS__''')
WORK = os.environ.get("KAGGLE_WORK", "/kaggle/working")
INPUT = os.environ.get("KAGGLE_INPUT", "/kaggle/input")
ROOT = os.path.join(WORK, "fn")


def sh(cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def unpack():
    tars = glob.glob(os.path.join(INPUT, "**", "bundle.tar.gz"), recursive=True)
    if tars:
        os.makedirs(ROOT, exist_ok=True)
        with tarfile.open(tars[0]) as t:
            t.extractall(ROOT, filter="data") if sys.version_info >= (3, 12) else t.extractall(ROOT)
        return
    runs = glob.glob(os.path.join(INPUT, "**", "bench", "run.py"), recursive=True)  # Kaggle unpacked it for us
    if not runs:
        sys.exit(f"bundle not found under {INPUT}")
    shutil.copytree(os.path.dirname(os.path.dirname(runs[0])), ROOT, dirs_exist_ok=True)


def pick_nest():
    """glibc build if this image's glibc can run it (same binary as local benches), else the static musl build."""
    probe = os.path.join(ROOT, "data/train/set_000000.json")
    for name in ("bin/nest-gnu", "bin/nest-musl"):
        b = os.path.join(ROOT, name); os.chmod(b, 0o755)
        r = sh([b, "bound", probe])
        if r.returncode == 0:
            return b, name
        print(r.stderr[-300:])
    sys.exit("no runnable nest binary")


def find_node():
    if shutil.which("node"):
        return shutil.which("node")
    r = sh([sys.executable, "-m", "pip", "install", "-q", "nodejs-wheel-binaries==24.11.1"])
    hits = glob.glob(os.path.join(sys.prefix, "**", "nodejs_wheel", "bin", "node"), recursive=True)
    if not hits:
        import site
        for d in site.getsitepackages() + [site.getusersitepackages()]:
            hits += glob.glob(os.path.join(d, "nodejs_wheel", "bin", "node"))
    if not hits:
        sys.exit("node not found and could not be installed (turn on Internet for this notebook): " + r.stderr[-500:])
    os.environ["PATH"] = os.path.dirname(hits[0]) + os.pathsep + os.environ["PATH"]
    return hits[0]


def main():
    t0 = time.time()
    unpack()
    node = find_node()
    nest, kind = pick_nest()
    info = {"nest": kind, "node": sh([node, "--version"]).stdout.strip(), "cpus": os.cpu_count(), "params": PARAMS}
    selftest = sh(["node", "--test", "checker/"], cwd=ROOT)
    info["checker_selftest_rc"] = selftest.returncode
    print(selftest.stdout[-600:])
    if selftest.returncode != 0:
        sys.exit("checker self-test failed; refusing to bench")
    os.environ["NEST_BIN"] = nest
    os.environ["NEST_CHECKER"] = os.path.join(ROOT, "checker/check.mjs")
    p = PARAMS
    # A/B on the same machine: "variants" = [[tag, extra], ...] run one after the other (default: just tag/extra)
    variants = p.get("variants") or [[p["tag"], p.get("extra", "")]]
    rcs = []
    for tag, extra in variants:
        cmd = [sys.executable, "bench/run.py", "--set", p["set"], "--jobs", str(p["jobs"]), "--time", str(p["time"]),
               "--tag", tag, "--shard", p["shard"], "--extra", extra]
        if p.get("limit"): cmd += ["--limit", str(p["limit"])]
        if p.get("save_outputs"): cmd += ["--save-dir", os.path.join(WORK, "outputs", tag)]
        print("+", " ".join(cmd), flush=True)
        rcs.append(subprocess.run(cmd, cwd=ROOT).returncode)
        for f in glob.glob(os.path.join(ROOT, "bench/results", tag + "*.csv")):
            shutil.copy(f, os.path.join(WORK, os.path.basename(f)))
    r = subprocess.CompletedProcess(cmd, max(rcs))
    info["bench_rc"] = r.returncode
    info["wall_s"] = round(time.time() - t0, 1)
    json.dump(info, open(os.path.join(WORK, "run_info.json"), "w"), indent=1)
    shutil.rmtree(ROOT, ignore_errors=True)  # keep /kaggle/working small: only csv, run_info, outputs
    print(json.dumps(info))
    if r.returncode != 0:
        sys.exit(r.returncode)


main()
