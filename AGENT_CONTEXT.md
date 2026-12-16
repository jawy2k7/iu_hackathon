# TECHNICAL SPEC: IT Hackathon 2026 — 2D Irregular Fabric Nesting

## 1. Objective, Constraints & Legal Rules
- **Goal:** Maximize complete sets `n` (minimize `WA = L*W - n*A_set`) on fixed sheet `L = 6000 mm`, `W = 1500 mm`.
- **Shapes:** Simple concave polygons (3..256 verts, CCW, no holes, collinear verts possible) OR exact circles (`radius >= 1`, integer). Max 30 piece types / 40 pieces per set.
- **Transforms:** Continuous rotation `theta in [0, 2*pi)`, free translation, **NO mirroring**.
- **Clearance:** Min Euclidean distance between ANY two pieces `>= g = 1.0 mm`. **NO kerf required against cloth boundary** `[0, L] x [0, W]`. Concave cavity nesting allowed.
- **Checker & Precision:** Rigid-body Procrustes fit (`float64`, `eps = 1e-6 mm`). Store internal poses strictly as `float64 (theta, tx, ty)`; transform raw input vertices once on export (`>= 10` decimal places). Enforce safety kerf `g_safe = 1.0005 mm`.
- **Runtime & Penalty:** Max `120s/test` (CPU-assumed, offline, no test-ID hardcoding). Hard solver cutoff at `110s` exporting the latest verified snapshot. Any single violation risks `n = 0` (`WA = L*W`).
- **Milestones & Compliance:**
  - Qualifying Proposal due `2026-12-20`; Finals 24h coding `2026-12-26..27`.
  - **Licenses (Art. 21 & 22):** Sponsor (PPJ Group) has 60-day priority negotiation; use **MIT / Apache-2.0 / BSD libs ONLY** (no GPL/AGPL in core).
  - **Code Boundary (Art. 9):** Keep `core-engine` modular for Finals extensions (grainline, fabric defects, multi-size S/M/L/XL). Pre-existing Qualifying code reused in Finals must be public before Opening Day and declared.
  - **AI Compliance (Art. 10 & 32):** Log all AI tools/scope honestly (omission risks -30 pts or disqualification).
- **Links:** Dataset `https://github.com/miqua2308/ITHackathon.git` | Official Checker `https://it-hackathon-2026.vercel.app/`.

## 2. Verified EDA & Math Corrections
- **Train Distribution (1,000 trouser JSONs):** 6..16 types, 9 (spec says 8 — verify!)..40 pieces/set, `n_UB` 6..44 (median 21), 180..1,428 total pieces/sheet, 4..96 verts, 58.7% concave, 35.7% edges < 5mm, **0 circles** (high OOD risk on hidden tests).
- **Mathematically Valid Upper Bound (NEVER use convex Steiner formula on concave shapes):**
  `n_UB_exact = floor( (L + g) * (W + g) / sum(q_i * Area(exact_round_offset(P_i, g/2))) )`
  Stop early iff `n == n_UB_exact`.
- **Piece Difficulty Ordering (NEVER sort by area alone):**
  `D(p) = w1*Area(p) + w2*OBBox_Len(p)^2 + w3*(1 - Convexity(p))*HullArea(p)`

## 3. Target 4-Stage Anytime Architecture
- **Stage 0 — Exact Geometry Kernel (C++20 or Rust; MIT/Apache-2.0 libs e.g. `earcut` + `parry2d`/2D SAT):**
  - Lossless collinear-vertex pruning -> Convex Decomposition (Ear Clipping + Hertel-Mehlhorn); keep circles analytic `(c, r)`.
  - Dynamic 2D BVH + exact convex-convex distance `d` & penetration depth `delta_pen` + MTV (2D SAT + exact segment distance preferred over 2D EPA for numerical stability).
  - Unified kerf violation: `phi = g_safe + delta_pen` (if intersecting), else `max(0, g_safe - d)`.
  - Check cloth bounds `[0, L] x [0, W]` directly on uninflated original vertices.
  - Fallback: Proxy-to-Exact (0.05..0.1mm conservative outer proxy) ONLY if 256-vert shapes shatter into > 25 convex sub-polygons.
- **Stage 1 — Fast Seeding (`0.5..3s`):** Pairwise `0/180` deg clustering + `W=1500`-quantized periodic tiling + cavity collision-BLF -> valid snapshot `n0`.
- **Stage 2 — Continuous Optimization (`3..105s`):** Target `n_best + 1` via **Strip-Compaction GLS** (temporarily expand `L' = 1.08*L`, then compress `L' -> 6000` to break jamming).
  - Energy: `E = sum(w_ij * phi_ij^2) + lambda * sum(OOB_i^2)` (sum of squares over convex sub-pairs).
  - GLS escape: escalate `w_ij` on max utility `u_ij = phi_ij / w_ij` + periodic weight decay.
  - AI layer (Gate E4 only): Online ALNS via Discounted UCB Bandit across 4..5 ruin/recreate operators (zero GPU training, OOD-immune).
- **Stage 3 — Exact Guard (per `n` promotion / hard cutoff `110s`):** Standalone `float64` Exact Vector Verifier (`min_dist >= 1.0005`, Procrustes `< 1e-6`, exact `set_id` counts, bounds `[0, L] x [0, W]`).

## 4. Sequential Execution Gates (Fast Falsification)
1. **Gate 0 — `E0 + B0` (CURRENT — Python, 2..3h):**
   - Generate 4 Checker probe JSONs for `it-hackathon-2026.vercel.app`: (1) `1.0000` vs `0.9999mm` gap; (2) 2 valid sets + 1 bad set (`0.5mm` breach) to confirm drop-set vs `n=0`; (3) circle touching `x=0, y=0`; (4) 6 vs 10 decimal precision under rotation.
   - Implement standalone Python **Exact Vector Verifier** (100% agreement with Web Demo).
   - Audit dataset: compute `n_UB_exact`, resolve Min 8 vs 9 pieces/set, analyze `W=1500` width quantization & mirror-pair interlocking.
   - Freeze **Dev Suite (30 stratified files)** + **Synthetic OOD Suite (5 files: pure circles, mixed circles+polygons, 30 types/40 pcs, 256-vert concave star/L, `n=1` boundary)**.
   - Implement **`B0` (OBBox Shelf Packing, 0/90 deg)** -> log empirical floor (`sum_n`, `WA`, `100% pass rate`).
2. **Gate 1 — `E1` (C++20/Rust, 4..6h):** Stress-test geometry kernel across all 11,593 train types + 5 OOD. Gate: `>= 50k` move/collision evals/sec (1 core), `0` crashes.
3. **Gate 2 — `E2` (Tier 1 `B1`, 8..12h):** Crystal Seeding vs. Collision-BLF (`<= 5s/file`) on Dev + OOD.
4. **Gate 3 — `E3` (Tier 2 `B2`, 12..18h):** Fixed-`L` vs. Strip-Compaction GLS on `Delta_n >= 1` files across **3 fixed seeds** (anytime curve at `3s / 15s / 60s / 105s`).
5. **Gate 4 — `E4` (Conditional AI `B3`):** Online ALNS Bandit vs. Fixed GLS across 3 seeds; keep only on statistically clear win.

## 5. Hard Technical Guardrails
- **NO** end-to-end RL/GNN, **NO** bitmap-only collision, **NO** GPL/AGPL dependencies.
- **100.0% Exact Verifier pass rate** is mandatory after every solver change; any failure is a blocking bug.
- Report concise benchmark tables (`sum_n`, `mean_util`, `Delta_n` breakdown, `pass_rate`, `P50/P90/Max time`).