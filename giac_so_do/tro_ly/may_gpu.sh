#!/usr/bin/env bash
# Dựng web kèm trợ lý AI trên một máy Ubuntu 24.04 trống (chạy bằng root, card NVIDIA từ 16 GB, driver hỗ trợ CUDA 12.9).
# Chạy ở thư mục gốc của repo:  bash giac_so_do/tro_ly/may_gpu.sh
# Làm bốn việc: tải mô hình, cài llama.cpp, dựng lõi và thư viện, rồi mở web qua đường dẫn HTTPS tạm của cloudflared.
# Tùy chọn: W=thư mục chứa mô hình và nhật ký; LUONG=số luồng mỗi lượt tính; MAT_KHAU_DEMO=mật khẩu vào web; NHAT_KY=1 để in câu hỏi, chỉ dùng khi thử.
set -u
REPO=$PWD; W=${W:-/w}; CONG=8765
MO_HINH=${MO_HINH:-https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF/resolve/main/Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf}
[ -d "$REPO/giac_so_do/tro_ly" ] || { echo "Chạy lệnh này ở thư mục gốc của repo"; exit 1; }
mkdir -p "$W" && cd "$W" || exit 1
buoc() { echo "== $(date +%T) $*"; }
tai() { curl -sSfL --connect-timeout 15 --speed-limit 10000 --speed-time 20 --retry 6 --retry-all-errors "$@"; }  # mạng treo thì bỏ và tải lại

buoc "cài gói"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq curl bzip2 git g++ python3 ca-certificates aria2 >/dev/null 2>&1
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
echo "CPU:$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2), $(nproc) luồng"

buoc "tải mô hình, cài llama.cpp, dựng lõi"  # bốn việc không phụ thuộc nhau, chạy cùng lúc
{ aria2c -q -x 16 -s 16 -k 4M --auto-file-renaming=false -o m.gguf "$MO_HINH" || { rm -f m.gguf*; tai -o m.gguf "$MO_HINH"; }; } && buoc "xong mô hình" & P1=$!
(
  tai -o mm.tar.bz2 https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-1.tar.bz2 && tar xjf mm.tar.bz2 bin/micromamba
  CONDA_OVERRIDE_CUDA=12.9 ./bin/micromamba create -y -q -r root -n lc -c conda-forge --override-channels "llama.cpp=13636=cuda129*" >mamba.log 2>&1 || tail -5 mamba.log
  buoc "xong llama.cpp"
) & P2=$!
(
  cd "$REPO" && { sh solver_cpp/build.sh && sh chung_ket/build.sh; } >"$W/dung.log" 2>&1 || { buoc "dựng lõi LỖI"; tail -5 "$W/dung.log"; }
  ls solver_cpp/bin chung_ket/bin 2>/dev/null | tr '\n' ' '
  tai -o "$W/uv.tar.gz" https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-unknown-linux-gnu.tar.gz && tar xzf "$W/uv.tar.gz" --strip-components=1 -C "$W"
  cd giac_so_do && "$W/uv" sync -q && buoc "xong web"
) & P3=$!
( tai -o cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x cloudflared && buoc "xong cloudflared" ) & P4=$!
wait $P1 $P2 $P3 $P4

mo_web() {
  (cd "$REPO/giac_so_do" && TRO_LY_URL=http://127.0.0.1:8200 GIU_PHIEN="$W/phien.pkl" BAN_LE_KHO="$W/yeu_cau.json" BAN_LE_GIA="$W/gia_vai.json" SO_LUONG="${LUONG:-$(nproc)}" \
    exec .venv/bin/python -u -m tro_ly.may_chu --port $CONG ${NHAT_KY:+--nhat-ky}) & WEB=$!
}
cho() { for _ in $(seq "$2"); do curl -s -o /dev/null -w '%{http_code}' "$1" | grep -qE "200|401" && return 0; sleep 1; done; echo "KHÔNG MỞ ĐƯỢC $1"; return 1; }
mo_duong_dan() {
  ./cloudflared tunnel --no-autoupdate --url http://127.0.0.1:$CONG >cf.log 2>&1 & HAM=$!
  URL=; for _ in $(seq 40); do URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' cf.log | grep -v '//api\.' | head -1); [ -n "$URL" ] && break; sleep 1; done
  sleep 5; [ -n "$URL" ] && cho "$URL/" 60 && echo "DUONG DAN: $URL"
}

buoc "mở mô hình và web"
mo_mo_hinh() { root/envs/lc/bin/llama-server -m m.gguf --host 127.0.0.1 --port 8200 -ngl 99 -c 32768 -np 2 --jinja --reasoning-budget 0 >sv.log 2>&1 & AI=$!; }
mo_mo_hinh; mo_web
cho http://127.0.0.1:8200/health 300 || tail -15 sv.log | cut -c1-300
cho http://127.0.0.1:$CONG/api/health 60
nvidia-smi --query-gpu=memory.used --format=csv,noheader
mo_duong_dan

# Trông ba tiến trình; cái nào tắt thì mở lại. Mở lại đường dẫn thì địa chỉ đổi, dòng DUONG DAN mới sẽ in ra
hong=0
while sleep 20; do
  kill -0 $WEB 2>/dev/null || { buoc "web tắt, mở lại"; mo_web; }
  kill -0 $AI 2>/dev/null || { buoc "mô hình tắt, mở lại"; mo_mo_hinh; }
  if curl -s -m 15 -o /dev/null -w '%{http_code}' "$URL/" | grep -qE "200|401"; then hong=0; else hong=$((hong + 1)); fi
  [ $hong -ge 6 ] && { buoc "đường dẫn hỏng, mở đường mới"; kill $HAM; mo_duong_dan; hong=0; }
done
