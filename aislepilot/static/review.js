/* Bounded, two-source audit. Only the primary stream is visible to plan(). */
function reviewEngine(engine) {
  "use strict";
  const stable = (s) => s === "inside" || s === "outside";
  function options(p = {}) {
    const o = {
      ...engine.config({ radius: 0.3, skew: 50, ...p }),
      window: p.window ?? 5,
      fraction: p.fraction ?? 0.1,
    };
    if (
      !Number.isFinite(o.window) ||
      o.window < 0.1 ||
      o.window > 3600 ||
      o.window <= o.skew / 1000 ||
      !Number.isFinite(o.fraction) ||
      o.fraction <= 0 ||
      o.fraction > 1
    )
      throw Error("检查窗口长度、时差和复核比例");
    return o;
  }
  // Preserve the same absolute time axis. Each tracker has its own file origin.
  function segment(track, from, to, gap) {
    if (!track) return null;
    const r = track.rows;
    if (from < r[0].t || to > r.at(-1).t) return null;
    const first = engine.locate(r, from),
      last = engine.locate(r, to);
    const rows = r.slice(first, last + (r[last].t === to ? 1 : 2));
    let speed = 0;
    for (let j = 1; j < rows.length; j++) {
      const a = rows[j - 1],
        b = rows[j],
        dt = b.t - a.t;
      if (dt > gap) return null;
      speed = Math.max(speed, Math.hypot(a.x - b.x, a.y - b.y) / dt);
    }
    return { id: track.id, rows, speed, spans: [[from, to]] };
  }
  function windowAt(data, start, o) {
    const left = start - data.meta.origin;
    return new Map(
      data.tracks.map((a) => [
        a.id,
        segment(a, left, left + o.window, o.gap + engine.clockTolerance(data.meta.origin)),
      ]),
    );
  }
  function check(a, b, o, origin) {
    if (!a || !b) return null;
    const result = engine.inspect(a, b, o),
      first = result.probes[0];
    if (!first) return null;
    return {
      min: first.min,
      time: first.time + origin,
      status: result.status,
      probes: result.probes.length,
      lower: result.lower,
      upper: result.upper,
      lines: first.witness.map((w) => w.bracket.map((p) => p.line)),
    };
  }
  function plan(primary, params = {}) {
    const o = options(params);
    const start = o.start ?? primary.meta.origin;
    const maxTime = primary.meta.origin + Math.max(...primary.tracks.map((a) => a.rows.at(-1).t));
    const count = o.windows ?? Math.floor((maxTime - start) / o.window + 1e-9);
    const n = primary.tracks.length,
      total = (count * n * (n - 1)) / 2;
    if (!Number.isFinite(start) || !Number.isInteger(count) || count < 1 || total > 40000)
      throw Error("主日志需覆盖一个完整窗口，最多可分析 40,000 个配对窗口。请调整窗口或日志长度。");
    const queue = [];
    for (let k = 0; k < count; k++) {
      const time = start + k * o.window;
      const tracks = [...windowAt(primary, time, o).values()].filter(Boolean);
      for (const [i, a] of tracks.entries())
        for (const b of tracks.slice(i + 1)) {
          const left = check(a, b, o, primary.meta.origin);
          if (left)
            queue.push({ start: time, ids: [a.id, b.id], left, margin: Math.abs(left.min - o.radius) });
        }
    }
    queue.sort((a, b) => a.margin - b.margin);
    return {
      options: o,
      start,
      windows: count,
      queue,
      excluded: total - queue.length,
      limit: Math.ceil(queue.length * o.fraction),
    };
  }
  // Reads just the selected windows. No missing record is counted as agreement.
  function review(plan, other, limit = plan.limit) {
    if (!Number.isInteger(limit) || limit < 0 || limit > plan.queue.length)
      throw Error("Invalid review limit");
    const rows = [],
      cache = new Map();
    for (const q of plan.queue.slice(0, limit)) {
      if (!cache.has(q.start)) cache.set(q.start, windowAt(other, q.start, plan.options));
      const tracks = cache.get(q.start);
      const right = check(tracks.get(q.ids[0]), tracks.get(q.ids[1]), plan.options, other.meta.origin);
      const left = q.left;
      const disagree = right
        ? left.min <= plan.options.radius !== right.min <= plan.options.radius
        : null;
      const state = !right
        ? "missing"
        : stable(left.status) && stable(right.status)
          ? left.status === right.status
            ? "agree"
            : "conflict"
          : "unresolved";
      rows.push({ ...q, right, disagree, state });
    }
    return rows;
  }
  // Only pay for follow-up checks on observed disagreements. Remain inside
  // the already selected interval. Trimming changes the question's time domain.
  function challenge(rows, primary, secondary, o) {
    for (const row of rows) {
      if (!row.disagree) continue;
      row.trims = [];
      for (const ms of [50, 100, 250]) {
        const window = o.window - (2 * ms) / 1000;
        if (window <= o.skew / 1000) continue;
        const opts = { ...o, window, budget: 1 };
        const minima = [primary, secondary].map((data) => {
          const from = row.start + ms / 1000 - data.meta.origin;
          const pair = row.ids.map((id) =>
            segment(
              data.tracks.find((a) => a.id === id),
              from,
              from + window,
              o.gap + engine.clockTolerance(data.meta.origin),
            ),
          );
          return check(...pair, opts, data.meta.origin)?.min;
        });
        if (minima.every(Number.isFinite)) {
          const [a, b] = minima.map((x) => x <= o.radius);
          row.trims.push({ ms, minima, disagree: a !== b });
        }
      }
    }
  }
  function compare(files, params = {}) {
    if (files.length !== 2) throw Error("需要两份独立追踪记录");
    const o = options(params);
    const primary = engine.read([files[0]], o),
      planData = plan(primary, o);
    if (!planData.queue.length) throw Error("主日志没有连续完整的配对窗口，请检查最大间隔和窗口长度");
    const secondary = engine.read([files[1]], o);
    const selected = review(planData, secondary);
    challenge(selected, primary, secondary, o);
    const { queue, ...meta } = planData;
    return { ...meta, eligible: queue.length, sources: [primary.meta, secondary.meta], selected };
  }
  return { options, plan, review, compare, stable, challenge, windowAt };
}
if (typeof module !== "undefined") module.exports = reviewEngine(require("./audit.js"));
