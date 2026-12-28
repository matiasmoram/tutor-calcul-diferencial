// The scripts of frontend/ share the global scope: a name declared in two of them breaks the page or, worse, one of the two.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";

const dir = new URL("../../frontend/", import.meta.url);

test("no top-level name is declared in two scripts", () => {
  const where = {};
  for (const file of fs.readdirSync(dir).filter((f) => f.endsWith(".js"))) {
    for (const [, name] of fs.readFileSync(new URL(file, dir), "utf8").matchAll(/^(?:const|let|var|class|function|async function)\s+([\p{L}\w$]+)/gmu)) {
      (where[name] ??= new Set()).add(file);
    }
  }
  assert.deepEqual(Object.entries(where).filter(([, files]) => files.size > 1).map(([name, files]) => `${name}: ${[...files]}`), []);
});
