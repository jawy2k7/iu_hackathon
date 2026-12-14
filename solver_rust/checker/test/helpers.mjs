import { readFileSync } from "node:fs";
import { parseInput, transform, sn } from "../web_checker.mjs";

export const root = new URL("../../", import.meta.url).pathname;
export function loadInput(rel) { return readFileSync(root + rel, "utf8"); }

/** Output placement with both vertices and rotation/x/y (12 decimals). */
export function place(preset, origId, setId, rot, x, y, opts = {}) {
  const p = preset.pieces.find((q) => q.label === origId);
  const o = { set_id: setId, piece_id: opts.pieceId ?? origId };
  if (p.circleRadius !== undefined) {
    o.center = [x + p.circleRadius, y + p.circleRadius];
    return o;
  }
  if (!opts.noPose) { o.rotation = rot; o.x = x; o.y = y; }
  if (!opts.noVertices) o.vertices = transform(p.polygon, rot, x, y).map(([a, b]) => [+a.toFixed(12), +b.toFixed(12)]);
  return o;
}

/** Place `sets` full kits on a grid of 2R squares separated by `gap` (always valid if it fits). */
export function gridLayout(inputText, sets = 1, gap = 2) {
  const preset = parseInput(inputText);
  const placements = [];
  let cx = 0, cy = 0, rowH = 0;
  for (let k = 0; k < sets; k++)
    for (const p of preset.pieces)
      for (let c = 0; c < p.count; c++) {
        const R = p.circleRadius ?? sn(p.polygon).radius;
        if (cx + 2 * R > preset.sheetL) { cx = 0; cy += rowH + gap; rowH = 0; }
        placements.push(place(preset, p.label, k, 0, cx, cy));
        cx += 2 * R + gap; rowH = Math.max(rowH, 2 * R);
      }
  return { preset, out: { placements } };
}
