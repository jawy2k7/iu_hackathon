#!/bin/bash
R=/home/user/iu_hackathon
NEN="--portfolio on --portfolio-set =xk_mbr --no-gls --retry moi --ml-oof --goc-mbr duoi8"
cd $R && uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 2 --out $R/results/stress_hg_B_moi.csv --solver-args="$NEN"
cd /home/user/cu && uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 2 --out $R/results/stress_hg_B_cu.csv --solver-args="$NEN"
cd $R && uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 2 --out $R/results/stress_hg_C_moi.csv --solver-args="$NEN --gls-gan 25 --gls-gan-du 0.02 --gls-gan-nguon ban_sua"
echo DONE
