#!/bin/bash
# Việc 2 (A2): thu dữ liệu lượt thử trên nền góc MBR tắt GLS, có M6. Chạy nền:
#   nohup bash scripts/collect_mbr.sh > collect_mbr.log 2>&1 &
cd "$(dirname "$0")/.."
uv run python scripts/benchmark.py --list results/retry_data/files300.txt --time 105 --jobs 3 \
  --solver-args="--portfolio on --portfolio-set =xk_mbr --no-gls --retry khampha --ml-oof" \
  --trial-dir results/retry_data/mbr --out results/retry_data/collect_mbr.csv | tail -1
uv run python scripts/retry_stats.py collect_mbr | tail -2
git add results/retry_data/collect_mbr.csv results/retry_data/trials_mbr.csv.gz
git commit -qm "Dữ liệu lượt thử nền góc MBR + M6 (tự động)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git push -q origin cloud-retry-ai
echo "XONG thu dữ liệu"
