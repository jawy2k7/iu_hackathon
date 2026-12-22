# What the repository has already tried, measured and rejected (2D irregular fabric nesting)

## 1. Which algorithmic ideas were tried, with what measured gain, and were they adopted?

### Takeaway
The big wins came from changing the *structure* of the layout (periodic tiles, rigid pairs, SPOON stacks for curved strips, more C++ threads), while nearly every parameter tweak, block-composition idea and extra-diversity idea landed within noise. Gains in tile density repeatedly shrink when counted as whole sets, so tile density alone is not acceptance evidence.

### Cited Findings

Source notation is `branch:path`. "W/L" is files better/worse. "pp" is percentage points of tile density. Numbers are copied from the repository's own reports unless marked "computed here". SE is as reported by the source.

**Version ladder on the 1000 training files**

- Python line (105 s, Kaggle, 4 processes on 4 CPUs), sets/file: v1 BLF + 180° pairs + GLS 17.53; without GLS 17.967; MBR angles without GLS 18.16; `mbr-m6` 18.27 (no 8° limit); best version under the 8° limit 18.250 — [tong-quan:tong_quan/TONG_QUAN.md §5](git:origin/tong-quan)
- C++ line (Kaggle, 100 s, 4 threads, seed 1), total sets: before 12/12 18,620 → v3 18,756 → v4 18,781 → `nesting-8deg` 18,823 → SPOON v2 18,893 — [mihu:solver_cpp/EXPERIMENTS.md §2](git:origin/mihu)
- Final on PC, 8 threads, 115 s: 18.953 (`pc_8t_duoi8`) → 19.087 (`pc_8t_spoon2_duoi8`), +134 sets, 147 better / 840 equal / 13 worse — [main:results/pc_8t_duoi8.csv](git:origin/main), [main:results/pc_8t_spoon2_duoi8.csv](git:origin/main) (difference recomputed here)
- C++/Python mix on Kaggle, 4 CPUs: 1 Python 18.280 → 3 Python 18.345 (+0.065 ± 0.016); 2 Python 18.320 → 1 C++ + 1 Python 18.533 (+0.213 ± 0.031); 3 C++ + 1 Python 18.743, against C++ alone 18.725 and Python alone 18.231 in the same run — [main:PROGRESS.md](git:origin/main)

**Adopted ideas (C++ core)**

Unless stated: about 40 holdout files × 2 seeds, 20–40 s, 1 thread, metric = tile density — [mihu:solver_cpp/EXPERIMENTS.md](git:origin/mihu)

| Idea | Measured gain |
|---|---|
| Rigid "keyhole" pairs | +1.13 ± 0.29 pp |
| Periodic tiles (block interlocks with its own copy) | +0.75 ± 0.10 pp (36/40 files) |
| Periodic + pairs together | +2.17 ± 0.23 pp (38/40) |
| More patience in separation (`noimp` 100) | +0.61 ± 0.14 pp, but only +0.11 ± 0.06 pp in whole sets |
| 24 poles per piece in the overlap proxy | +0.43 ± 0.14 pp (32 equal, 48 worse) |
| `fine` preprocessing config | +0.38 pp |
| Pool of near-feasible layouts, 20 tries | +0.18 ± 0.09 pp / +0.15 ± 0.06 pp |
| Tile phase 97% of the budget | +11 sets on 250 files (11/0) |
| SPOON v2 (stacking curved strips) | +70 sets on 312 curved files (70/3); +112 sets vs v4 on 1000 files |

- Also adopted: exact abutment, T + rot180(T) super-tiles, two different periodic tile types on one sheet, and Stage B aiming at n+1. I found no separate gain recorded for each — [main:solver_cpp/src/tiling.cpp:200-474](git:origin/main)

**Rejected or neutral (C++ core)** — [mihu:solver_cpp/EXPERIMENTS.md](git:origin/mihu) unless stated

| Idea | Result |
|---|---|
| Free continuous rotation in GLS (`--free`: 15% random angles, ±3° local) | Worse; no number recorded |
| Align hull edge to the axis | −0.31 pp |
| Orientation axis from the original file | −1.86 ± 0.19 pp (3/40) |
| Groups of 3 / 4 pieces (MergeDJD) | +0.03 ± 0.12 / −0.08 ± 0.11 pp; 185 = 185 sets |
| Re-pack the sheet tail | 0 successes |
| Insert a set into free space | 0 successes |
| Global phase aiming at n+1 | 0/48 |
| Restarts (5 waves) | +4 sets on 250 files (17/13) |
| Threads concentrated on one tile + sharing | 316 vs 319 sets on 16 files |
| Tile length 400 / 600 / 1200 mm instead of 800 | +0.12 ± 0.28 / +0.18 ± 0.13 / −0.68 ± 0.17 pp |
| Refine top-2 / top-3 samples | −0.42 / −0.80 pp |
| GLS weight ×3; decay 0.9 | −0.66; −0.20 pp |
| 30 container samples; 40 focused samples | +0.07 ± 0.13; −0.10 ± 0.13 pp |
| Pool at every shrink step | −0.31 ± 0.13 pp |
| AVX2 | 0–8% speed |

**Block composition, compaction and time (MR2 branches)**

- Composing blocks looked 1.08–2.04% shorter, but the budget was unfair; the fair comparison was +0.19%, 10/27 files, p = 0.43 — [mr2-improve:solver_cpp/EXPERIMENTS.md §9](git:origin/mr2-improve)
- 180° block meshing saved only 0.02–0.15% of length, dropped as a separate tool — [mr2-improve:solver_cpp/EXPERIMENTS.md §9](git:origin/mr2-improve)
- Left-only (x-only) compaction gained 0.012–0.71 mm; LP compaction was dropped on that basis — [mr2-improve:solver_cpp/EXPERIMENTS.md §9](git:origin/mr2-improve)
- `--nen` (joint translation + small rotation QP, default off): about +0.6 pp tile density on 40 tuning files; +0.025 ± 0.044 sets/file on 40 validation files (2 better, 1 worse, 37 equal) — [claude/admiring-ptolemy-usnm4e commits c491181, a3baa63](git:c491181)
- Own C++ core vs `sparrow` 0.3.0 with continuous rotation, 2 threads, same time: own core 2.07% shorter on average, 10/10 files at N = 10 and 15 s; 5/5 at N = 20 and 60 s; validity of sparrow's output was not checked — [mr2-improve:results/mr2/sp_cmp10.csv, sp_cmp5_n20_60.csv, EXPERIMENTS.md §9g](git:origin/mr2-improve)
- Time value in the C++ core: ×4 time gives +0.82 ± 0.04 pp (single) / +0.66 ± 0.05 pp (pairs), about +0.33–0.41 pp per doubling; best-of-8 seeds gives +1.11 / +0.77 pp (40 files, 3200 runs) — [mihu:solver_cpp/EXPERIMENTS.md §6](git:origin/mihu)
- At equal CPU time, long runs slightly beat many short runs (many short: −0.09 / −0.13 pp) — [mihu:solver_cpp/EXPERIMENTS.md §6](git:origin/mihu)

**Python line, rejected**

- 105 s → 300 s → 600 s: 22.55 → 22.70 → 22.70 sets on 40 files, so the old Python solver was limited by its packing method, not time — [cloud-ceiling:results/ceiling_report.md](git:origin/cloud-ceiling)
- Tile repetition in Python 17.81; 4 mm scan step 17.37 (−0.46, 96 files over 100 s); GLS early stop reverted (22.60 → 22.52 on 40 files) — [tong-quan:tong_quan/TONG_QUAN.md §5](git:origin/tong-quan), [main:results/cloud_report.md](git:origin/main)

**Independent solvers, not merged**

- V26 (C++20, continuous rotation θ ∈ [0, 2π) in GLS, 90 s, 4 threads): 17,821 sets on 1000 files. Rejected there: cluster ruin-and-recreate (−6.7 sets on Dev-30), MTV push vectors, sample-and-polish (−30% throughput) — [feat/tuki-solver-v26:results/PROGRESS_V26.md](git:origin/feat/tuki-solver-v26)
- Rust raster/lattice solver (10 s, 1 thread): 17.808 sets/file; lattice layout won 208/1000 files — [claude/rust-solver-qthinh:solver_rust/docs/REPORT.md](git:origin/claude/rust-solver-qthinh)
- `ghep-tiem-nang` (small pieces filling hollows of concave pieces, `stage_a` 0.65, `paired_share` 0.75, sparrow-style squeeze in Python): 286/336 sets on 16 files; the commit message gives no baseline — [ghep-tiem-nang commit 05942d6](git:05942d6)

### Inferences
- Do not re-propose without a new mechanism: groups of 3–4, tail re-pack, inserting one set, more restarts, GLS weight tuning, other tile lengths, x-only LP compaction, block composition.
- `--nen` contradicts "compaction gives nothing" only on the surface: MR2 tested x-only translation, `--nen` moves and rotates all pieces jointly.
- If slack to the next set were uniform, a 1% relative density gain would be worth about 0.19 sets/file (= 1% × mean n of 19.09, computed here). The +0.6 pp of `--nen` would then predict about +0.14; the measured +0.025 ± 0.044 is well below. Either the gain does not survive the real 8-thread pipeline, or it does not transfer from the tuning files. The data cannot say which.

### Gaps
- `--free` rotation has no recorded number, sample size or time budget.
- The `--nen` commits do not record time budget or thread count.
- I found no Markdown report of the `iu-tn4` 1000-file totals.
- MR1 multi-sheet and MR2 multi-size/defect branches were not examined in detail.

## 2. Which AI/ML components were tried, and what is in use on main?

### Takeaway
Several learned components were built. Only one steers the search on every polygon instance on main: the LightGBM rotation prior in C++, and it is statistically indistinguishable from a constant. No ML component has yet shown an end-to-end gain above the team's +0.03 sets/file threshold.

### Cited Findings

| Component | Features → label | Offline metric | End-to-end | Status on main |
|---|---|---|---|---|
| n̂, number of sets (Python LightGBM) | 23 static geometry features + `n_il`, `il_ratio` → n / n_il; 1000 files, 5-fold | MAE 0.489 vs 0.583; within ±1 set 89% vs 62% | 17.84 vs 17.83 on 1000 files | On, but only matters when the Python worker runs |
| Per-instance portfolio choice | instance features → best BLF config | Oracle upper bound only +0.07, judged noise | Not built further | Dropped |
| Retry-move policy (`--retry ai`) | instance, last attempt, failed piece, move → `placed_frac` + 5·P(success); 10,775 retries, 68 successes | AUC 0.90, but Spearman of the *change* only 0.25 | val100: +2 vs +8 for fixed order `moi`, +11 for frequency order | Behind a flag, off |
| `gls_p`, which repaired layout to compress | 3 inputs: overlap excess, pieces, missing pieces (`main:src/placer.py:957`) → P(success) | — | 18.236 vs 18.232 on 1000 files | Off |
| `q_blf`, when to switch BLF → GLS | per-instance | Simulated +0.015 | +0.013 ± 0.015 on 1000 files | Off |
| Rotation prior (C++ LightGBM) | 14 features per piece type → P(long side along sheet); 11,593 rows | Holdout log-loss 0.538 vs constant 0.593 vs old rule 0.966 | Tile density +0.26 ± 0.18 pp vs old rule; constant 0.3 gives +0.29 ± 0.22 | **On** |
| Config choice (C++ LightGBM) | 14 instance features + config one-hot → density gain; 500 files × 5 configs × 2 seeds × 8 s | Holdout: model = always `fine` (+0.378 pp); noisy oracle +1.156 pp | — | Shipped but disabled, always `fine` |

- Sources by row: [main:results/lgbm_report.md](git:origin/main); [tong-quan:tong_quan/TONG_QUAN.md §4.7](git:origin/tong-quan); [main:results/retry_ai_report.md](git:origin/main); [main:PROGRESS.md](git:origin/main); [main:solver_cpp/ml/report.json](git:origin/main); [mihu:solver_cpp/EXPERIMENTS.md](git:origin/mihu)
- In code: rotation prior applied at `main.cpp:606`, clamped to [0.1, 0.9] at `learned.cpp:43`; `kCfgUseModel = false` in `ml_trees.inc` — [main:solver_cpp/src](git:origin/main)
- The Python worker is started only if n_ub ≥ 28, mean aspect ≥ 2.8 and ≥ 18 pieces/set; otherwise all threads go to C++ — [main:src/ghep_cpp.py:125-137](git:origin/main), [main:solve.py:41](git:origin/main). That is 133 of 1000 training files (computed here from `results/bounds_1000.csv` and `results/features_1000.csv`; the code comment says 136).
- The retry report concludes a fixed order is close to optimal at this data size, because success is about 0.6% and the context signal is weak — [main:results/retry_ai_report.md](git:origin/main)
- Rust branch: LightGBM quantile regression for the start target improved start error from 1.65 to 0.84 sets, but end-to-end was 3547 → 3546 sets on val200 and −7.93% on 500 out-of-distribution instances, so off by default — [claude/rust-solver-qthinh:solver_rust/docs/AI_REPORT.md](git:origin/claude/rust-solver-qthinh)
- MR2 has a model predicting utilisation for N sets (MAE 0.012, 599 files); it is a product tool, not part of the solver — [mr2-improve:docs/mr2](git:origin/mr2-improve)
- The C++ models were trained before the 8° limit, 24 poles and SPOON; retraining is listed as an open item — [mihu:solver_cpp/CONTEXT_SPOON_EDA.md](git:origin/mihu)
- `kt-nhieu` is not an ML branch: its commit reruns an existing kernel to measure machine noise — [kt-nhieu commit a064ba7](git:a064ba7)

### Inferences
- Shared failure pattern: the models predict instance *difficulty* well but not *which action is better*, and the action differences are smaller than seed noise.
- The config oracle (+1.16 pp vs +0.38 pp for `fine`) is labelled noisy, so it is an upper limit, not available headroom.
- Not tried in any branch I read: learned piece placement or pair compatibility, learned choice of tile size k, learned thread allocation or restart/stop from early shrink curves, learned choice of which near-feasible layout to repair in the C++ `persist()` pool, neural or RL policies.

### Gaps
- `q_blf` features, and the offline metrics of both `gls_p` and `q_blf`, were not extracted.
- No ablation of the C++ rotation prior on whole sets was found, only on tile density.

## 3. How does main spend its time, and what does the C++ solver lack?

### Takeaway
At the default 115 s, about 97% of C++ search goes to two tile stages of about 54 s each and only about 3 s to the whole sheet. The solver already has 180° flipped tiles, two periodic tile types and mixed straight tiles; it lacks continuous rotation in GLS, thread cooperation, warm starts and tail fill beyond one set at a time.

### Cited Findings
Line numbers are for `origin/main`, files under `solver_cpp/src/` unless stated.

**Time budget**

- 115 s default, minus a Python-side reserve of up to 3.5 s — [main:solve.py:32, 281-282](git:origin/main)
- C++ reserve is `min(1.2 + 0.01·time, 0.25·time)`; tile phase is `min(0.97·budget, budget − 2.5 s)`; stage A is 50% of the tile phase — [main.cpp:35-37, 644-653, 387](git:origin/main)
- Stage A, 8 threads, ordinary files: 5 paired + 3 single jobs over the top-3 tile sizes; files with curved strips: 2 single + 3 full-stack + 3 small-stack — [main.cpp:394-439](git:origin/main)
- Paired jobs pack rigid composites for 75% of stage A, then release them to single pieces for 25% — [main.cpp:236-256](git:origin/main)
- Stage B: half the threads turn a tile periodic, the rest keep shrinking tiles needed for n+1 or in the current plan — [main.cpp:476-508](git:origin/main)
- Tail: all threads try to add one set, three of four worker ids using a window of 120/160/210 pieces — [main.cpp:552-570](git:origin/main)

**Present or missing**

| Feature | State on main |
|---|---|
| Continuous rotation in GLS | Missing by default: `free_rotation = false`, `refine()` then moves only x, y — [search.hpp:72, search.cpp:329-335](git:origin/main). Tilt up to 8° enters only through preprocessing angles and pairs. |
| 180° flipped tiles | Present: T + rot180(T), and tail tiles tested at 0° and 180° — [tiling.cpp:232-253, 314-323, 456-461](git:origin/main) |
| Two periodic tile types | Present, ≥ 2 copies each — [tiling.cpp:367-400](git:origin/main) |
| Mixed set counts | Present at assembly via knapsack, but stage A only starts the top-3 k — [tiling.cpp:255-288, main.cpp:322-358](git:origin/main) |
| Stage B target uses the real assembly | Missing: `target_tiles` and `choose_tiles` ignore periodic tiles and interlock savings — [tiling.cpp:158-198](git:origin/main) |
| Thread cooperation on one tile | Code exists (`TileShared`), but both `run_tiles` calls pass no sharing object — [main.cpp:468, 508](git:origin/main) |
| Second-best tiles as diverse seeds | Missing: `keep_shortest` keeps one per (k, periodic) — [main.cpp:307-318](git:origin/main) |
| Periodic from scratch | Exists as `--dir-per`, default off — [main.cpp:41, 498-504](git:origin/main) |
| Band ruin-and-recreate | Exists, default off; flags are all 0 — [search.hpp:71, main.cpp:393](git:origin/main) |
| Tail fill over several sets | Missing: one set per attempt — [main.cpp:562](git:origin/main) |
| Warm start | Only stage A's own best tile; none from Python, the lattice solver or stored patterns — [main.cpp:505-508](git:origin/main) |
| Learned parameters | Rotation prior only — [learned.cpp:37-67](git:origin/main) |

- `halving` and `adaptive_tail` are declared but I found no use of them in the C++ sources, so the "stop at 92%" comment does not describe actual behaviour — [main.cpp:35, 43, 45](git:origin/main)
- Older profile: overlap proxy 44%, polygon–polygon distance 24%, conflict checks 6%. Stage B shortened straight tiles by 0.54% on average; periodic tiles were only 0.58% shorter than straight ones (24 files × 100 s, 4 threads) — [mihu:solver_cpp/EXPERIMENTS.md](git:origin/mihu)

### Inferences
- With time = 115 s the formulas give about 111 s of C++ search: about 54 s + 54 s + 3 s (computed here).
- Stage B uses about half the time for about 0.5% length, so its allocation is a natural target. That measurement is from 4 threads and an older version.
- Making `target_tiles` use the real assembly value is a small untested change: a tile may be chosen today that is not the one the final plan needs.

### Gaps
- I did not run the solver; the split comes from code, not from timing logs of the final version.
- Stage-by-stage gains for the final 8-thread SPOON version are not recorded.

## 4. Where do the losses concentrate?

### Takeaway
Utilisation is lowest on instances with few sets, but most missing sets are in the middle and large instances. Most of the remaining gap is on files without curved strips. The next set usually needs a density of 86–89%, far above today's mean of 82.4%.

### Cited Findings
Computed here from `results/pc_8t_spoon2_duoi8.csv` (final main, 1000 files, 8 threads, 115 s) joined with `results/bounds_1000.csv` (`ub_proven`), `results/features_1000.csv`, and the `is_curved` column of `mihu:results/kaggle_spoon8_1000.csv`. "Gap" = proven upper bound − n. "To 88%" = extra whole sets if every file reached 88% utilisation. Script: `/tmp/claude-0/s/792975025975/scratchpad/research_repo/loss.py`.

- Totals: 19.087 sets/file, 82.40% mean utilisation; sum of bounds 22,147; no file reaches its bound; per-file gap 1–7, most often 2–3 (585 files) — [main:results/pc_8t_spoon2_duoi8.csv](git:origin/main)

| Sets per sheet | Files | Utilisation | Median utilisation needed for n+1 | Gap/file | Share of total gap | To 88%, sets/file |
|---|---|---|---|---|---|---|
| < 8 | 28 | 76.99% | 88.57% | 1.39 | 1.3% | 0.43 |
| 8–10 | 103 | 80.06% | 88.50% | 1.63 | 5.5% | 0.41 |
| 11–13 | 148 | 81.36% | 88.11% | 2.03 | 9.8% | 0.47 |
| 14–16 | 163 | 82.08% | 87.54% | 2.51 | 13.4% | 0.58 |
| 17–20 | 183 | 82.77% | 87.36% | 3.03 | 18.1% | 0.67 |
| 21–25 | 147 | 83.19% | 87.02% | 3.70 | 17.8% | 0.88 |
| 26–30 | 120 | 83.85% | 87.05% | 4.32 | 16.9% | 0.93 |
| ≥ 31 | 108 | 84.64% | 87.23% | 4.87 | 17.2% | 0.84 |

- Files where one more set needs utilisation ≤ 84%: 57; ≤ 86%: 278; ≤ 88%: 594; ≤ 90%: 856 — [main:results/pc_8t_spoon2_duoi8.csv](git:origin/main)
- Curved files (312): 81.94%, 256 sets to 88% (0.82/file). Other files (688): 82.61%, 419 sets (0.61/file, 62% of the total) — [mihu:results/kaggle_spoon8_1000.csv](git:origin/mihu)
- Less convex sets do worse: mean convexity 0.80–0.85 gives 80.04% (24 files), 0.85–0.90 gives 81.76% (630), 0.90–0.95 gives 83.73% (346) — [main:results/features_1000.csv](git:origin/main)
- Correlation of utilisation with n +0.53, rectangularity +0.45, convexity +0.44, pieces per set −0.15 — [main:results/features_1000.csv](git:origin/main)
- Time is not a differentiator: median 111.76 s, maximum 112.11 s, no file under 60 s — [main:results/pc_8t_spoon2_duoi8.csv](git:origin/main)
- Lowest utilisation: set_000383 (6 sets, bound 8, 70.1%), set_000499 (71.0%), set_000536 (71.7%), set_000583 (73.5%), set_000598 (73.5%) — [main:results/pc_8t_spoon2_duoi8.csv](git:origin/main)
- Earlier analysis of 250 v3-era solutions: median relative density increase for one more set 2.4%; 100/250 files needed ≤ 2%; empty tail median 168 mm; conclusion "Phần thiếu nằm ở mật độ, không ở đuôi tấm" — [mihu:solver_cpp/EXPERIMENTS.md](git:origin/mihu)
- The 1 mm gap costs about 1.6% of area — [mihu:solver_cpp/EXPERIMENTS.md](git:origin/mihu)
- After SPOON v2, the authors' largest non-curved segment is 404 files with ≥ 40% area share of trouser bodies (convexity ≈ 0.83): 81.20%, +348 sets to 88% — [mihu:solver_cpp/CONTEXT_SPOON_EDA.md](git:origin/mihu)

### Inferences
- Total waste ranking sums WA over tests, so many-set files offer more whole-set opportunities, while each set gained on a few-set file recovers more area.
- Two different needs: few-set files need a denser whole-sheet layout (each set is 10–20% of the sheet); many-set files need a small repeated density gain.
- The 88% level is a yardstick taken from the team's analysis, not a proven reachable level.

### Gaps
- Tile size k, stage lengths and tail slack are not in any committed CSV of the final version, so loss by k could not be computed.
- "Utilisation needed for n+1" counts from the achieved n, not from the exact leftover length.
- The training files contain only trouser patterns and no circles; hidden tests may differ.

## 5. Which open ideas and team decisions are recorded?

### Takeaway
The main open technical items are pair + pocket filling, tile sizes chosen to divide n+1, faster collision checks and retraining the C++ LightGBM on the current solver. The decision "what AI is used for" is still blank in PROGRESS.md.

### Cited Findings

**Open ideas** — [mihu:solver_cpp/CONTEXT_SPOON_EDA.md](git:origin/mihu) unless stated

- Pair + pocket: a small piece inside the hollow of a trouser pair (404 files). Cavity contact and a first `filler_mode` exist, but I found no 1000-file result — [ghep-tiem-nang commit 05942d6](git:05942d6)
- Tile sizes that divide n_cur + 1, and one thread directly shrinking n_cur + 1 sets when n_ub ≤ 12.
- Faster collision checks (2× speed ≈ +0.33–0.41 pp).
- Retrain `ml_trees.inc` on the 8° + SPOON solver.
- One stage-A thread periodic from the start for files with n ≥ 21.
- Circles and L/U/T shapes.
- Parallel separation workers on one layout, as in sparrow: deferred — [mihu:solver_cpp/EXPERIMENTS.md §7](git:origin/mihu)

**Decisions**

- 8° limit on MBR angles (12/12): a self-imposed workshop rule, not a contest rule — [main:PROGRESS.md](git:origin/main), [main:solve.py:33](git:origin/main)
- Default `--cpp ghep`, `duoi8`, safety gap recorded as 1.0005 mm (15–16/12; the code has since changed, see Gaps) — [main:PROGRESS.md:57](git:origin/main)
- "Phần AI dùng cho việc gì": blank; work item 12 (AI) is 🟡 — [main:PROGRESS.md:35, 48](git:origin/main)
- Defaults change only if Kaggle-1000 shows Δ ≥ +0.03 sets/file (about 2.3 SE), the 860 clean files are positive, 0 verifier errors, max ≤ 105 s; figures are mandatory — [main:scripts/QUY_TRINH_DO.md](git:origin/main)
- Web checker (17/12): any single error gives 0 sets for the whole submission; pieces rotated exactly 180° apart with parallel edges are falsely reported as gap violations (169 of 172 outputs in simulation); rotating by 180.001° avoids it — [phuong-an-moi:document/KET_QUA_THU_WEB_CHECKER.md](git:origin/phuong-an-moi)

### Inferences
- Removing the 8° limit is the only known "free" density lever that contest rules allow but the team declined. The Python runs do not isolate it: 18.27 without the limit had no GLS, while 18.250 with the limit had 25 s of GLS. I found no 1000-file C++ comparison.
- 40 validation files cannot confirm an effect of +0.03 (`--nen` had SE 0.044); 1000 files are needed.

### Gaps
- Documentation is out of date: main's code uses a search gap of 1.00015 mm (`layout.hpp:11`) and a check gap of 1.0001 mm (`solve.py:31`, `output.cpp:15`), while docstrings, CLAUDE.md and PROGRESS.md say 1.0005; docstrings also say the Python threshold drops to 16 on ≥ 5 cores, but the code keeps 28.
- I did not check whether main avoids the 180° false positive.

## 6. What do the contest statement and regulations say about AI/ML, pre-trained models, pre-written code and libraries?

### Takeaway
Using AI tools, public models and suitably licensed open-source libraries is allowed if declared. For the final, code must be written during the 24+ hours; the team's earlier code is usable only if public before the opening day and declared, and then earns no creativity or technical points.

### Cited Findings
Regulations = `/home/user/iu_hackathon/document/03 - Thể lệ IT Hackathon.docx`. Statement = `/home/user/iu_hackathon/document/02 - Đề thi IT Hackathon 2026.docx`. Quotes are exact.

- Điều 2.5: "Mã nguồn có sẵn: Mã nguồn, thư viện, mô hình, mẫu (template) tồn tại trước thời điểm bắt đầu thi, do đội thi hoặc bên thứ ba tạo ra." — [Regulations, Điều 2](file:document/03)
- Điều 9.1: "Mọi dòng mã của sản phẩm dự thi Vòng Chung kết phải được viết trong khoảng thời gian 24+ giờ thi. Sản phẩm Vòng Chung kết bắt buộc là sản phẩm kế thừa từ Vòng loại và phát triển thêm. […] Đội thi khởi tạo kho mã (repository) mới sau thời điểm công bố đề, cấp quyền truy cập đọc cho BTC và commit thường xuyên (khuyến nghị ít nhất mỗi 02 giờ) để chứng minh quá trình phát triển." — [Regulations, Điều 9](file:document/03)
- Điều 9.2: "Được sử dụng: thư viện, framework, mô hình, API công khai; mã nguồn mở có giấy phép phù hợp; tài nguyên do NTT cung cấp. Mã nguồn có sẵn do chính đội thi viết trước Cuộc thi chỉ được dùng nếu đã công khai trước ngày khai mạc và được khai báo đầy đủ; phần này không được tính điểm tính sáng tạo, kỹ thuật." — [Regulations, Điều 9](file:document/03)
- Điều 10.1: "Đội thi được phép sử dụng công cụ AI trong quá trình phát triển, với điều kiện khai báo trung thực tên công cụ, phạm vi và mục đích sử dụng theo mẫu được BTC công bố trên fanpage cuộc thi. Việc sử dụng công cụ AI không làm giảm điểm nếu được khai báo; việc không khai báo hoặc khai báo sai là hành vi vi phạm." — [Regulations, Điều 10](file:document/03)
- Điều 10.2: "Đội thi tự chịu trách nhiệm kiểm tra, hiểu và giải thích được mã nguồn, nội dung do công cụ AI tạo ra; tuân thủ điều khoản sử dụng của nhà cung cấp công cụ và giấy phép của mã nguồn mở, mô hình, bộ dữ liệu được sử dụng." — [Regulations, Điều 10](file:document/03)
- Điều 10.3: "Sản phẩm dự thi có thành phần AI phải tuân thủ Luật Trí tuệ nhân tạo số 134/2025/QH15" — [Regulations, Điều 10](file:document/03)
- Điều 10.4: "Thí sinh không được nhập dữ liệu cá nhân của người khác, dữ liệu bí mật do NTT cung cấp hoặc thông tin thuộc bí mật nhà nước vào công cụ AI bên ngoài khi chưa được chủ sở hữu dữ liệu cho phép." — [Regulations, Điều 10](file:document/03)
- Điều 11.1 allows, among others: "(b) dữ liệu do BTC/NTT cung cấp cho Cuộc thi; (c) dữ liệu giả lập, dữ liệu tổng hợp (synthetic data)" — [Regulations, Điều 11](file:document/03)
- Điều 15, criterion 2 "Kỹ thuật & AI", 25 points: "Chất lượng mã nguồn, kiến trúc, mức độ ứng dụng AI phù hợp, độ khó kỹ thuật, phần việc tự làm trong 24+ giờ". Creativity is 20 points, "AI có trách nhiệm & tuân thủ" 10. Điều 16.2: ties are broken first by criterion 2 — [Regulations, Điều 15–16](file:document/03)
- Điều 22.1 requires the team to "khai báo đầy đủ mã nguồn có sẵn, mã nguồn mở và giấy phép tương ứng (MIT, Apache-2.0, GPL...)" — [Regulations, Điều 22](file:document/03)
- Điều 32: "Không khai báo hoặc khai báo sai việc sử dụng công cụ AI, mã nguồn có sẵn, tài nguyên bên thứ ba" → "Trừ đến 30 điểm hoặc truất quyền thi tùy mức độ"; "Sử dụng sản phẩm làm sẵn; nhờ người ngoài làm; sao chép sản phẩm khác; gian lận thông tin đăng ký" → "Truất quyền thi; thu hồi giải thưởng, giấy chứng nhận" — [Regulations, Điều 32](file:document/03)
- Statement, "Sử dụng dữ liệu": "Không được phép: nhận diện bộ test (theo tên file, mã băm, kích thước) để trả bố cục dựng sẵn, và truy cập mạng khi chạy. Lời giải phải tính bố cục từ dữ liệu đầu vào." — [Statement](file:document/02)
- Statement, "Giới hạn": "Thời gian chạy tối đa 2 phút cho mỗi bộ." — [Statement](file:document/02)
- Statement, "Dữ liệu huấn luyện": "Các file đầu vào khác dùng khác đường viền hoặc khác khoảng giá trị." — [Statement](file:document/02)
- Statement, scoring: "Hai tổng WA chênh nhau dưới 0,01 mm² được coi là bằng nhau và xếp theo thời gian chạy." and "Cách đo thời gian chạy sẽ được công bố sau." — [Statement](file:document/02)
- Schedule (planned): opening 08:00 26/12/2026; coding 9:00 26/12 – 11:00 27/12; submission before 11:15 27/12 — [Regulations, Điều 8](file:document/03)

### Inferences
- A model file trained by the team before the final appears to be "mã nguồn có sẵn" (Điều 2.5 lists "mô hình"). The safe reading is to publish weights, training code and data description before 26/12 and declare them.
- AI work done during the final would count for the 25-point criterion, while pre-published AI would not. Preparing the data pipeline and protocol beforehand and training a small model during the 24+ hours fits the rules best.
- A learned prior is allowed because the layout is still computed from the input. A pattern library keyed to known instances risks breaching the "bố cục dựng sẵn" rule.
- No network at run time rules out LLM or cloud-API calls inside the solver.

### Gaps
- Điều 9.1 ("mọi dòng mã") and the inheritance requirement plus Điều 9.2 pull in different directions; only the organisers can settle how much old code is acceptable.
- Neither document says explicitly whether team-trained weights are "mô hình công khai" or "mã nguồn có sẵn".
- How running time is measured (wall-clock or CPU), the test machine and its core count are not stated.
