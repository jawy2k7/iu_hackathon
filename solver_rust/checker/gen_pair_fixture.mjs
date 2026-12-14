#!/usr/bin/env node
// node checker/gen_pair_fixture.mjs <out.json> [n=10000] [seed=7]
// Random polygon pairs (train shapes, random float poses) with the web checker's verdicts:
// {a, b, inter: cn(a,b), dmin: min vertex-edge distance, gap1: ln(a,b,1-1e-6)} — used by Rust tests.
import { readFileSync, writeFileSync, readdirSync } from "node:fs";
import { ln, cn, st, transform } from "./web_checker.mjs";
const [out, nArg, seedArg] = process.argv.slice(2);
const N = +(nArg ?? 10000);
let s = BigInt(seedArg ?? 7);
const rnd = () => { s ^= s << 13n; s &= (1n << 64n) - 1n; s ^= s >> 7n; s ^= s << 17n; s &= (1n << 64n) - 1n; return Number(s >> 11n) / 2 ** 53; };
const root = new URL("../", import.meta.url).pathname;
const files = readdirSync(root + "data/train").filter((f) => f.endsWith(".json")).sort().slice(0, 100);
const pool = files.flatMap((f) => JSON.parse(readFileSync(root + "data/train/" + f, "utf8")).pieces.map((p) => p.vertices));
const dmin = (e, t) => {
  let b = Infinity;
  for (let r = 0; r < e.length; r++) for (let h = 0; h < t.length; h++) {
    const [o, a] = e[r], [c, m] = e[(r + 1) % e.length], [f, g] = t[h], [u, S] = t[(h + 1) % t.length];
    b = Math.min(b, st(o, a, f, g, u, S), st(f, g, o, a, c, m));
  }
  return Math.sqrt(b);
};
const cases = [];
for (let i = 0; i < N; i++) {
  const pa = pool[Math.floor(rnd() * pool.length)], pb = pool[Math.floor(rnd() * pool.length)];
  const a = transform(pa, rnd() * 360, 1000, 500);
  // place b, then pull it towards a by bisection on dmin to land near a random target distance
  const rb = rnd() * 360, ang = rnd() * 2 * Math.PI, target = rnd() < 0.5 ? 0.98 + rnd() * 0.04 : rnd() * 4 - 1;
  let lo = 0, hi = 3000;
  for (let it = 0; it < 50; it++) {
    const mid = (lo + hi) / 2;
    const b = transform(pb, rb, 1000 + mid * Math.cos(ang), 500 + mid * Math.sin(ang));
    const d = cn(a, b) ? -1 : dmin(a, b);
    if (d < target) lo = mid; else hi = mid;
  }
  const fin = rnd() < 0.15 ? Math.max(0, hi - rnd() * 5) : hi; // some overlapping cases
  const b = transform(pb, rb, 1000 + fin * Math.cos(ang), 500 + fin * Math.sin(ang));
  const inter = cn(a, b);
  cases.push({ a, b, inter, dmin: inter ? -1 : dmin(a, b), gap1: ln(a, b, 1 - 1e-6) });
}
writeFileSync(out, JSON.stringify(cases));
console.log(`wrote ${cases.length} cases`);
