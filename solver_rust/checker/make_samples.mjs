#!/usr/bin/env node
// Generates checker/samples/*.json for manual submission to the web checker (input: data/train/set_000000.json).
import { readFileSync, writeFileSync } from "node:fs";
import { parseInput, transform, sn, checkFiles, displayCode } from "./web_checker.mjs";
const root = new URL("../", import.meta.url).pathname;
const inText = readFileSync(root + "data/train/set_000000.json", "utf8");
const pre = parseInput(inText);
// 2 kits on a grid of 2R squares; every 3rd piece rotated 37.3° (needs rotation/x/y)
function build(style) {
  const placements = [];
  let cx = 0, cy = 0, rowH = 0, j = 0;
  for (let k = 0; k < 2; k++) {
    const counter = new Map();
    pre.pieces.forEach((p, idx) => {
      for (let c = 0; c < p.count; c++, j++) {
        const R = sn(p.polygon).radius;
        if (cx + 2 * R > pre.sheetL) { cx = 0; cy += rowH + 2; rowH = 0; }
        const rot = j % 3 === 0 ? 37.3 : (j % 3 === 1 ? 90 : 0);
        const key = `${k}|${p.label}`; const f = (counter.get(key) ?? 0) + 1; counter.set(key, f);
        const o = { set_id: k, piece_id: style === "indexed" ? `${displayCode(idx)}${f}` : p.label };
        if (style !== "vertices-only-axis") { o.rotation = rot; o.x = cx; o.y = cy; }
        o.vertices = transform(p.polygon, rot, cx, cy).map(([a, b]) => [+a.toFixed(12), +b.toFixed(12)]);
        if (style === "pose-only") delete o.vertices;
        placements.push(o);
        cx += 2 * R + 2; rowH = Math.max(rowH, 2 * R);
      }
    });
  }
  return { placements };
}
for (const [name, style] of [["original_id", "original"], ["indexed_id", "indexed"], ["pose_only", "pose-only"]]) {
  const out = build(style);
  const r = checkFiles(inText, out);
  if (!r.valid) throw new Error(name + " invalid: " + JSON.stringify(r.errors.slice(0, 2)));
  writeFileSync(`${root}checker/samples/set_000000_${name}.json`, JSON.stringify(out, null, 1));
  console.log(name, "valid", r.n, "pieces", out.placements.length);
}
