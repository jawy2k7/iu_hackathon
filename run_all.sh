#!/bin/bash
# Chạy nền một lần: B0, B1, stress, thu dữ liệu A2, B2. Mỗi bước xong ghi 1 dòng tóm tắt, commit + push CSV.
cd "$(dirname "$0")"
BR="uv run python scripts/benchmark.py --time 105 --jobs 3"
V="--list results/val100_files.txt"
push() { git add "$@" >/dev/null 2>&1; git commit -qm "Đo $1 (tự động)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" >/dev/null 2>&1; for i in 1 2 3 4; do git push -q -u origin cloud-retry && break; sleep 5; done; }
step() { # tên csv args...
  local name=$1 csv=$2; shift 2
  [ -f "$csv.done" ] && { echo "bỏ qua $name (đã xong)"; return; }
  "$@" > "/tmp/run_$name.log" 2>&1; touch "$csv.done"
  uv run python scripts/retry_summary.py "$csv" "$name"; push "$csv"
}
step B0 results/val100_nogls_A1.csv $BR $V --solver-args="--portfolio off --no-gls --ml-oof" --trial-dir results/trial_stats/B0 --out results/val100_nogls_A1.csv
step B1 results/val100_retry_moi.csv $BR $V --solver-args="--portfolio off --no-gls --retry moi --ml-oof" --trial-dir results/trial_stats/B1 --out results/val100_retry_moi.csv
step STRESS results/stress_retry_moi.csv $BR --data tests/stress --files 14 --solver-args="--portfolio off --no-gls --retry moi --ml-oof" --out results/stress_retry_moi.csv
# thu dữ liệu A2 (300 đề, khám phá)
if [ ! -f results/retry_data/collect.done ]; then
  $BR --list results/retry_data/files300.txt --solver-args="--portfolio off --no-gls --retry khampha --ml-oof" \
     --trial-dir results/retry_data --out results/retry_data/collect.csv > /tmp/run_collect.log 2>&1
  touch results/retry_data/collect.done
  uv run python scripts/retry_summary.py results/retry_data/collect.csv COLLECT
  uv run python scripts/retry_stats.py collect >> /tmp/run_collect_stats.log 2>&1
  push results/retry_data/collect.csv results/retry_data/trials.csv.gz results/retry_data/files300.txt
fi
step B2 results/val100_retry_moi_noml.csv $BR $V --solver-args="--portfolio off --no-gls --retry moi --ml off" --out results/val100_retry_moi_noml.csv
echo "XONG TẤT CẢ"
