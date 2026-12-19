// Giao diện web demo. Mọi phiên bản, tham số, cột lịch sử đều lấy từ /api/config (sinh từ web/config.py),
// nên thêm phiên bản / tham số không cần sửa file này.
"use strict";

const S = {
  config: null,
  inputs: [],
  versionId: null,
  inputId: null,
  activeJob: null,   // job đang theo dõi tiến trình
  viewJob: null,     // job đang hiển thị kết quả
  timer: null,
};
const TEN_TRANG_THAI = { cho: "Đang chờ", chay: "Đang chạy", xong: "Xong", loi: "Lỗi", huy: "Đã hủy" };
const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined) continue;
    e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return e;
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.loi || `HTTP ${r.status}`);
  return data;
}

// ---------------------------------------------------------------- phiên bản
function renderVersions() {
  const box = $("dsPhienBan");
  box.replaceChildren();
  S.config.versions.forEach((v, i) => {
    const goc = v.gioi_han_goc === null ? "Xoay tự do" : `Góc ≤ ${v.gioi_han_goc}°`;
    const lab = el("label", { class: "version" + (v.id === S.versionId ? " chon" : "") },
      el("input", {
        type: "radio", name: "phienban", value: v.id, checked: v.id === S.versionId,
        onchange: () => { S.versionId = v.id; renderVersions(); },
      }),
      el("div", { class: "ten" }, `${i + 1}. ${v.ten}`),
      el("div", { class: "mo-ta" }, v.mo_ta),
      el("div", { class: "badges" },
        el("span", { class: "badge" }, `${v.luong} luồng`),
        el("span", { class: "badge goc" }, goc)),
      v.so_lieu ? el("div", { class: "so-lieu" }, v.so_lieu) : null,
    );
    box.append(lab);
  });
}

// ---------------------------------------------------------------- đề
function renderInputs() {
  const sel = $("chonDe");
  sel.replaceChildren();
  const groups = {};
  for (const it of S.inputs) {
    if (!groups[it.nhom]) groups[it.nhom] = el("optgroup", { label: it.nhom });
    groups[it.nhom].append(el("option", { value: it.id, selected: it.id === S.inputId },
      `${it.ten}${it.mo_ta ? " — " + it.mo_ta : ""}`));
  }
  Object.values(groups).forEach((g) => sel.append(g));
  showInputInfo();
}

function showInputInfo(canhBao) {
  const it = S.inputs.find((x) => x.id === S.inputId);
  const box = $("thongTinDe");
  if (!it) { box.replaceChildren(); $("xemDe").removeAttribute("src"); return; }
  box.replaceChildren(
    el("div", {}, "Vải ", el("b", {}, `${it.L} × ${it.W} mm`), " · ", el("b", {}, it.so_loai), " loại mảnh · ",
      el("b", {}, it.manh_bo), " mảnh/bộ · cận diện tích ", el("b", {}, it.can_dien_tich), " bộ",
      it.co_tron ? " · có hình tròn" : ""),
    ...(canhBao || []).map((c) => el("div", { class: "warn" }, "Lưu ý: " + c)),
  );
  const url = `/api/inputs/${encodeURIComponent(it.id).replace(/%2F/g, "/")}/preview.svg`;
  $("xemDe").src = url;
  $("xemDeLink").href = url;
}

async function uploadInput(file) {
  const st = $("taiDeTrangThai");
  st.className = "muted small";
  st.textContent = "Đang tải lên…";
  try {
    const noiDung = await file.text();
    const it = await api("/api/inputs", { ten: file.name, noi_dung: noiDung });
    S.inputs = await api("/api/inputs");
    S.inputId = it.id;
    renderInputs();
    showInputInfo(it.canh_bao);
    st.textContent = `Đã thêm “${it.ten}”`;
  } catch (e) {
    st.className = "error small";
    st.textContent = "Không nhận file: " + e.message;
  } finally {
    $("taiDe").value = "";
  }
}

// ---------------------------------------------------------------- tham số
function renderParams() {
  const box = $("dsThamSo");
  box.replaceChildren();
  for (const p of S.config.params) {
    box.append(el("div", { class: "param" },
      el("label", { for: "p_" + p.key }, p.ten),
      el("div", { class: "row" },
        el("input", { type: "number", id: "p_" + p.key, value: p.mac_dinh, min: p.min, max: p.max, step: p.buoc }),
        el("span", { class: "muted" }, p.don_vi),
        el("span", { class: "muted small" }, `(${p.min}–${p.max})`)),
      p.goi_y ? el("div", { class: "hint" }, p.goi_y) : null));
  }
}

function readParams() {
  const out = {};
  for (const p of S.config.params) {
    let v = parseFloat($("p_" + p.key).value);
    if (Number.isNaN(v)) v = p.mac_dinh;
    v = Math.min(p.max, Math.max(p.min, v));
    $("p_" + p.key).value = v;
    out[p.key] = v;
  }
  return out;
}

// ---------------------------------------------------------------- chạy + theo dõi
async function run() {
  $("nutChay").disabled = true;
  try {
    const job = await api("/api/jobs", { version: S.versionId, input: S.inputId, params: readParams() });
    S.activeJob = job.id;
    showProgress(job);
    poll();
    refreshHistory();
  } catch (e) {
    alertBox("Không chạy được: " + e.message);
  } finally {
    $("nutChay").disabled = false;
  }
}

function alertBox(msg) {
  $("tienTrinh").hidden = false;
  $("tienTrinhChu").replaceChildren(el("span", { class: "error" }, msg));
}

function showProgress(job) {
  $("tienTrinh").hidden = false;
  const tong = (job.params.time || 30) + 3;
  let chu, phan = 0;
  if (job.trang_thai === "cho") {
    chu = job.vi_tri_cho > 0 ? `Đang chờ (${job.vi_tri_cho} lần chạy phía trước)…` : "Đang chờ…";
  } else if (job.trang_thai === "chay") {
    chu = `Đang chạy “${job.version.ten}” · ${job.da_chay.toFixed(0)} / ${job.params.time} s`;
    phan = Math.min(0.98, job.da_chay / tong);
  } else if (job.trang_thai === "xong") {
    chu = `Xong sau ${job.da_chay.toFixed(1)} s`;
    phan = 1;
  } else {
    chu = `${TEN_TRANG_THAI[job.trang_thai]}: ${job.loi || ""}`;
  }
  $("tienTrinhChu").textContent = chu;
  $("tienTrinhThanh").style.width = (phan * 100).toFixed(1) + "%";
  $("nutHuy").hidden = !(job.trang_thai === "cho" || job.trang_thai === "chay");
  const pre = $("logSolver");
  const cuoi = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 8;
  pre.textContent = (job.log || []).join("\n");
  if (cuoi) pre.scrollTop = pre.scrollHeight;
}

async function poll() {
  clearTimeout(S.timer);
  if (!S.activeJob) return;
  try {
    const job = await api(`/api/jobs/${S.activeJob}`);
    showProgress(job);
    if (job.trang_thai === "cho" || job.trang_thai === "chay") {
      S.timer = setTimeout(poll, 1000);
      return;
    }
    refreshHistory();
    if (job.trang_thai === "xong") showJob(job);
  } catch (e) {
    S.timer = setTimeout(poll, 3000);
  }
}

async function cancel() {
  if (!S.activeJob) return;
  await api(`/api/jobs/${S.activeJob}/huy`, {}).catch(() => {});
  poll();
}

// ---------------------------------------------------------------- kết quả
function showJob(job) {
  S.viewJob = job.id;
  const kq = job.ket_qua;
  const tenFile = (ext) => `${job.input_ten}_${job.version.id}_n${kq ? kq.so_lieu.n : 0}.${ext}`;
  $("tieuDeKetQua").textContent = kq
    ? `${job.input_ten} · ${job.version.ten} · ${kq.so_lieu.n} bộ · khe ${job.params.khe} mm · ${job.params.time} s`
    : `${job.input_ten} · ${TEN_TRANG_THAI[job.trang_thai]}${job.loi ? ": " + job.loi : ""}`;
  $("maLanChay").textContent = "Lần chạy " + job.id;

  const view = $("hinhXep");
  const coKetQua = job.trang_thai === "xong";
  if (coKetQua) {
    const src = `/api/jobs/${job.id}/layout.svg`;
    view.replaceChildren(el("img", {
      src, alt: "Sơ đồ xếp mảnh trên tấm vải", title: "Bấm để mở cỡ lớn",
      onclick: () => window.open(src, "_blank", "noopener"),
    }));
  } else {
    view.replaceChildren(el("div", { class: "empty" }, "Lần chạy này không có kết quả"));
  }
  const nutPng = $("taiPng");
  nutPng.disabled = !coKetQua;
  nutPng.onclick = () => downloadPng(`/api/jobs/${job.id}/layout.svg`, tenFile("png"));
  for (const [id, href, ten] of [["taiJson", `/api/jobs/${job.id}/output.json`, tenFile("json")],
                                 ["taiSvg", `/api/jobs/${job.id}/layout.svg`, tenFile("svg")]]) {
    const a = $(id);
    a.classList.toggle("disabled", !coKetQua);
    a.setAttribute("aria-disabled", String(!coKetQua));
    if (coKetQua) { a.href = href; a.download = ten; } else { a.removeAttribute("href"); }
  }
  renderStats(kq);
  markHistory();
}

function renderStats(kq) {
  const tb = $("bangPhanTich");
  if (!kq) {
    tb.replaceChildren(el("tbody", {}, el("tr", {}, el("td", { class: "empty" }, "Chưa có số liệu"))));
    return;
  }
  const body = el("tbody");
  let nhom = null;
  for (const r of kq.bang) {
    if (r.nhom !== nhom) {
      nhom = r.nhom;
      body.append(el("tr", { class: "nhom" }, el("td", { colspan: 3 }, nhom)));
    }
    const gt = r.trang_thai === "tot" || r.trang_thai === "xau"
      ? el("span", { class: "pill " + r.trang_thai }, r.gia_tri) : r.gia_tri;
    body.append(el("tr", { class: r.trang_thai === "chinh" ? "chinh" : "" },
      el("td", { class: "ten" }, r.ten), el("td", { class: "gia-tri" }, gt),
      el("td", { class: "ghi-chu" }, r.ghi_chu)));
  }
  tb.replaceChildren(body);
}

async function downloadPng(svgUrl, filename) {
  const svgText = await (await fetch(svgUrl)).text();
  const url = URL.createObjectURL(new Blob([svgText], { type: "image/svg+xml" }));
  const img = new Image();
  img.onload = () => {
    const k = 2; // ảnh PNG gấp đôi cỡ SVG cho nét
    const c = $("canvasPng");
    c.width = img.naturalWidth * k;
    c.height = img.naturalHeight * k;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.drawImage(img, 0, 0, c.width, c.height);
    URL.revokeObjectURL(url);
    c.toBlob((b) => {
      const a = el("a", { href: URL.createObjectURL(b), download: filename });
      document.body.append(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    }, "image/png");
  };
  img.src = url;
}

// ---------------------------------------------------------------- lịch sử
async function refreshHistory() {
  const list = await api("/api/jobs").catch(() => []);
  const cols = S.config.lich_su_cot;
  const head = el("thead", {}, el("tr", {}, ...cols.map((c) => el("th", {}, c.ten)), el("th", {}, "Trạng thái")));
  const body = el("tbody");
  for (const j of list) {
    body.append(el("tr", { "data-id": j.id, onclick: () => openJob(j.id) },
      ...cols.map((c) => el("td", { class: c.key === "n" ? "so-bo" : "" }, j.cot[c.key] ?? "—")),
      el("td", {}, el("span", { class: "st " + j.trang_thai, title: j.loi || "" }, TEN_TRANG_THAI[j.trang_thai]))));
  }
  if (!list.length) body.append(el("tr", {}, el("td", { colspan: cols.length + 1, class: "empty" }, "Chưa có lần chạy nào")));
  $("bangLichSu").replaceChildren(head, body);
  markHistory();
  const dangChay = list.filter((j) => j.trang_thai === "chay" || j.trang_thai === "cho").length;
  $("trangThaiChung").textContent = dangChay ? `${dangChay} lần chạy đang chờ/chạy` : `${list.length} lần chạy đã lưu`;
  return list;
}

function markHistory() {
  document.querySelectorAll("#bangLichSu tbody tr").forEach((tr) => {
    tr.classList.toggle("chon", tr.dataset.id === S.viewJob);
  });
}

async function openJob(id) {
  const job = await api(`/api/jobs/${id}`);
  if (job.trang_thai === "cho" || job.trang_thai === "chay") {
    S.activeJob = id;
    poll();
  }
  showJob(job);
}

// ---------------------------------------------------------------- cột trái cuộn độc lập
/** Gắn class khuat-tren / khuat-duoi lên cột trái để CSS hiện bóng khi còn nội dung bị khuất. */
function theoDoiCuonCotTrai() {
  const khung = document.querySelector(".panel-scroll");
  const panel = khung.parentElement;
  const cap = () => {
    panel.classList.toggle("khuat-tren", khung.scrollTop > 2);
    panel.classList.toggle("khuat-duoi", khung.scrollTop + khung.clientHeight < khung.scrollHeight - 2);
  };
  khung.addEventListener("scroll", cap, { passive: true });
  // khung đổi cỡ (đổi cỡ cửa sổ, hiện tiến trình) hoặc nội dung đổi cỡ (ảnh xem trước tải xong…)
  const ro = new ResizeObserver(cap);
  ro.observe(khung);
  khung.querySelectorAll("section").forEach((s) => ro.observe(s));
}

// ---------------------------------------------------------------- tab Hướng dẫn
/** Điền bảng phiên bản và tham số của tab Hướng dẫn từ /api/config, để hướng dẫn luôn khớp config.py. */
function renderHuongDan() {
  $("hdPhienBan").replaceChildren(...S.config.versions.map((v, i) => el("tr", {},
    el("td", {}, i + 1),
    el("td", {}, el("b", {}, v.ten), el("div", { class: "muted small" }, v.mo_ta)),
    el("td", {}, v.luong),
    el("td", {}, v.gioi_han_goc === null ? "Xoay tự do" : `≤ ${v.gioi_han_goc}°`),
    el("td", { class: "small" }, v.so_lieu || "—"))));
  $("hdThamSo").replaceChildren(...S.config.params.map((p) => el("tr", {},
    el("td", {}, el("b", {}, p.ten)),
    el("td", {}, `${p.mac_dinh} ${p.don_vi}`),
    el("td", {}, `${p.min}–${p.max} ${p.don_vi}`),
    el("td", { class: "small" }, p.goi_y || ""))));
}

// ---------------------------------------------------------------- khởi động
async function init() {
  theoDoiCuonCotTrai();
  S.config = await api("/api/config");
  S.inputs = await api("/api/inputs");
  S.versionId = S.config.versions[0]?.id;
  S.inputId = S.inputs[0]?.id;
  renderVersions();
  renderInputs();
  renderParams();
  renderHuongDan();
  $("chonDe").addEventListener("change", (e) => { S.inputId = e.target.value; showInputInfo(); });
  $("taiDe").addEventListener("change", (e) => { if (e.target.files[0]) uploadInput(e.target.files[0]); });
  $("nutChay").addEventListener("click", run);
  $("nutHuy").addEventListener("click", cancel);

  const list = await refreshHistory();
  const dang = list.find((j) => j.trang_thai === "chay" || j.trang_thai === "cho");
  if (dang) { S.activeJob = dang.id; poll(); }
  const xong = list.find((j) => j.trang_thai === "xong");
  if (xong) openJob(xong.id);
}

init().catch((e) => alertBox("Không tải được cấu hình: " + e.message));
