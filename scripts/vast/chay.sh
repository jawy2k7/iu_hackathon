#!/usr/bin/env bash
# Chạy bên trong máy thuê (ubuntu:24.04): dựng lõi mạnh nhất, dựng lại đơn kiểm tra, đo hết số luồng của máy, in kết quả ra log.
# Dùng: bash scripts/vast/chay.sh <giây mỗi lượt> <giờ tối đa> <id đơn>...
# Hết giờ tối đa, hoặc 60 phút sau khi xong, máy tự hủy để không bị trừ tiền tiếp.
set -euo pipefail
GIAY=$1; HAN_GIO=$2; shift 2
GOC=$(cd "$(dirname "$0")/../.." && pwd)
VIEC=${VIEC:-/root/viec}
LOI_SHA=96e7f9a138f2490b884191c08479257c9acc0c8f
GIAC_SHA=761777f93dee42aeaa516672608bfd24e55606fe
REPO=https://github.com/jawy2k7/iu_hackathon

huy() {
  echo "TU HUY MAY"
  [ -n "${CONTAINER_ID:-}" ] && [ -n "${CONTAINER_API_KEY:-}" ] || { echo "KHONG TU HUY DUOC: thieu CONTAINER_ID hoac CONTAINER_API_KEY"; return; }
  curl -sS -X DELETE -H "Authorization: Bearer $CONTAINER_API_KEY" -H 'Content-Type: application/json' -d '{}' \
    "https://console.vast.ai/api/v0/instances/$CONTAINER_ID/" || true
}
ket_thuc() {
  ma=$?
  [ $ma = 0 ] && echo "XONG HET" || echo "HONG, ma $ma"
  [ "${CHO_LAY_LOG:-3600}" = 0 ] && return
  sleep "${CHO_LAY_LOG:-3600}"; huy; sleep infinity
}
lay() {  # <sha> <thư mục> <đường dẫn cần>...: chỉ tải phần cần của một commit
  local sha=$1 d=$2; shift 2
  [ -e "$d/.xong" ] && return
  rm -rf "$d"; git init -q "$d"
  git -C "$d" remote add origin "$REPO"
  git -C "$d" fetch -q --depth 1 --filter=blob:none origin "$sha"
  git -C "$d" sparse-checkout set "$@"
  git -C "$d" -c advice.detachedHead=false checkout -q FETCH_HEAD
  touch "$d/.xong"
}

trap ket_thuc EXIT
[ "$HAN_GIO" = 0 ] || (sleep "$(python3 -c "print(int(3600*$HAN_GIO))" 2>/dev/null || echo 14400)"; huy) &
mkdir -p "$VIEC/don"
if [ "${CAI:-1}" = 1 ]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq g++ curl python3-numpy python3-shapely >/dev/null
fi
lay $LOI_SHA "$VIEC/loi" solver_cpp tests/stress
if [ ! -x "${NEST:=$VIEC/loi/solver_cpp/bin/nest}" ]; then
  echo "dung loi $LOI_SHA"; PGO=1 NATIVE=1 sh "$VIEC/loi/solver_cpp/build.sh"
fi
lay $GIAC_SHA "$VIEC/giac" giac_so_do solver_cpp/tools
if [ ! -d "$VIEC/dl/orders" ]; then
  [ -d "${BT:=$VIEC/bt}" ] || git clone -q --depth 1 https://github.com/miqua2308/ITHackathon.git "$BT"
  (cd "$VIEC/giac/giac_so_do" && python3 -m benchmarks.train_v1.sinh_train --ra "$VIEC/dl" --train-dir "$BT/train" >/dev/null)
fi
python3 "$GOC/scripts/vast/dung_don.py" "$VIEC/dl/orders" "$VIEC/giac/giac_so_do" "$VIEC/don" "$@"
(cd "$VIEC/don" && for i in "$@"; do for h in moi_bo mot_chieu; do grep "  ${i}_$h.json" "$GOC/scripts/vast/don.sha256"; done; done | sha256sum -c --quiet) && echo "DON DUNG BAN GOC"

cd "$GOC"
LUONG=${LUONG:-$(python3 -c "from scripts.do_luong import doc_may; print(doc_may()['luong_duoc_chia'])")}
DON=(); for i in "$@"; do cp "$VIEC/don/${i}_moi_bo.json" "$VIEC/don/$i.json"; DON+=("$VIEC/don/$i.json"); done
python3 scripts/do_luong.py --ten "vast_${LUONG}_luong" --nest "$NEST" --time "$GIAY" --luong "$LUONG" --giay-toc-do "${GIAY_TOC_DO:-10}" \
  --tep-don "${DON[@]}" --in-ban-ve
echo "CSV"; cat "results/do_luong/vast_${LUONG}_luong/do_phu.csv"
