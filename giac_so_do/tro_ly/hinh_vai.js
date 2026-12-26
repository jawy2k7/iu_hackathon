// Vẽ vân vải minh họa cho từng loại, dùng khi xưởng chưa có ảnh thật. Vẽ bằng công thức nên không cần tải ảnh từ mạng.
'use strict';
const hinhVai = (() => {
  const R = 360, C = 210, nho = {};
  const nn = (x, y) => { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s); }; // số giả ngẫu nhiên cố định theo ô, 0..1
  const min = (x, y) => { // nhiễu mịn: nội suy giữa các ô
    const i = Math.floor(x), j = Math.floor(y), f = x - i, g = y - j, a = f * f * (3 - 2 * f), b = g * g * (3 - 2 * g);
    return (nn(i, j) * (1 - a) + nn(i + 1, j) * a) * (1 - b) + (nn(i, j + 1) * (1 - a) + nn(i + 1, j + 1) * a) * b;
  };
  const soi = (t) => Math.sin(Math.PI * (t - Math.floor(t))); // mặt cong của một sợi: giữa sáng, mép tối
  // Mỗi hàm trả [đỏ, lục, lam] của một điểm
  const VAN = {
    kaki(x, y) { const v = (x + y * 0.55) / 5, k = 0.8 + 0.2 * soi(v) + 0.07 * (nn(x, y) - 0.5) + 0.05 * (min(x / 3, y / 3) - 0.5); return [198 * k, 168 * k, 122 * k]; },
    jean(x, y) {
      const doc = Math.floor(x / 3), ngang = Math.floor(y / 3), trang = (doc + ngang * 2) % 3 === 0, s = 0.75 + 0.25 * soi(x / 3) * soi(y / 3 + 0.2), l = 0.82 + 0.36 * min(doc * 1.7, y / 45);
      return trang ? [150 * s * l, 168 * s * l, 196 * s * l] : [52 * s * l, 78 * s * l, 128 * s * l];
    },
    linen(x, y) {
      const a = x / 4 + 0.5 * min(x / 30, y / 60), b = y / 4 + 0.5 * min(x / 60, y / 30), len = (Math.floor(a) + Math.floor(b)) % 2 === 0;
      const day = len ? 0.8 + 0.35 * min(Math.floor(a) * 3.1, y / 26) : 0.8 + 0.35 * min(x / 26, Math.floor(b) * 3.1), k = (0.72 + 0.28 * soi(len ? a : b)) * day;
      return [214 * k, 203 * k, 180 * k];
    },
    thun(x, y) { const o = 9, dx = Math.abs((x % o) - o / 2), v = soi((y + dx * 1.5) / 7), k = 0.7 + 0.3 * v * (0.55 + 0.45 * Math.sin(Math.PI * Math.min(1, dx / (o / 2) * 1.15))) + 0.04 * (nn(x, y) - 0.5); return [208 * k * 1.08, 96 * k * 1.08, 92 * k * 1.08]; },
    kate(x, y) { const len = (Math.floor(x / 2) + Math.floor(y / 2)) % 2, k = 0.955 + 0.03 * len + 0.025 * (nn(x, y) - 0.5); return [178 * k, 206 * k, 230 * k]; },
    du(x, y) { const o = 24, keo = x % o < 2 || y % o < 2, k = (keo ? 1.13 : 0.98) + 0.02 * (nn(x, y) - 0.5) + 0.02 * ((x + y) % 2) + 0.12 * (min(x / 50, y / 34) - 0.5); return [38 * k, 122 * k, 112 * k]; },
    ni(x, y) { const k = 0.8 + 0.22 * min(x / 2.2 + 3 * min(x / 9, y / 9), y / 4) + 0.12 * min(x / 11, y / 11) + 0.1 * (nn(x, y) - 0.5); return [146 * k, 148 * k, 156 * k]; },
    nhung(x, y) { const o = 13, t = ((x + 0.8 * min(0, y / 30)) % o) / o, k = 0.42 + 0.66 * Math.pow(Math.sin(Math.PI * t), 0.75) + 0.12 * (min(x / 1.5, y / 5) - 0.5) + (t > 0.45 && t < 0.7 ? 0.05 : 0); return [138 * k, 82 * k, 52 * k]; },
  };
  const NEP = { kate: 0.09, du: 0.13, linen: 0.06, thun: 0.08, nhung: 0.07, ni: 0.05, kaki: 0.06, jean: 0.05 }; // vải mỏng rủ nhiều nếp hơn
  return (kieu) => {
    if (nho[kieu]) return nho[kieu];
    const c = document.createElement('canvas'); c.width = R; c.height = C;
    const g = c.getContext('2d'), a = g.createImageData(R, C), van = VAN[kieu] || VAN.kate, nep = NEP[kieu] || 0.1;
    for (let y = 0, i = 0; y < C; y++) for (let x = 0; x < R; x++, i += 4) {
      const s = 1 + nep * (Math.sin((x + 0.75 * y) / 34 + 0.7 * Math.sin(y / 60)) + 0.45 * Math.sin((x + 0.6 * y) / 15 + Math.sin(y / 45))), m = van(x, y);
      a.data[i] = m[0] * s; a.data[i + 1] = m[1] * s; a.data[i + 2] = m[2] * s; a.data[i + 3] = 255;
    }
    g.putImageData(a, 0, 0);
    return (nho[kieu] = c.toDataURL('image/jpeg', 0.86));
  };
})();
const anhVai = (v, lop = 'anh-vai') => tao('img', { class: lop, src: v.anh || hinhVai(v.kieu), alt: `${v.anh ? 'Ảnh' : 'Hình minh họa'} vải ${v.ten}` });
