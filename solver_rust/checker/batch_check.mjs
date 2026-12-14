#!/usr/bin/env node
// Batch mode: node checker/batch_check.mjs cases.json → prints JSON array of {valid,codes}
// cases.json = [{input:{...}, output:{...}}, ...]
import { readFileSync } from "node:fs";
import { checkFiles } from "./web_checker.mjs";
const cases = JSON.parse(readFileSync(process.argv[2], "utf8"));
const res = cases.map((c, i) => {
  const r = checkFiles(c.input, c.output, "case" + i);
  return { valid: r.valid, codes: [...new Set(r.errors.map((e) => e.code))] };
});
process.stdout.write(JSON.stringify(res));
