#!/bin/bash
# Việc 4 (A2): đo val100 C1, C3, stress (C3), C2, C0 trên cùng máy, chạy lần lượt (thứ tự theo ưu tiên khi thiếu giờ).
# Mỗi bước xong ghi 1 dòng tóm tắt, commit + push CSV. Chạy nền: nohup bash run_ai.sh > run_ai.log 2>&1 &
cd "$(dirname "$0")"
BR="uv run python scripts/benchmark.py --time 105 --jobs 3"
V="--list results/val100_files.txt"
M="--portfolio on --portfolio-set =xk_mbr --no-gls"
push() { git add "$@" >/dev/null 2>&1; git commit -qm "Đo $1 (tự động)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" >/dev/null 2>&1; for i in 1 2 3 4; do git push -q -u origin cloud-retry-ai && break; sleep 5; done; }
step() { # tên csv args...
  local name=$1 csv=$2; shift 2
  [ -f "$csv.done" ] && { echo "bỏ qua $name (đã xong)"; return; }
  "$@" > "/tmp/run_$name.log" 2>&1; touch "$csv.done"
  uv run python scripts/retry_summary.py "$csv" "$name"; push "$csv"
}
step C1 results/val100_mbr_moi.csv $BR $V --solver-args="$M --retry moi --ml-oof" --trial-dir results/trial_stats/C1 --out results/val100_mbr_moi.csv
step C3 results/val100_mbr_ai.csv $BR $V --solver-args="$M --retry ai --ml-oof" --trial-dir results/trial_stats/C3 --out results/val100_mbr_ai.csv
# hình sơ đồ xếp thật cần results/outputs/ của C1, C3: vẽ ngay
uv run --with matplotlib python scripts/plot_layouts.py results/val100_mbr_moi.csv results/val100_mbr_ai.csv \
  --labels "moi,ai" --out results/fig/val100_retry_ai_xep.png > /tmp/run_xep.log 2>&1 && push results/fig/val100_retry_ai_xep.png
step STRESS results/stress_retry_ai.csv $BR --data tests/stress --files 14 --solver-args="$M --retry ai --ml-oof" --out results/stress_retry_ai.csv
step C2 results/val100_mbr_tanso.csv $BR $V --solver-args="$M --retry tanso --ml-oof" --trial-dir results/trial_stats/C2 --out results/val100_mbr_tanso.csv
step C0 results/val100_mbr_A2.csv $BR $V --solver-args="$M --ml-oof" --out results/val100_mbr_A2.csv
echo "XONG TẤT CẢ"
