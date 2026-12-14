// Entry so that `node --test checker/` (directory) runs every test file in checker/test/.
import { readdirSync } from "node:fs";
const dir = new URL("./", import.meta.url);
for (const f of readdirSync(dir).filter((f) => f.endsWith(".test.mjs")).sort()) await import(new URL(f, dir));
