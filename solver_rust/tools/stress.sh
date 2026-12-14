#!/usr/bin/env bash
# Task 6.3: every stress input must run without crash and produce a valid output (n=0 ⇒ {"placements":[]}).
set -u
cd "$(dirname "$0")/.."
T=${1:-10}
fail=0
for f in data/stress/*.json; do
  out=$(mktemp)
  ./target/release/nest "$f" -o "$out" --time "$T" --threads 1 2>/tmp/stress_err.txt
  rc=$?
  res=$(node checker/check.mjs "$f" "$out")
  valid=$(echo "$res" | python3 -c "import json,sys; print(json.load(sys.stdin)['valid'])")
  n=$(echo "$res" | python3 -c "import json,sys; print(json.load(sys.stdin)['n'])")
  ub=$(./target/release/nest bound "$f" | python3 -c "import json,sys; print(json.load(sys.stdin)['n_ub'])")
  printf "%-45s rc=%s valid=%s n=%s n_ub=%s\n" "$(basename "$f")" "$rc" "$valid" "$n" "$ub"
  if [ "$rc" != "0" ] || [ "$valid" != "True" ]; then fail=$((fail+1)); tail -3 /tmp/stress_err.txt; fi
  rm -f "$out"
done
echo "stress failures: $fail"
exit $fail
