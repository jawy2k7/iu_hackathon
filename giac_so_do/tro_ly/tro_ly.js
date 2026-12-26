// Khung chat của trợ lý AI. Không sửa app.js: nghe kết quả /api/plan bằng cách bọc fetch để biết đơn nào đang mở.
(() => {
  "use strict";
  const phien = []; // các lần tính trong cửa sổ này, lần đang mở đứng cuối
  const cuaSo = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  const GOI_Y = {
    chua: ["Phần mềm này làm được gì?", "Hướng dẫn tôi chạy một đơn", "Ba chế độ hướng khác nhau ra sao?"],
    co: ["Tóm tắt kết quả giúp tôi", "Vì sao hiệu suất chỉ được chừng này?", "Sơ đồ nào tốn vải nhất?", "Làm sao để bớt vải?"],
  };
  const ghiLai = "nhatKy" in document.currentScript.dataset; // máy chủ đang bật chế độ ghi câu hỏi
  let dangHoi = false;

  const goc = window.fetch.bind(window);
  window.fetch = async (...a) => {
    const r = await goc(...a);
    const url = new URL(typeof a[0] === "string" ? a[0] : a[0].url, location.href);
    if (url.pathname === "/api/plan" && r.ok) {
      r.clone().json().then((d) => {
        if (!d.session_id) return;
        phien.push(d.session_id);
        if (tin.childElementCount > 1) ghiChu("Đã có kết quả mới. Từ giờ trợ lý trả lời theo kết quả này.");
        veGoiY();
      }).catch(() => {});
    }
    return r;
  };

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
    try {
      const r = await goc("/api/tro-ly", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ hoi: chu, cua_so: cuaSo, phien: phien.slice(-5) }) });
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
  khung.addEventListener("keydown", (e) => { if (e.key === "Escape") mo(false); });
  nhap.onsubmit = (e) => { e.preventDefault(); const c = o.value; if (!dangHoi) { o.value = ""; hoi(c); } };
  o.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); nhap.requestSubmit(); } });
  tin.append(the("div", "tl-dap", "Chào bạn, mình là trợ lý AI. Mình giải thích kết quả đang mở và cách dùng trang này."));
  veGoiY();
})();
