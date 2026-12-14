import { test } from "node:test";
import assert from "node:assert/strict";
import { checkFiles, parseInput, transform, is, rs, Ft } from "../web_checker.mjs";
import { loadInput, place, gridLayout } from "./helpers.mjs";

const SQ = (id, s, q = 1) => ({ id, quantity: q, vertices: [[0, 0], [s, 0], [s, s], [0, s]] });
const inp = (pieces, extra = {}) => JSON.stringify({ L: 6000, W: 1500, pieces, ...extra });
const codes = (r) => [...new Set(r.errors.map((e) => e.code))];

test("valid hand layout of 1 kit of set_000000", () => {
  const text = loadInput("data/train/set_000000.json");
  const { out } = gridLayout(text, 1);
  const r = checkFiles(text, out);
  assert.equal(r.valid, true, JSON.stringify(r.errors.slice(0, 3)));
  assert.equal(r.n, 1);
});

test("two kits of set_000000 → n=2, WA = LW - 2A", () => {
  const text = loadInput("data/train/set_000000.json");
  const { out } = gridLayout(text, 2);
  const r = checkFiles(text, out);
  assert.equal(r.valid, true);
  assert.equal(r.n, 2);
  assert.ok(Math.abs(r.WA - (6000 * 1500 - 2 * r.A)) < 1e-6);
});

// two 100x100 squares side by side with given gap (x of second = 100 + gap since R-box == bbox at rot 0? no: use vertices)
function twoSquares(gap) {
  const text = inp([SQ("A", 100, 2)]);
  const pre = parseInput(text);
  // At rot 0 the square's bbox is [x+R-50, x+R+50]; R = 50√2.
  const R = 50 * Math.SQRT2;
  const off = R - 50;
  const out = { placements: [
    place(pre, "A", 0, 0, 10 - off, 10 - off),
    place(pre, "A", 0, 0, 10 + 100 + gap - off, 10 - off),
  ] };
  return checkFiles(text, out);
}
test("gap 0.9 mm → GAP_VIOLATION", () => {
  const r = twoSquares(0.9);
  assert.equal(r.valid, false);
  assert.deepEqual(codes(r), ["GAP_VIOLATION"]);
  assert.equal(r.n, 0);
});
test("gap 1.0001 mm → valid", () => assert.equal(twoSquares(1.0001).valid, true));
test("gap 0.99999 mm → valid within web tolerance 1e-6? (1-1e-6 threshold)", () => {
  // web: violation iff dist + 1e-10 < g - 1e-6
  assert.equal(twoSquares(1 - 2e-6).valid, false);
});

function squareAt(x0, y0) {
  const text = inp([SQ("A", 100)]);
  const pre = parseInput(text);
  const off = 50 * Math.SQRT2 - 50;
  return checkFiles(text, { placements: [place(pre, "A", 0, 0, x0 - off, y0 - off)] });
}
test("piece sticking out 0.01 mm → OUT_OF_SHEET", () => {
  const r = squareAt(-0.01, 10);
  assert.deepEqual(codes(r), ["OUT_OF_SHEET"]);
  assert.deepEqual(codes(squareAt(5900.01, 10)), ["OUT_OF_SHEET"]);
  assert.deepEqual(codes(squareAt(10, 1400.01)), ["OUT_OF_SHEET"]);
});
test("piece touching sheet edges exactly → valid", () => {
  assert.equal(squareAt(0, 0).valid, true);
  assert.equal(squareAt(5900, 1400).valid, true);
});

test("missing piece in kit → INCOMPLETE_KIT; negative set_id rejected", () => {
  const text = inp([SQ("A", 100, 2), SQ("B", 50)]);
  const pre = parseInput(text);
  const out = { placements: [place(pre, "A", 0, 0, 0, 0), place(pre, "B", 0, 0, 300, 0)] };
  const r = checkFiles(text, out);
  assert.deepEqual(codes(r), ["INCOMPLETE_KIT"]);
  const neg = { placements: [place(pre, "A", -1, 0, 0, 0), place(pre, "A", -1, 0, 200, 0), place(pre, "B", -1, 0, 400, 0)] };
  const r2 = checkFiles(text, neg);
  assert.equal(r2.valid, false);
});

test("rotation 360 → BAD_ROTATION; 37.3° via rotation/x/y parsed exactly", () => {
  const text = inp([SQ("A", 100)]);
  const pre = parseInput(text);
  const bad = { placements: [{ set_id: 0, piece_id: "A", rotation: 360, x: 100, y: 100 }] };
  assert.deepEqual(codes(checkFiles(text, bad)), ["BAD_ROTATION"]);
  const ok = { placements: [place(pre, "A", 0, 37.3, 100, 100)] };
  const r = checkFiles(text, ok);
  assert.equal(r.valid, true);
  const p = pre.pieces[0];
  const parsed = rs(p, ok.placements[0]);
  assert.deepEqual(parsed, { rotation: 37.3, x: 100, y: 100 });
});

test("vertices-only at 90° infers rotation; at 37.3° without rotation → import fails", () => {
  const text = inp([{ id: "A", quantity: 1, vertices: [[0, 0], [200, 0], [200, 50], [0, 80]] }]);
  const pre = parseInput(text);
  const p = pre.pieces[0];
  const v90 = place(pre, "A", 0, 90, 100.25, 200.5, { noPose: true });
  assert.deepEqual(rs(p, v90), { rotation: 90, x: 100.25, y: 200.5 });
  assert.equal(checkFiles(text, { placements: [v90] }).valid, true);
  const v37 = place(pre, "A", 0, 37.3, 100, 200, { noPose: true });
  assert.equal(rs(p, v37), null);
  const r = checkFiles(text, { placements: [v37] });
  assert.equal(r.valid, false);
  assert.deepEqual(codes(r), ["PARSE_ERROR"]);
});

test("circle: centre at distance r+1 from polygon → valid; r+0.9 → GAP_VIOLATION", () => {
  const text = inp([SQ("S", 100), { id: "C", quantity: 1, radius: 50 }]);
  const pre = parseInput(text);
  const off = 50 * Math.SQRT2 - 50;
  const sq = place(pre, "S", 0, 0, 0 - off, 0 - off); // square occupies [0,100]^2
  const mk = (d) => ({ set_id: 0, piece_id: "C", center: [100 + d, 50] });
  assert.equal(checkFiles(text, { placements: [sq, mk(51)] }).valid, true);
  const r = checkFiles(text, { placements: [sq, mk(50.9)] });
  assert.deepEqual(codes(r), ["GAP_VIOLATION"]);
});

test("piece_id 'A' (label) and 'A1' (displayCode+index) both matched by is()", () => {
  const text = inp([SQ("piece0", 10), SQ("piece1", 10)]);
  const pre = parseInput(text, "set.json");
  assert.equal(is(pre, undefined, "piece0").label, "piece0");
  assert.equal(is(pre, undefined, "A1").label, "piece0");
  assert.equal(is(pre, undefined, "B7").label, "piece1");
  assert.equal(is(pre, undefined, "C1"), null);
  const t2 = inp([SQ("A", 10), SQ("B", 10)]);
  const p2 = parseInput(t2);
  assert.equal(is(p2, undefined, "A").label, "A");
  assert.equal(is(p2, undefined, "A1").label, "A");
  assert.equal(is(p2, undefined, "B2").label, "B");
});

test("unknown piece_id → rejected", () => {
  const text = inp([SQ("A", 10)]);
  const r = checkFiles(text, { placements: [{ set_id: 0, piece_id: "Z", rotation: 0, x: 0, y: 0 }] });
  assert.equal(r.valid, false);
});

test("overlapping pieces → GAP_VIOLATION", () => {
  const text = inp([SQ("A", 100, 2)]);
  const pre = parseInput(text);
  const r = checkFiles(text, { placements: [place(pre, "A", 0, 0, 0, 0), place(pre, "A", 0, 45, 30, 30)] });
  assert.deepEqual(codes(r), ["GAP_VIOLATION"]);
});

test("empty placements → valid n=0", () => {
  const r = checkFiles(inp([SQ("A", 10)]), { placements: [] });
  assert.equal(r.valid, true);
  assert.equal(r.n, 0);
});

test("web quirk: exactly parallel edges with overlapping bboxes count as intersecting", async () => {
  const { cn, ln } = await import("../web_checker.mjs");
  const A = [[0.5, 0.25], [100.5, 0.25], [130.5, 10.25], [30.5, 10.25]]; // non-integer → float path
  const B = A.map(([x, y]) => [x + 105, y]); // B's left edge ∥ A's right edge, true distance 5·10/√1000 ≈ 1.58 mm
  assert.equal(cn(A, B), true); // web reports intersection (bbox-only test for parallel segments)
  assert.equal(ln(A, B, 1 - 1e-6), false);
  const Bt = B.map(([x, y]) => [x + 1e-7 * y, y]); // break exact parallelism → correct answer
  assert.equal(cn(A, Bt), false);
  assert.equal(ln(A, Bt, 1 - 1e-6), true);
});

test("piece_ref: web upload renames pieces to A, B, C…; ref must resolve to the same piece", async () => {
  const { webUploadPreset } = await import("../web_checker.mjs");
  const text = loadInput("data/train/set_000000.json");
  const web = webUploadPreset(text, "set_000000.json");
  assert.deepEqual(web.pieces.slice(0, 3).map((p) => p.id), ["set_000000.json::A", "set_000000.json::B", "set_000000.json::C"]);
  // original id is unknown on the web after upload (what the live site reported for the samples)
  assert.equal(is(web, undefined, "piece0"), null);
  const { out } = gridLayout(text, 1);
  const codeOf = (id) => String.fromCharCode(65 + Number(id.replace("piece", "")));
  const good = { placements: out.placements.map((p) => ({ ...p, piece_ref: `set_000000.json::${codeOf(p.piece_id)}` })) };
  const r = checkFiles(text, good, "set_000000.json");
  assert.equal(r.valid, true);
  assert.equal(r.n, 1);
  // wrong letter → rejected
  const bad = structuredClone(good);
  bad.placements[0].piece_ref = "set_000000.json::B";
  assert.deepEqual(codes(checkFiles(text, bad, "set_000000.json")), ["PARSE_ERROR"]);
  // wrong file name (would not exist on the web) → rejected
  const badName = structuredClone(good);
  badName.placements.forEach((p) => (p.piece_ref = p.piece_ref.replace("set_000000.json", "x.json")));
  assert.deepEqual(codes(checkFiles(text, badName, "set_000000.json")), ["PARSE_ERROR"]);
});
