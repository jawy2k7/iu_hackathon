// Khung chat của trợ lý AI. Không sửa app.js: nghe kết quả /api/plan bằng cách bọc fetch để biết đơn nào đang mở.
(() => {
  "use strict";
  const phien = []; // các lần tính trong cửa sổ này, lần đang mở đứng cuối
  const cuaSo = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  const GOI_Y = {
    chua: ["Phần mềm này làm được gì?", "Hướng dẫn tôi chạy một đơn", "Đã thử trên bao nhiêu đơn, kết quả ra sao?", "Thuật toán xếp hoạt động thế nào?", "Hiệu suất tối đa được bao nhiêu?"],
    co: ["Tóm tắt kết quả giúp tôi", "Vì sao hiệu suất chỉ được chừng này?", "Làm sao để bớt vải?", "Thuật toán ra kết quả này thế nào?", "Kết quả này đáng tin tới đâu?"],
  };
  const ghiLai = "nhatKy" in document.currentScript.dataset; // máy chủ đang bật chế độ ghi câu hỏi
  let dangHoi = false;

  const duongTam = "duongTam" in document.currentScript.dataset; // đang mở qua đường dẫn tạm: hay ngắt, và giới hạn 100 giây mỗi yêu cầu
  const VIEC_LAU = ["/api/plan", "/api/pareto", "/api/precosting", "/api/pin-renest", "/api/optimize-marker", "/api/plan/multi-roll", "/api/plan/multi-fabric", "/api/shadow-compare"];
  const nghi = (ms) => new Promise((r) => setTimeout(r, ms));
  const fetchGoc = window.fetch.bind(window);

  // Khi máy chủ mở lại (vài giây), đường dẫn tạm trả về trang HTML báo lỗi: chờ rồi gọi lại
  async function goc(url, opt) {
    if (!duongTam || !new URL(url.url || url, location.href).pathname.startsWith("/api/")) return fetchGoc(url, opt);
    for (let lan = 0; ; lan++) {
      const r = await fetchGoc(url, opt).catch((e) => { if (lan >= 9 || opt?.signal?.aborted) throw e; });
      if (r && !(r.status >= 500 && (r.headers.get("content-type") || "").includes("text/html"))) return r;
      if (lan >= 9) return new Response(JSON.stringify({ loi: "Máy chủ demo chưa trả lời. Bạn chờ khoảng 1 phút rồi thử lại." }), { status: 503, headers: { "Content-Type": "application/json" } });
      await nghi(2000);
    }
  }
  const guiJson = (d) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) });

  // Lượt tính lâu: gửi việc, rồi hỏi lại tới khi xong. Máy chủ mở lại giữa chừng thì gửi lại việc đó
  async function chayLau(duong, opt) {
    for (let lan = 0; lan < 3; lan++) {
      const nhan = await goc("/api/tro-ly/viec", guiJson({ duong, than: opt.body }));
      if (!nhan.ok) return nhan;
      const { viec } = await nhan.json();
      for (;;) {
        await nghi(1000);
        opt.signal?.throwIfAborted();
        const d = await (await goc(`/api/tro-ly/viec/${viec}`)).json();
        if (d.xong) return new Response(d.than, { status: d.ma, headers: { "Content-Type": "application/json" } });
        if (d.mat || d.loi) break;
      }
    }
    return new Response(JSON.stringify({ loi: "Máy chủ demo vừa mở lại nhiều lần. Bạn chạy lại giúp." }), { status: 503, headers: { "Content-Type": "application/json" } });
  }

  // Có kết quả của một lượt chạy mới, từ /api/plan hoặc từ lượt chạy nền /api/chay/<mã>
  function ketQuaMoi(ma) {
    if (!ma) return;
    phien.push(ma);
    moPA = { 0: ma };
    if (tin.childElementCount > 1) ghiChu("Đã có kết quả mới. Từ giờ trợ lý trả lời theo kết quả này.");
    veGoiY();
  }

  window.fetch = async (...a) => {
    const url = new URL(typeof a[0] === "string" ? a[0] : a[0].url, location.href);
    const lau = duongTam && VIEC_LAU.includes(url.pathname) && typeof a[1]?.body === "string";
    const r = await (lau ? chayLau(url.pathname, a[1]) : goc(...a));
    if (url.pathname === "/api/plan" && r.ok) {
      r.clone().json().then((d) => ketQuaMoi(d.session_id)).catch(() => {});
    }
    if (url.pathname.startsWith("/api/chay/") && r.ok) {
      r.clone().json().then((d) => { if (d.xong) ketQuaMoi(d.ket_qua?.session_id); }).catch(() => {});
    }
    if (url.pathname === "/api/phuong-an" && r.ok) {
      const so = JSON.parse(a[1].body).so;
      r.clone().json().then((d) => { moPA[so] = d.session_id; theoPA(); }).catch(() => {});
    }
    return r;
  };

  // Khung "Các phương án": mỗi phương án là một phiên riêng, trợ lý đọc đúng phương án đang mở
  let moPA = {};
  const khungPA = document.getElementById("phuong-an-ds");
  function theoPA() {
    const ma = window.GiacSoDo?.state?.sessionId || moPA[khungPA.querySelector('[aria-pressed="true"]')?.dataset.so];
    if (ma && phien.length) phien[phien.length - 1] = ma;
  }
  if (khungPA) {
    new MutationObserver(theoPA).observe(khungPA, { childList: true });
    GOI_Y.co.splice(1, 0, "Nên chọn phương án nào?");
  }

  const the = (ten, lop, chu) => {
    const e = document.createElement(ten);
    if (lop) e.className = lop;
    if (chu) e.textContent = chu;
    return e;
  };
  const nut = the("button", "tl-nut", "Hỏi trợ lý AI");
  nut.type = "button";
  const khung = the("section", "tl-khung");
  khung.hidden = true;
  khung.setAttribute("aria-label", "Trợ lý AI");
  const dau = the("div", "tl-dau");
  const tieuDe = the("div");
  tieuDe.append(the("h2", "", "Trợ lý AI"), the("p", "", "Bạn đang nói chuyện với AI, có thể sai. Trợ lý chỉ giải thích, không sửa đơn. Đừng nhập thông tin mật."));
  if (ghiLai) tieuDe.append(the("p", "", "Bản thử: câu hỏi và câu trả lời được ghi lại để sửa lỗi."));
  const dong = the("button", "", "×");
  dong.type = "button";
  dong.setAttribute("aria-label", "Đóng trợ lý");
  dau.append(tieuDe, dong);
  const tin = the("div", "tl-tin");
  tin.setAttribute("role", "log");
  tin.setAttribute("aria-live", "polite");
  const goiY = the("div", "tl-goi-y");
  const nhap = the("form", "tl-nhap");
  const o = the("textarea");
  o.maxLength = 500;
  o.placeholder = "Hỏi về đơn đang mở…";
  o.setAttribute("aria-label", "Câu hỏi");
  const gui = the("button", "", "Gửi");
  nhap.append(o, gui);
  khung.append(dau, tin, nhap);
  document.body.append(nut, khung);

  function cuon() { tin.scrollTop = tin.scrollHeight; }
  function ghiChu(chu) { tin.append(the("div", "tl-goc", chu)); cuon(); }
  function veGoiY() {
    goiY.replaceChildren(...GOI_Y[phien.length ? "co" : "chua"].map((c) => {
      const b = the("button", "", c);
      b.type = "button";
      b.onclick = () => hoi(c);
      return b;
    }));
    tin.append(goiY);
    cuon();
  }
  // Chỉ hiểu **đậm**, *nghiêng*, gạch đầu dòng và đánh số; mọi thứ khác là chữ thường nên không chèn được HTML
  function dong1(e, chu) {
    chu.replace(/`/g, "").split(/\*\*(.+?)\*\*/).forEach((x, i) => {
      if (i % 2) e.append(the("strong", "", x));
      else x.split(/\*(\S.*?)\*/).forEach((y, j) => e.append(j % 2 ? the("em", "", y) : y));
    });
    return e;
  }
  function doan(chu) {
    const ra = [];
    for (const d of chu.split("\n")) {
      const m = d.match(/^\s*(?:([-•*])|(\d+)[.)])\s+(.*)$/);
      if (!d.trim()) continue;
      if (!m) { ra.push(dong1(the("p"), d.replace(/^#+\s*/, ""))); continue; }
      const loai = m[1] ? "UL" : "OL";
      let ds = ra.at(-1);
      if (!ds || ds.tagName !== loai) { ds = the(loai); if (m[2]) ds.start = +m[2]; ra.push(ds); }
      ds.append(dong1(the("li", /^\s{2,}/.test(d) ? "tl-con" : ""), m[3]));
    }
    return ra;
  }

  async function hoi(chu) {
    chu = chu.trim();
    if (!chu || dangHoi) return;
    dangHoi = gui.disabled = true;
    goiY.remove();
    tin.querySelector(".tl-tiep")?.remove();
    tin.append(the("div", "tl-hoi", chu));
    const dap = the("div", "tl-dap", "Đang trả lời…");
    tin.append(dap);
    cuon();
    theoPA();
    try {
      const r = await goc("/api/tro-ly", guiJson({ hoi: chu, cua_so: cuaSo, phien: phien.slice(-5) }));
      const d = await r.json();
      if (!r.ok) throw new Error(d.loi || "Trợ lý chưa trả lời được.");
      dap.replaceChildren(...doan(d.tra_loi));
      if (d.so_lieu_goc.length) {
        const ct = the("details", "tl-goc");
        ct.open = d.du_phong;
        ct.append(the("summary", "", `Số liệu gốc · dựa trên: ${d.can_cu.join(", ")} · ${String(d.giay).replace(".", ",")} giây`));
        const b = the("table");
        for (const [k, v] of d.so_lieu_goc) { const h = b.insertRow(); h.insertCell().textContent = k; h.insertCell().textContent = v; }
        ct.append(b);
        dap.append(ct);
      } else if (d.can_cu.length) dap.append(the("div", "tl-goc", `Dựa trên: ${d.can_cu.join(", ")}`));
      const tiep = the("div", "tl-goi-y tl-tiep");
      for (const [nhan, cau] of [["Giải thích kỹ hơn", "Giải thích kỹ hơn câu trả lời vừa rồi"], ["Cho ví dụ", phien.length ? "Cho ví dụ bằng số liệu của đơn đang mở" : "Cho ví dụ dễ hiểu"]]) {
        const b = the("button", "", nhan);
        b.type = "button";
        b.onclick = () => hoi(cau);
        tiep.append(b);
      }
      tin.append(tiep);
    } catch (e) {
      dap.classList.add("loi");
      dap.textContent = e instanceof TypeError ? "Mất kết nối tới máy chủ. Bạn thử lại sau." : e.message;
    }
    dangHoi = gui.disabled = false;
    dap.previousElementSibling.scrollIntoView({ block: "start" }); // câu dài: đưa đầu câu trả lời vào tầm mắt
    o.focus({ preventScroll: true });
  }

  const mo = (co) => { khung.hidden = !co; nut.hidden = co; document.body.classList.toggle("tl-mo", co); (co ? o : nut).focus(); };
  nut.onclick = () => mo(true);
  dong.onclick = () => mo(false);
  khung.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); mo(false); } }); // chỉ đóng khung chat, không thoát toàn màn hình
  // Nút "Hỏi trợ lý" của trang phát sự kiện này. Đang mở bảng giới thiệu thì đóng nó trước, vì nó che khung chat.
  window.addEventListener("giac:open-chat", (e) => {
    e.preventDefault();
    if (e.detail?.source === "intro") document.getElementById("btn-close-intro")?.click();
    mo(true);
  });
  nhap.onsubmit = (e) => { e.preventDefault(); const c = o.value; if (!dangHoi) { o.value = ""; hoi(c); } };
  o.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); nhap.requestSubmit(); } });
  tin.append(the("div", "tl-dap", "Chào bạn, mình là trợ lý AI. Mình giải thích kết quả đang mở và cách dùng trang này."));
  veGoiY();

  // Người khác đang chạy thì lượt này phải chờ: nói rõ, để khỏi tưởng trang treo.
  const vuaLam = document.getElementById("chay-vua-lam");
  if (vuaLam) {
    const cho = the("p", "tl-cho-luot");
    cho.hidden = true;
    vuaLam.after(cho);
    setInterval(async () => {
      let n = 0;
      if (document.getElementById("khung-ket-qua")?.dataset.khu === "dang_chay" && vuaLam.textContent === "Đang chuẩn bị.") {
        try { n = (await (await fetch("/api/tro-ly/hang")).json()).luot_cho || 0; } catch { /* mất mạng thì trang chính tự báo */ }
      }
      cho.hidden = !n;
      cho.textContent = "Máy đang tính cho người khác. Lượt của bạn tự chạy ngay khi tới phiên.";
    }, 2000);
  }

  // Lối về trang hỏi vai trò, và mở đơn khách gửi (/ke-hoach?don=MÃ) như thể người dùng tự chọn file.
  document.querySelector(".topbar-actions")?.append(Object.assign(document.createElement("a"), { href: "/", className: "btn btn-sm btn-topbar", textContent: "Đổi vai trò" }));
  const thamSo = new URLSearchParams(location.search), don = thamSo.get("don"), oFile = document.getElementById("de-file");
  if (don && oFile) {
    fetch(`/api/xuong/de/${encodeURIComponent(don)}`).then(async (r) => {
      if (!r.ok) throw new Error((await r.json()).loi);
      const dt = new DataTransfer();
      dt.items.add(new File([await r.text()], `yeu_cau_${don}.json`, { type: "application/json" }));
      oFile.files = dt.files;
      oFile.dispatchEvent(new Event("change", { bubbles: true }));
      const huong = document.getElementById("de-huong");
      if (huong && thamSo.has("mot-chieu")) { huong.value = "mot_chieu"; huong.dispatchEvent(new Event("change", { bubbles: true })); }
    }).catch((e) => { mo(true); tin.append(the("div", "tl-dap", `Chưa mở được yêu cầu ${don}: ${e.message}`)); });
  }
})();
