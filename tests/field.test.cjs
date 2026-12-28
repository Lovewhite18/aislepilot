const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const e = require("../aislepilot/static/audit.js");
const { run } = require("../aislepilot/static/field-cli.cjs");
function csv(body, header = "time,robot_id,x,y") {
  return [{ name: "log.csv", text: header + "\n" + body }];
}
const crossing = fs.readFileSync("examples/crossing.csv", "utf8");
const query = (body, opts) => e.analyze(csv(body), opts).report.pairs[0];
const field = [{ name: "log.csv", text: crossing }];
const near = (x, y) => assert.ok(Math.abs(x - y) < 1e-8, x + " != " + y);
test("crossing hidden between two rows has an exact entry, exit and witness", () => {
  const p = run(["--skew", "0", "examples/crossing.csv"]).pairs[0];
  const x = p.probes[0];
  assert.equal(p.status, "inside");
  near(x.min, 0);
  near(x.time, 0.1);
  assert.equal(x.episodes, 1);
  near(x.events[0].start, 0.1 - 0.05 / Math.SQRT2);
  near(x.events[0].end, 0.1 + 0.05 / Math.SQRT2);
  assert.deepEqual(
    x.witness[0].bracket.map((p) => p.line),
    [2, 4],
  );
});
test("different allowed clock offsets give opposite decisions", () => {
  const p = e.analyze(field).report.pairs[0];
  assert.equal(p.status, "flip");
  assert.equal(p.probes.length, 2);
  near(p.probes[1].min, Math.SQRT1_2);
  near(p.sufficientSkewMs, 50);
  assert.equal(e.analyze(field, { budget: 1 }).report.pairs[0].status, "unknown");
});
test("equal-time duplicates, quoted IDs, custom columns, reordering and units", () => {
  const d = e.analyze(
    csv('100,"A,1",1000,0\n0,"A,1",1000,0\n0,B,0,0\n100,B,0,0\n0,B,0,0', "ms,device,east,north"),
    { columns: ["ms", "device", "east", "north"], timeUnit: "ms", lengthUnit: "mm", skew: 0 },
  );
  assert.equal(d.report.meta.duplicates, 1);
  assert.equal(d.report.meta.unordered, 2);
  near(d.report.pairs[0].probes[0].min, 1);
  assert.equal(d.report.pairs[0].status, "outside");
});
test("position error can prevent a definitive classification even at zero skew", () => {
  const p = query("0,A,0,0\n0,B,0.51,0\n0.2,A,0,0\n0.2,B,0.51,0", { error: 0.01, skew: 0 });
  assert.equal(p.status, "unknown");
  near(p.lower, 0.49);
  near(p.upper, 0.53);
});
test("no interpolation through a gap or across disjoint tracks", () => {
  const p = query("0,A,0,0\n0.1,A,0,0\n1,A,1,0\n1.1,A,1,0\n0,B,0.5,0\n1.1,B,0.5,0");
  assert.equal(p.status, "missing");
  assert.deepEqual(p.probes, []);
  const q = query("0,A,0,0\n0.1,A,0,0\n1,B,0,0\n1.1,B,0,0");
  assert.equal(q.status, "missing");
});
test("separate visits across gaps and merge adjacent segments", () => {
  const p = query([0, 0.1, 0.2, 1, 1.1].flatMap((t) => [t + ",A,0,0", t + ",B,0,0"]).join("\n"), {
    skew: 0,
  });
  assert.equal(p.probes[0].episodes, 2);
  near(p.covered, 0.3);
  near(p.duration, 1.1);
});
test("reject conflicts, invalid fields, ambiguous headers and invalid parameters", () => {
  for (const body of [
    "0,A,0,0\n0,A,2,0\n0,B,1,0",
    "0,A,,0",
    "0,A,Infinity,0",
    "0,A,0,0",
    "0,A,0",
    '0,"A,0,0',
  ]) {
    assert.throws(() => query(body));
  }
  assert.throws(() => e.read(csv("0,A,0,1", "t,id,x,x")));
  for (const opt of [
    { radius: NaN },
    { budget: 0 },
    { skew: -1 },
    { gap: 0 },
    { error: -1 },
    { timeUnit: "ns" },
  ])
    assert.throws(() => e.analyze(field, opt));
});
test("multiple DAT files with epoch timestamps, comments and independent sample times", () => {
  const { report } = e.analyze(
    [1, 2].map((n) => ({
      name: "Robot" + n + "_Groundtruth.dat",
      text: "# data\n1700000000.0 " + n + " 2 3\n1700000000." + n + " " + n + " 2 3",
    })),
    { skew: 0 },
  );
  const p = report.pairs[0];
  near(p.probes[0].min, 1);
  assert.equal(p.probes[0].witness[1].bracket[0].file, 1);
});
test("continuous skew bounds enclose a dense sweep on irregular trajectories", () => {
  let seed = 224;
  function rng() {
    seed = (1664525 * seed + 1013904223) >>> 0;
    return seed / 2 ** 32;
  }
  for (let i = 0; i < 60; i++) {
    const logs = csv(
      ["A", "B"]
        .flatMap((id) =>
          Array.from({ length: 9 }, (_, j) => [0.1 * j + rng() * 0.04, id, rng(), rng()].join(",")),
        )
        .join("\n"),
    );
    const { report, tracks } = e.analyze(logs, { radius: 0.1, budget: 7 });
    const p = report.pairs[0],
      spans = e.overlap(...tracks, 0.1);
    for (let n = -40; n <= 40; n++) {
      const result = e.scan(...tracks, spans, n / 400, 0.1);
      assert(result.min >= p.lower - 1e-9 && result.min <= p.upper + 1e-9);
      const [a, b] = result.witness;
      near(result.min, Math.hypot(a.x - b.x, a.y - b.y));
    }
  }
});
test("committed field summary matches per-case decisions", () => {
  const data = JSON.parse(fs.readFileSync("results/field/audit.json"));
  const rows = fs
    .readFileSync("results/field/sweep.jsonl", "utf8")
    .trim()
    .split("\n")
    .map((s) => JSON.parse(s));
  assert.equal(rows.length, 380);
  assert.equal(
    data.robots.reduce((s, r) => s + r.count, 0),
    data.count,
  );
  for (const k of ["adaptive", "uniform"]) {
    const counts = {};
    let probes = 0;
    for (const row of rows) {
      const { status, probes: n } = row[k];
      counts[status] = (counts[status] || 0) + 1;
      probes += n;
      if (status === "inside") assert(row.gridMax <= row.threshold);
      if (status === "outside") assert(row.gridMin > row.threshold);
    }
    assert.deepEqual(data.summary[k], { status: counts, probes });
  }
});
