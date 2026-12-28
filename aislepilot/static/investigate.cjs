// Restricted line-oriented tool worker. Input paths are supplied by the operator only.
const fs = require("node:fs"),
  path = require("node:path"),
  readline = require("node:readline");
const { file } = require("./field-cli.cjs");
const engine = require("./audit.js"),
  dual = require("./review.js");
function read(name) {
  if (!name.endsWith(".csv") || fs.statSync(name).size > engine.maxBytes)
    throw Error("Expected a CSV up to 64 MiB");
  return engine.read([file(path.basename(name), fs.readFileSync(name))]);
}
function observation(data, q, trim = 0, probe = false) {
  const opts = dual.options({ radius: q.radius, window: 5 - 2 * trim });
  const tracks = dual.windowAt(data, q.start + trim, opts);
  const [a, b] = q.ids.map((id) => tracks.get(id));
  if (!a || !b) return null;
  if (probe) {
    const p = engine.inspect(a, b, opts);
    return {
      status: p.status,
      lower: p.lower,
      upper: p.upper,
      probes: p.probes.map((x) => [x.delta, x.min]),
    };
  }
  const x = engine.scan(a, b, engine.overlap(a, b, 0.05), 0, opts.radius);
  return {
    minimum: x.min,
    side: x.min <= q.radius ? "IN" : "OUT",
    time: data.meta.origin + x.time,
    lines: x.witness.map((w) => w.bracket.map((p) => p.line)),
  };
}
function invoke(primary, secondary, { tool, query: q }) {
  if (
    !Array.isArray(q.ids) ||
    q.ids.length !== 2 ||
    q.ids.some((id) => typeof id !== "string") ||
    q.ids[0] === q.ids[1] ||
    !Number.isFinite(q.start) ||
    !Number.isFinite(q.radius)
  )
    throw Error("Expected two distinct robot IDs, a start and a radius");
  switch (tool) {
    case "start": {
      const primaryRow = observation(primary, q);
      if (!primaryRow) throw Error("Incomplete primary coverage");
      return primaryRow;
    }
    case "peer":
      return observation(secondary, q);
    case "clock":
      return [primary, secondary].map((d) => observation(d, q, 0, true));
    case "trim":
      return [primary, secondary].map((d) => observation(d, q, 0.05));
    default:
      throw Error("Unknown tool");
  }
}
function sample(primary, secondary) {
  // Freeze six distinct primary pair-windows before examining the secondary stream.
  const opts = dual.options({ start: 10.5, windows: 35, radius: 0.3, budget: 1 });
  const { queue } = dual.plan(primary, opts);
  const used = new Set(),
    main = [],
    challenge = [];
  const key = (r) => JSON.stringify([r.start, r.ids]);
  for (const radius of [0.2, 0.3, 0.5]) {
    const sorted = [...queue].sort(
      (a, b) => Math.abs(a.left.min - radius) - Math.abs(b.left.min - radius),
    );
    for (const r of sorted.filter((r) => !used.has(key(r))).slice(0, 2)) {
      used.add(key(r));
      main.push({ start: r.start, ids: r.ids, radius });
    }
  }
  if (main.length !== 6) throw Error("Not enough complete windows");
  // Diagnostic enrichment only. Never merge with the primary set.
  for (const r of [...queue].sort((a, b) => a.start - b.start)) {
    if (used.has(key(r))) continue;
    const q = { ids: r.ids, start: r.start, radius: 0.3 };
    const other = observation(secondary, q);
    if (!other) continue;
    const radius = [0.2, 0.3, 0.5].find((x) => r.left.min <= x !== other.minimum <= x);
    if (radius !== undefined) challenge.push({ ...q, radius });
    if (challenge.length === 2) break;
  }
  return {
    main,
    challenge,
    eligible: queue.length,
    files: [primary, secondary].map((d) => d.meta.files[0]),
  };
}
if (require.main === module) {
  const [a, b] = process.argv.slice(2).map(read);
  const lines = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  lines.on("line", (line) => {
    try {
      const req = JSON.parse(line);
      const data = req.tool === "sample" ? sample(a, b) : invoke(a, b, req);
      console.log(JSON.stringify({ data }));
    } catch (e) {
      console.log(JSON.stringify({ error: e.message }));
    }
  });
}
module.exports = { sample, invoke };
