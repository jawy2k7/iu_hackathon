#!/usr/bin/env node
// node checker/reformat.mjs <input.json> <output.json> --piece-id-style=original|indexed [-o out.json]
// Rewrites piece_id of an output file: original = id from the input ("A"), indexed = displayCode + counter
// per (set_id, piece) exactly like the web export ("A1","A2",…). Also normalises vertices to 12 decimals.
import { readFileSync, writeFileSync } from "node:fs";
import { parseInput, parseOutput, transform, displayCode } from "./web_checker.mjs";
const a = process.argv.slice(2);
const pos = a.filter((x) => !x.startsWith("-"));
const style = (a.find((x) => x.startsWith("--piece-id-style=")) ?? "--piece-id-style=original").split("=")[1];
const oi = a.indexOf("-o");
const pre = parseInput(readFileSync(pos[0], "utf8"));
const items = parseOutput(pre, JSON.parse(readFileSync(pos[1], "utf8")));
const cnt = new Map();
const placements = items.map((it) => {
  const idx = pre.pieces.findIndex((p) => p.id === it.piece);
  const p = pre.pieces[idx];
  const key = `${it.kit}|${it.piece}`; const f = (cnt.get(key) ?? 0) + 1; cnt.set(key, f);
  const o = { set_id: it.kit, piece_id: style === "indexed" ? `${displayCode(idx)}${f}` : p.label };
  if (p.circleRadius !== undefined) { o.center = [it.x + p.circleRadius, it.y + p.circleRadius]; return o; }
  o.rotation = it.rot; o.x = it.x; o.y = it.y;
  o.vertices = transform(p.polygon, it.rot, it.x, it.y).map(([x, y]) => [+x.toFixed(12), +y.toFixed(12)]);
  return o;
});
const txt = JSON.stringify({ placements });
if (oi >= 0) writeFileSync(a[oi + 1], txt); else process.stdout.write(txt);
