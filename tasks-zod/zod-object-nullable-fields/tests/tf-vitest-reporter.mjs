// CrossCheck outcome reporter for vitest 4: writes one JSON line per test, {"nodeid", "outcome"}, to the
// file named by TF_REPORT (the same format as the pytest plugin, so the same reward script scores both).
//
// Test id: <repo path>::<project>::<full name>. Type-check entries use <project>:typecheck. A name repeated
// inside one file gets " #2", " #3", ... in the order vitest reports it. Outcomes: passed | failed | skipped
// (skipped and todo tests count as not passed, like a missing id).
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, relative, sep } from "node:path";

export default class CrossCheckReporter {
  onTestRunEnd(testModules) {
    const out = process.env.TF_REPORT;
    if (!out) return;
    const lines = [];
    for (const testModule of testModules) {
      const file = relative(process.cwd(), testModule.moduleId).split(sep).join("/");
      const seen = new Map();
      for (const test of testModule.children.allTests()) {
        const typecheck = Boolean(test.meta()?.typecheck);
        const project = testModule.project.name + (typecheck ? ":typecheck" : "");
        let id = `${file}::${project}::${test.fullName}`;
        const n = (seen.get(id) ?? 0) + 1;
        seen.set(id, n);
        if (n > 1) id += ` #${n}`;
        const state = test.result().state;
        const outcome = state === "passed" ? "passed" : state === "failed" ? "failed" : "skipped";
        lines.push(JSON.stringify({ nodeid: id, outcome }));
      }
    }
    mkdirSync(dirname(out), { recursive: true });
    writeFileSync(out, lines.length ? `${lines.join("\n")}\n` : "");
  }
}
