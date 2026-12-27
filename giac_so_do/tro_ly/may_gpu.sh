#!/usr/bin/env bash
# Dựng bản demo web + trợ lý AI trên một máy GPU trống (Ubuntu 24.04, chạy bằng root, card từ 24 GB, driver hỗ trợ CUDA 12.9).
# Tải mô hình Muse Glimmer 1.5 30B, dựng lõi giác, mở web có mật khẩu qua đường dẫn HTTPS tạm của cloudflared.
#   MAT_KHAU_DEMO=... NHANH_WEB=... NHANH_TRO_LY=... bash may_gpu.sh
# GIO_CHAY: số giây rồi tự tắt (mặc định 2 giờ). LENH_HUY: lệnh hủy máy thuê khi hết giờ.
set -u
: "${MAT_KHAU_DEMO:?cần đặt mật khẩu cho web demo}"
KHO=${KHO:-https://github.com/jawy2k7/iu_hackathon}
KHO_DE=${KHO_DE:-https://github.com/miqua2308/dataset-finalhackathon}
NHANH_WEB=${NHANH_WEB:-ck/ghep-web-loi-ai}
NHANH_TRO_LY=${NHANH_TRO_LY:-$NHANH_WEB}
MO_HINH=${MO_HINH:-https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF/resolve/main/Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf}
W=${W:-/w}
mkdir -p "$W" && cd "$W" || exit 1
buoc() { echo "== $(date +%T) $*"; }
dung_loi() { (cd web && sh solver_cpp/build.sh && { [ ! -f solver_cpp_giac/build.sh ] || sh solver_cpp_giac/build.sh; }) >dung.log 2>&1 || { buoc "dựng lõi LỖI"; tail -5 dung.log; }; }
dung_ke_hoach() {  # lõi của bộ lập kế hoạch cả đơn (bản tối ưu theo chạy thử, khoảng 2 phút); hỏng thì web vẫn chạy theo cách cũ
  [ -f web/chung_ket/build.sh ] || return 0
  (cd web && sh chung_ket/build.sh) >dung_kh.log 2>&1 || { buoc "dựng lõi lập kế hoạch LỖI"; tail -5 dung_kh.log; }
}

buoc "cài gói"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq curl bzip2 git g++ python3 ca-certificates aria2 >/dev/null
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader

# Bốn việc không phụ thuộc nhau, chạy cùng lúc
buoc "tải mô hình, dựng lõi, cài thư viện"
{ aria2c -q -x 16 -s 16 -k 4M --auto-file-renaming=false -o m.gguf "$MO_HINH" || { rm -f m.gguf*; curl -sSfL --retry 5 -o m.gguf "$MO_HINH"; }; } && buoc "xong mô hình $(stat -c %s m.gguf)" & P1=$!
(
  curl -sSL https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-1.tar.bz2 | tar xj bin/micromamba
  CONDA_OVERRIDE_CUDA=12.9 ./bin/micromamba create -y -q -r root -n lc -c conda-forge --override-channels "llama.cpp=13636=cuda129*" >mamba.log 2>&1 || tail -5 mamba.log
  buoc "xong llama.cpp"
) & P2=$!
(
  git clone -q --depth 1 -b "$NHANH_WEB" "$KHO" web
  git clone -q --depth 1 "$KHO_DE" de
  mkdir -p web/giac_so_do/du_lieu_de && cp de/*.json web/giac_so_do/du_lieu_de/
  dung_loi; dung_ke_hoach
  curl -LsSf https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-unknown-linux-gnu.tar.gz | tar xz --strip-components=1
  (cd web/giac_so_do && "$W/uv" sync -q) && buoc "xong web"
) & P3=$!
(
  curl -sSL -o cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x cloudflared && buoc "xong cloudflared"
) & P4=$!
wait $P1 $P2 $P3 $P4

lay_tro_ly() {  # chép gói tro_ly mới nhất từ nhánh trợ lý vào web; trả về 0 nếu có đổi
  git -C web fetch -q --depth 1 origin "$NHANH_TRO_LY" || return 1
  local ma; ma=$(git -C web rev-parse FETCH_HEAD:giac_so_do/tro_ly) || return 1
  [ "$ma" = "${MA_CU:-}" ] && return 1
  MA_CU=$ma
  rm -rf web/giac_so_do/tro_ly && git -C web archive FETCH_HEAD giac_so_do/tro_ly | tar x -C web
}
lay_web() {  # nhánh web có bản mới thì lấy về, dựng lại lõi; trả về 0 nếu có đổi
  git -C web fetch -q --depth 1 origin "$NHANH_WEB" || return 1
  local ma; ma=$(git -C web rev-parse FETCH_HEAD) || return 1
  [ "$ma" = "$(git -C web rev-parse HEAD)" ] && return 1
  git -C web reset -q --hard "$ma" && dung_loi && dung_ke_hoach
  (cd web/giac_so_do && "$W/uv" sync -q)
  MA_CU=; lay_tro_ly
}
mo_web() {
  (cd web/giac_so_do && MAT_KHAU_DEMO=$MAT_KHAU_DEMO TRO_LY_URL=http://127.0.0.1:8200 exec .venv/bin/python -u -m tro_ly.may_chu --port 8765 --nhat-ky) & WEB=$!
}
cho() { for _ in $(seq "$2"); do curl -s -o /dev/null -w '%{http_code}' "$1" | grep -qE "$3" && return 0; sleep 1; done; echo "KHÔNG MỞ ĐƯỢC $1"; return 1; }

buoc "mở mô hình và web"
root/envs/lc/bin/llama-server -m m.gguf --host 127.0.0.1 --port 8200 -ngl 99 -c 32768 -np 2 --jinja --reasoning-budget 0 >sv.log 2>&1 &
lay_tro_ly; buoc "web $NHANH_WEB $(git -C web rev-parse --short HEAD), trợ lý $NHANH_TRO_LY"; mo_web
cho http://127.0.0.1:8200/health 300 200 || tail -15 sv.log | cut -c1-300
cho http://127.0.0.1:8765/api/health 60 "200|401"
nvidia-smi --query-gpu=memory.used --format=csv,noheader

buoc "mở đường dẫn"
./cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8765 >cf.log 2>&1 &
for _ in $(seq 40); do URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' cf.log | grep -v '//api\.' | head -1); [ -n "$URL" ] && break; sleep 1; done
sleep 8
echo "DUONG DAN: ${URL:-không có}"
echo "KHÔNG mật khẩu: $(curl -s -o /dev/null -w '%{http_code}' "$URL/") | có mật khẩu: $(curl -s -u "demo:$MAT_KHAU_DEMO" -o /dev/null -w '%{http_code}' "$URL/")"

# Mở lại web để nó tự kiểm đường dẫn và tự hỏi bộ câu thử (web chỉ làm hai việc này khi đã có cf.log)
kill $WEB; wait $WEB 2>/dev/null; mo_web

# Đẩy bản mới lên nhánh web hoặc nhánh trợ lý thì máy tự lấy về và mở lại web
HET=$(($(date +%s) + ${GIO_CHAY:-7200}))
while [ "$(date +%s)" -lt $HET ]; do
  sleep 45
  if lay_web; then buoc "bản web mới $(git -C web rev-parse --short HEAD)"; kill $WEB; wait $WEB 2>/dev/null; mo_web
  elif lay_tro_ly; then buoc "bản trợ lý mới $MA_CU"; kill $WEB; wait $WEB 2>/dev/null; mo_web
  elif ! kill -0 $WEB 2>/dev/null; then buoc "web tắt, mở lại"; mo_web; fi
done
buoc "hết giờ"
[ -n "${LENH_HUY:-}" ] && bash -c "$LENH_HUY"
