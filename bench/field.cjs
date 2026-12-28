// Re-run the field audit and an exploratory sensitivity sweep. No raw positions in output.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { file } = require("../aislepilot/static/field-cli.cjs");
const e = require("../aislepilot/static/audit.js");
const files = Array.from({ length: 5 }, (_, i) => {
  const name = "Robot" + (i + 1) + "_Groundtruth.dat";
  return file(name, fs.readFileSync(".local/MRCLAM_Dataset1/" + name));
});
const { tracks, report } = e.analyze(files);
const pairs = report.pairs.map((p) => {
  const x = p.probes[0];
  return {
    ids: p.ids,
    status: p.status,
    covered: p.covered,
    nominalMin: x.min,
    nominalTime: x.time,
    episodes: x.episodes,
    probes: p.probes.length,
    lower: p.lower,
    upper: p.upper,
  };
});
const sweep = [];
for (const skew of [100, 500]) {
  for (const [i, a] of tracks.entries())
    for (const b of tracks.slice(i + 1)) {
      const spans = e.overlap(a, b, skew / 1000);
      const grid = Array.from(
        { length: 33 },
        (_, k) => e.scan(a, b, spans, ((k - 16) * skew) / 16000, 0).min,
      );
      for (let cm = 30; cm <= 120; cm += 5) {
        const o = { ...e.defaults, skew, radius: cm / 100 };
        const row = {
          ids: [a.id, b.id],
          skew,
          threshold: o.radius,
          nominal: grid[16],
          gridMin: Math.min(...grid),
          gridMax: Math.max(...grid),
        };
        for (const policy of ["adaptive", "uniform"]) {
          const p = e.inspect(a, b, o, policy);
          assert(p.lower <= row.gridMin + 1e-9 && row.gridMax <= p.upper + 1e-9);
          if (p.status === "inside") assert(row.gridMax <= o.radius + 1e-9);
          if (p.status === "outside") assert(row.gridMin > o.radius - 1e-9);
          row[policy] = { status: p.status, probes: p.probes.length };
        }
        sweep.push(row);
      }
    }
}
const summary = {};
for (const k of ["adaptive", "uniform"]) {
  const status = {};
  let probes = 0;
  for (const row of sweep) {
    status[row[k].status] = (status[row[k].status] || 0) + 1;
    probes += row[k].probes;
  }
  summary[k] = { status, probes };
}
summary.gridCrossings = sweep.filter((x) => x.gridMin <= x.threshold && x.gridMax > x.threshold).length;
console.log(summary);
fs.mkdirSync("results/field", { recursive: true });
fs.writeFileSync(
  "results/field/audit.json",
  JSON.stringify(
    {
      dataset: "UTIAS MR.CLAM Dataset 1 (mirror)",
      ...report.meta,
      options: report.options,
      pairs,
      summary,
    },
    null,
    2,
  ) + "\n",
);
fs.writeFileSync("results/field/sweep.jsonl", sweep.map((x) => JSON.stringify(x)).join("\n") + "\n");
