#!/usr/bin/env node
// Usage: node checker/check.mjs <input.json> <output.json> [--quiet]
import { readFileSync } from "node:fs";
import { basename } from "node:path";
import { checkFiles } from "./web_checker.mjs";

const args = process.argv.slice(2).filter((a) => !a.startsWith("--"));
if (args.length < 2) {
  console.error("usage: node checker/check.mjs <input.json> <output.json>");
  process.exit(2);
}
let res;
try {
  res = checkFiles(readFileSync(args[0], "utf8"), readFileSync(args[1], "utf8"), basename(args[0]));
} catch (e) {
  res = { valid: false, n: 0, A: 0, WA: 0, util: 0, errors: [{ code: "INPUT_ERROR", message: String(e.message ?? e) }] };
}
const errors = res.errors.map((e) => ({ code: e.code, message: e.message, placements: (e.placements ?? []).slice(0, 20) }));
const MAXE = 50;
console.log(JSON.stringify({ valid: res.valid, n: res.n, A: res.A, WA: res.WA, util: res.util,
  placed: res.placedPieces ?? 0, errors: errors.slice(0, MAXE), errorCount: errors.length }));
process.exit(res.valid ? 0 : 1);
