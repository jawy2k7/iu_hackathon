// Tab "Thuật toán": trình chiếu từng bước của thuật toán chính, kèm hình vẽ từ lần chạy thật.
// Nội dung nằm ở /static/thuat-toan/noi-dung.json; sửa chữ hoặc thêm trang không cần sửa file này.
// Dùng lại $, el, S, renderInputs của app.js (nạp trước file này).
"use strict";

const TT = { noiDung: null, trang: 0, dangTai: null, cheDo: "hoat", hc: null };   // cheDo: "hoat" (hoạt cảnh) | "hinh"
const TT_HINH = "/static/thuat-toan/";

/** Tải nội dung một lần, khi tab được mở lần đầu. */
function ttTaiNoiDung() {
  if (!TT.dangTai) {
    TT.dangTai = fetch(TT_HINH + "noi-dung.json")
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((nd) => {
        TT.noiDung = nd;
        $("ttTieuDe").textContent = nd.tieu_de || "";
        ttVeMucLuc();
        // tải sẵn hình các trang để chuyển trang khi thuyết trình không phải chờ
        nd.trang.forEach((t) => { if (t.hinh) new Image().src = TT_HINH + t.hinh; });
      });
  }
  return TT.dangTai;
}

function ttVeMucLuc() {
  $("ttMucLuc").replaceChildren(...TT.noiDung.trang.map((t, i) => el("li", {},
    el("button", { class: "tt-muc-nut", "data-i": i, onclick: () => ttDiToi(i) },
      el("span", { class: "tt-muc-buoc" }, t.buoc), el("span", {}, t.tieu_de)))));
}

/** Vẽ trang thứ i (đếm từ 0). */
function ttVeTrang(i) {
  const ds = TT.noiDung.trang;
  TT.trang = Math.max(0, Math.min(ds.length - 1, i));
  const t = ds[TT.trang];

  TT.hc?.huy();
  TT.hc = null;
  const coHC = Boolean(t.hoat_canh);
  const hoat = coHC && TT.cheDo === "hoat";
  const boCuc = hoat ? (t.bo_cuc_hoat_canh || "doc") : t.bo_cuc;

  const chu = el("div", { class: "tt-chu" },
    el("ul", { class: "tt-y" }, t.y.map((y, i) => el("li", { style: `--i:${i}` }, y))),
    t.so_lieu ? el("div", { class: "tt-so-lieu" }, t.so_lieu.map(([gt, nhan], i) =>
      el("div", { class: "tt-o", style: `--i:${i + t.y.length}` }, el("div", { class: "gt" }, gt), el("div", { class: "nhan" }, nhan)))) : null);

  const phan = [chu];
  if (t.bang) {
    phan.push(el("div", { class: "table-scroll" }, el("table", { class: "tt-bang" },
      el("thead", {}, el("tr", {}, t.bang.cot.map((c) => el("th", {}, c)))),
      el("tbody", {}, t.bang.dong.map((d, k) => el("tr", { class: k === t.bang.dong_nhan ? "nhan" : null },
        d.map((c) => el("td", {}, c))))))));
  }
  const chuyen = coHC ? el("div", { class: "tt-chuyen", role: "group", "aria-label": "Cách xem" },
    el("button", { class: hoat ? "chon" : "", "aria-pressed": String(hoat), onclick: () => ttCheDo("hoat") }, "▶ Hoạt cảnh"),
    el("button", { class: hoat ? "" : "chon", "aria-pressed": String(!hoat), onclick: () => ttCheDo("hinh") }, "Hình tĩnh")) : null;
  if (hoat) {
    const khungHC = el("div", { class: "hc" });
    phan.push(el("figure", { class: "tt-hinh tt-hc" }, chuyen, khungHC));
    const trangNay = TT.trang;
    hcGan(khungHC, t.hoat_canh)
      .then((x) => { if (x && TT.trang === trangNay && khungHC.isConnected) TT.hc = x; else x?.huy(); })
      .catch((e) => khungHC.replaceChildren(el("p", { class: "error" }, "Không tải được hoạt cảnh: " + e.message)));
  } else if (t.hinh) {
    const src = TT_HINH + t.hinh;
    phan.push(el("figure", { class: "tt-hinh" }, chuyen,
      el("img", { src, alt: t.tieu_de, title: "Bấm để mở hình cỡ lớn ở tab mới",
                  onclick: () => window.open(src, "_blank", "noopener") }),
      t.chu_thich ? el("figcaption", {}, t.chu_thich) : null));
  }
  if (t.thu_de) {
    phan.push(el("div", { class: "tt-thu" },
      el("button", { class: "btn btn-primary", onclick: () => ttThuDe(t.thu_de) },
        `Chạy thử đề ${t.thu_de.split("/").pop()} ở tab demo →`)));
  }

  $("ttTrang").replaceChildren(
    el("header", { class: "tt-dau" },
      el("span", { class: "tt-buoc" }, t.buoc), el("h2", { class: "tt-tieu-de" }, t.tieu_de)),
    el("div", { class: "tt-than " + (boCuc === "ngang" ? "ngang" : "doc") }, phan));
  $("ttTrang").scrollTop = 0;

  $("ttSoTrang").textContent = `${TT.trang + 1} / ${ds.length}`;
  $("ttTruoc").disabled = TT.trang === 0;
  $("ttSau").disabled = TT.trang === ds.length - 1;
  document.querySelectorAll(".tt-muc-nut").forEach((b) => {
    const dung = Number(b.dataset.i) === TT.trang;
    b.classList.toggle("chon", dung);
    if (dung) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
  });
}

/** Đổi trang và ghi số trang lên địa chỉ (tải lại trang vẫn ở đúng chỗ, không thêm lịch sử trình duyệt). */
function ttDiToi(i) {
  ttVeTrang(i);
  history.replaceState(null, "", `#thuat-toan/${TT.trang + 1}`);
}

/** Đổi cách xem hình (hoạt cảnh hay hình tĩnh); giữ lựa chọn cho các trang sau. */
function ttCheDo(cheDo) {
  TT.cheDo = cheDo;
  ttVeTrang(TT.trang);
}

/** Chọn đề ở tab demo rồi chuyển sang đó, để chạy lại đúng đề vừa trình bày. */
function ttThuDe(id) {
  if (S.inputs.some((x) => x.id === id)) {
    S.inputId = id;
    renderInputs();
  }
  location.hash = "#demo";
  window.scrollTo(0, 0);
}

function ttToanManHinh() {
  if (document.fullscreenElement) document.exitFullscreen();
  else $("ttKhung").requestFullscreen?.().catch(() => {});
}

/** Hiện tab theo địa chỉ: #thuat-toan[/số trang], #huong-dan[/mục] hoặc mặc định là tab demo. */
async function ttTheoDiaChi() {
  const m = location.hash.match(/^#thuat-toan(?:\/(\d+))?$/);
  const hd = location.hash.match(/^#huong-dan(?:\/([\w-]+))?$/);
  const tab = m ? "thuat-toan" : hd ? "huong-dan" : "demo";
  $("tabDemo").hidden = tab !== "demo";
  $("tabThuatToan").hidden = tab !== "thuat-toan";
  $("tabHuongDan").hidden = tab !== "huong-dan";
  document.querySelectorAll(".tabs .tab").forEach((a) => {
    const chon = a.dataset.tab === tab;
    a.classList.toggle("chon", chon);
    a.setAttribute("aria-selected", String(chon));
  });
  if (tab !== "thuat-toan") { TT.hc?.huy(); TT.hc = null; }
  if (tab === "huong-dan") {
    const muc = hd[1] && document.getElementById("hd-" + hd[1]);
    if (muc) muc.scrollIntoView({ block: "start" });
    else window.scrollTo(0, 0);
    document.querySelectorAll(".hd-nav a").forEach((a) => {
      a.classList.toggle("chon", a.getAttribute("href") === `#huong-dan/${hd[1]}`);
    });
  }
  if (tab !== "thuat-toan") return;
  try {
    await ttTaiNoiDung();
    ttVeTrang(m[1] ? Number(m[1]) - 1 : TT.trang);
  } catch (e) {
    $("ttTrang").replaceChildren(el("p", { class: "error" }, "Không tải được nội dung thuật toán: " + e.message));
  }
}

function ttPhim(e) {
  if ($("tabThuatToan").hidden || !TT.noiDung) return;
  if (e.target.closest("input, select, textarea") || e.altKey || e.ctrlKey || e.metaKey) return;
  const tiep = ["ArrowRight", "PageDown", " "], lui = ["ArrowLeft", "PageUp"];
  if (tiep.includes(e.key)) ttDiToi(TT.trang + 1);
  else if (lui.includes(e.key)) ttDiToi(TT.trang - 1);
  else if (e.key === "Home") ttDiToi(0);
  else if (e.key === "End") ttDiToi(TT.noiDung.trang.length - 1);
  else if (e.key === "f" || e.key === "F") ttToanManHinh();
  else if ((e.key === "r" || e.key === "R") && TT.hc) TT.hc.tuaDen(0);
  else if ((e.key === "k" || e.key === "K") && TT.hc) TT.hc.batTat();
  else return;
  e.preventDefault();
}

$("ttTruoc").addEventListener("click", () => ttDiToi(TT.trang - 1));
$("ttSau").addEventListener("click", () => ttDiToi(TT.trang + 1));
$("ttToanManHinh").addEventListener("click", ttToanManHinh);
document.addEventListener("fullscreenchange", () => {
  $("ttToanManHinh").textContent = document.fullscreenElement ? "✕ Thoát toàn màn hình" : "⛶ Toàn màn hình";
});
document.addEventListener("keydown", ttPhim);
window.addEventListener("hashchange", ttTheoDiaChi);
ttTheoDiaChi();
