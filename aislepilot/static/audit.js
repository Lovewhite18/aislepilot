/* A single, dependency-free engine for the browser worker and Node CLI. */
function fieldEngine() {
  "use strict";
  const fail = (msg) => {
    throw new Error(msg);
  };
  const defaults = {
    radius: 0.5,
    skew: 100,
    gap: 0.2,
    error: 0,
    budget: 9,
    timeUnit: "s",
    lengthUnit: "m",
  };
  const maxBytes = 64 * 1024 ** 2;
  function config(options = {}) {
    const o = { ...defaults, ...options };
    for (const [key, min, max] of [
      ["radius", 0.001, 1e4],
      ["skew", 0, 10000],
      ["gap", 0.001, 3600],
      ["error", 0, 1e3],
      ["budget", 1, 65],
    ]) {
      if (!Number.isFinite(o[key]) || o[key] < min || o[key] > max)
        fail(key + " 超出范围 " + min + " – " + max);
    }
    if (
      !Number.isInteger(o.budget) ||
      !["s", "ms"].includes(o.timeUnit) ||
      !["m", "cm", "mm"].includes(o.lengthUnit)
    )
      fail("请检查预算和单位");
    return o;
  }
  function number(s, where) {
    if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(s) || !Number.isFinite(Number(s)))
      fail(where + " 需要有效数字");
    return Number(s);
  }
  function columns(line, where) {
    const out = [];
    let quoted = false,
      end = false,
      cell = "";
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (quoted && c === '"' && line[i + 1] === '"') {
        cell += c;
        i++;
      } else if (quoted && c === '"') {
        quoted = false;
        end = true;
      } else if (!quoted && c === ",") {
        out.push(cell.trim());
        cell = "";
        end = false;
      } else if (!quoted && c === '"' && !cell && !end) quoted = true;
      else if (!quoted && (c === '"' || (end && c.trim()))) fail(where + " CSV 引号错误");
      else cell += c;
    }
    if (quoted) fail(where + " 不支持跨行引号");
    out.push(cell.trim());
    return out;
  }
  function read(files, options) {
    const opts = config(options);
    if (!files.length || files.length > 32 || files.reduce((n, f) => n + f.text.length, 0) > maxBytes)
      fail("请选择 1–32 个文件，总计不超过 64 MiB");
    const robots = new Map();
    let count = 0,
      origin = Infinity,
      duplicates = 0,
      unordered = 0;
    for (const [file, f] of files.entries()) {
      const name = f.name;
      const dat = /^Robot(\d+)_Groundtruth\.dat$/i.exec(name);
      if (!dat && !/\.csv$/i.test(name)) fail("仅支持带表头的 .csv 或 RobotN_Groundtruth.dat");
      let header,
        index,
        records = 0;
      const lines = f.text.replace(/^\uFEFF/, "").split(/\r\n?|\n/);
      for (let i = 0; i < lines.length; i++) {
        const line = lines[i].trim();
        if (!line || line.startsWith("#")) continue;
        const where = name + " 第 " + (i + 1) + " 行";
        const fields = dat ? line.split(/\s+/) : columns(line, where);
        if (!dat && !header) {
          header = fields.map((k) => k.toLowerCase());
          index = [
            ["time", "t", "timestamp", "time_s", "时间"],
            ["robot_id", "robot", "id", "机器人"],
            ["x", "x_m", "pos_x"],
            ["y", "y_m", "pos_y"],
          ].map((aliases, k) => {
            const custom = opts.columns?.[k]?.trim().toLowerCase();
            const hits = header.flatMap((v, j) =>
              (custom ? custom === v : aliases.includes(v)) ? [j] : [],
            );
            if (hits.length !== 1)
              fail(where + " 缺少或重复列 " + (custom || aliases[0]) + "，请检查列映射");
            return hits[0];
          });
          if (new Set(index).size !== 4) fail("四列必须分别指定");
          continue;
        }
        if (fields.length !== (dat ? 4 : header.length)) fail(where + " 列数错误");
        const [time, id, x, y] = dat
          ? [fields[0], "R" + dat[1], fields[1], fields[2]]
          : index.map((j) => fields[j]);
        if (!id || id.length > 64 || /[\x00-\x1f\uFFFD]/.test(id)) fail(where + " 无效机器人编号");
        const t = number(time, where) / (dat || opts.timeUnit === "s" ? 1 : 1000);
        const scale = dat ? 1 : { m: 1, cm: 0.01, mm: 0.001 }[opts.lengthUnit];
        const p = { t, x: number(x, where) * scale, y: number(y, where) * scale, file, line: i + 1 };
        if (Math.abs(t) > 1e10 || Math.max(Math.abs(p.x), Math.abs(p.y)) > 1e7)
          fail(where + " 数值过大，请检查时间和距离单位");
        origin = Math.min(origin, t);
        if (!robots.has(id)) robots.set(id, []);
        if (robots.size > 24 || ++count > 600000) fail("上限为 24 台机器人和 600,000 条记录");
        const rows = robots.get(id);
        if (rows.length && rows.at(-1).t > t) unordered++;
        rows.push(p);
        records++;
      }
      if (!records) fail(name + " 没有可用记录");
    }
    if (robots.size < 2) fail("至少需要两台共用时钟和坐标系的机器人");
    const tracks = [];
    for (const [id, all] of [...robots].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))) {
      const rows = [];
      let speed = 0,
        gaps = 0,
        start = 0;
      const spans = [];
      for (const p of all.sort((a, b) => a.t - b.t)) {
        p.t -= origin;
        const last = rows.at(-1);
        if (last) {
          const dt = p.t - last.t;
          if (dt === 0) {
            if (last.x !== p.x || last.y !== p.y)
              fail(
                id + " 在同一时间有不同位置，请检查 " + files[p.file].name + " 第 " + p.line + " 行",
              );
            duplicates++;
            continue;
          }
          if (dt < 1e-6) fail(id + " 时间分辨率需至少 1 微秒");
          if (dt > opts.gap + clockTolerance(origin)) {
            if (rows.length - 1 > start) spans.push([rows[start].t, last.t]);
            start = rows.length;
            gaps++;
          } else speed = Math.max(speed, Math.hypot(p.x - last.x, p.y - last.y) / dt);
        }
        rows.push(p);
      }
      if (rows.length < 2) fail(id + " 至少需要两个不同时间点");
      if (rows.length - 1 > start) spans.push([rows[start].t, rows.at(-1).t]);
      tracks.push({ id, rows, speed, gaps, spans });
    }
    if ((tracks.length - 1) * count * opts.budget > 130000000)
      fail("计算预算过大，请缩短日志或降低单对探测次数");
    return {
      tracks,
      meta: {
        origin,
        count,
        duplicates,
        unordered,
        files: files.map(({ name, sha256 }) => ({ name, sha256 })),
        robots: tracks.map((a) => ({
          id: a.id,
          count: a.rows.length,
          gaps: a.gaps,
          start: a.rows[0].t,
          end: a.rows.at(-1).t,
          maxSpeed: a.speed,
        })),
      },
    };
  }
  // For any allowed skew, both interpolation queries stay in the same uninterrupted spans.
  function clockTolerance(origin) {
    return Math.max(1e-9, 2 * Number.EPSILON * Math.abs(origin));
  }
  function overlap(a, b, skew) {
    const spans = [];
    let i = 0,
      j = 0;
    while (i < a.spans.length && j < b.spans.length) {
      const [l, r] = a.spans[i],
        [u, v] = b.spans[j];
      const start = Math.max(l, u) + skew / 2,
        end = Math.min(r, v) - skew / 2;
      if (end - start > 1e-9) spans.push([start, end]);
      if (r <= v) i++;
      else j++;
    }
    return spans;
  }
  function point(rows, i, t) {
    const p = rows[i],
      q = rows[i + 1],
      k = (t - p.t) / (q.t - p.t);
    return { x: p.x + (q.x - p.x) * k, y: p.y + (q.y - p.y) * k };
  }
  function locate(rows, t) {
    let lo = 0,
      hi = rows.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (rows[mid].t <= t) lo = mid;
      else hi = mid;
    }
    return lo;
  }
  function evidence(track, t) {
    const i = locate(track.rows, t);
    return { id: track.id, t, ...point(track.rows, i, t), bracket: track.rows.slice(i, i + 2) };
  }
  // Merge the shifted breakpoints. On each segment minimise |r + k v|^2 exactly.
  function scan(a, b, spans, delta, radius, details = false) {
    const ar = a.rows,
      br = b.rows,
      h = delta / 2;
    let i = 0,
      j = 0,
      best = Infinity,
      time,
      episodes = 0,
      last = null;
    const events = [];
    for (const [start, end] of spans) {
      last = null;
      let t = start;
      while (t < end) {
        while (i < ar.length - 2 && ar[i + 1].t + h <= t) i++;
        while (j < br.length - 2 && br[j + 1].t - h <= t) j++;
        const s = Math.min(end, ar[i + 1].t + h, br[j + 1].t - h);
        if (s <= t) {
          if (end - t < 1e-8) break;
          fail("时间精度不足，请检查日志");
        }
        const p = point(ar, i, t - h),
          q = point(br, j, t + h),
          u = point(ar, i, s - h),
          v = point(br, j, s + h);
        const x = p.x - q.x,
          y = p.y - q.y,
          dx = u.x - v.x - x,
          dy = u.y - v.y - y;
        const len = dx * dx + dy * dy;
        const k = len ? -(x * dx + y * dy) / len : 0;
        const z = Math.max(0, Math.min(k, 1));
        const min2 = (x + z * dx) ** 2 + (y + z * dy) ** 2;
        const when = t + (s - t) * z;
        if (min2 < best) {
          best = min2;
          time = when;
        }
        if (details && min2 <= radius * radius) {
          const base = (x + k * dx) ** 2 + (y + k * dy) ** 2;
          const half = len ? Math.sqrt(Math.max(0, (radius * radius - base) / len)) : 1;
          const left = t + Math.max(0, k - half) * (s - t),
            right = t + Math.min(1, k + half) * (s - t);
          if (last && left <= last.end + 1e-9) {
            last.end = right;
            if (min2 < last.min ** 2) {
              last.min = Math.sqrt(min2);
              last.time = when;
            }
          } else {
            last = { start: left, end: right, min: Math.sqrt(min2), time: when };
            episodes++;
            if (events.length < 2000) events.push(last);
          }
        }
        t = s;
      }
    }
    return {
      delta,
      min: Math.sqrt(best),
      time,
      witness: [evidence(a, time - h), evidence(b, time + h)],
      ...(details ? { episodes, events } : {}),
    };
  }
  // Lipschitz cones enclose every untested offset. Bisect the least resolved cell.
  function bound(samples, skew, L) {
    const sorted = [...samples].sort((a, b) => a.delta - b.delta);
    let lower = Infinity,
      upper = 0;
    const cells = [];
    for (let i = 0; i <= sorted.length; i++) {
      const a = sorted[i - 1],
        b = sorted[i],
        left = a?.delta ?? -skew,
        right = b?.delta ?? skew;
      const width = right - left,
        mid = a && b ? (a.min + b.min) / 2 : (a || b).min;
      const slack = (L * width) / (a && b ? 2 : 1);
      const lo = Math.max(0, mid - slack),
        hi = mid + slack;
      lower = Math.min(lower, lo);
      upper = Math.max(upper, hi);
      if (width > 1e-12) cells.push({ lo, hi, next: a && b ? (left + right) / 2 : a ? right : left });
    }
    return { lower, upper, cells };
  }
  function inspect(a, b, o, policy = "adaptive") {
    const skew = o.skew / 1000;
    const spans = overlap(a, b, skew);
    const covered = spans.reduce((n, [l, r]) => n + r - l, 0);
    const duration = Math.max(
      0,
      Math.min(a.rows.at(-1).t, b.rows.at(-1).t) - Math.max(a.rows[0].t, b.rows[0].t),
    );
    const L = (a.speed + b.speed) / 2;
    const pair = {
      ids: [a.id, b.id],
      covered,
      duration,
      L,
      probes: [],
      status: "missing",
      windows: spans.length,
    };
    if (!covered) return pair;
    let delta = 0;
    const margin = 2 * o.error;
    for (let n = 0; n < o.budget; n++) {
      const sample = scan(a, b, spans, delta, o.radius, n === 0);
      pair.probes.push(sample);
      const { lower, upper, cells } = bound(pair.probes, skew, L);
      pair.lower = Math.max(0, lower - margin);
      pair.upper = upper + margin;
      const hit = pair.probes.some((p) => p.min + margin <= o.radius);
      const clear = pair.probes.some((p) => p.min - margin > o.radius);
      pair.status =
        pair.upper <= o.radius
          ? "inside"
          : pair.lower > o.radius
            ? "outside"
            : hit && clear
              ? "flip"
              : "unknown";
      sample.after = { lower: pair.lower, upper: pair.upper, status: pair.status };
      if (!cells.length || !L || pair.status !== "unknown") break;
      if (policy === "uniform") {
        // Fixed nested order 0, -s, +s, -s/2, +s/2, ...
        const depth = Math.floor(Math.log2(Math.max(1, n)));
        delta = n === 0 ? -skew : n === 1 ? skew : skew * ((2 * (n - 2 ** depth) + 1) / 2 ** depth - 1);
      } else {
        const priority = (c) => (hit ? c.hi : -c.lo);
        delta = cells.sort((a, b) => priority(b) - priority(a))[0].next;
      }
    }
    // Sufficient (not necessary) clock precision, for the same fixed windows.
    const reserve = Math.abs(pair.probes[0].min - o.radius) - margin;
    if (reserve > 0 && L > 0 && skew > 0) {
      pair.sufficientSkewMs = Math.min(o.skew, Math.floor((1e6 * reserve) / L) / 1000);
    }
    return pair;
  }
  function analyze(files, options = {}, progress = () => {}, policy = "adaptive") {
    const opts = config(options),
      { tracks, meta } = read(files, opts),
      pairs = [];
    for (const [i, a] of tracks.entries())
      for (const b of tracks.slice(i + 1)) {
        progress({
          pair: [a.id, b.id],
          step: pairs.length + 1,
          total: (tracks.length * (tracks.length - 1)) / 2,
        });
        pairs.push(inspect(a, b, opts, policy));
      }
    pairs.sort((a, b) => (a.probes[0]?.min ?? Infinity) - (b.probes[0]?.min ?? Infinity));
    return {
      tracks,
      report: {
        version: 1,
        method: "symmetric constant skew / piecewise linear XY / common windows only",
        options: opts,
        policy,
        meta,
        pairs,
      },
    };
  }
  return {
    defaults,
    config,
    read,
    overlap,
    locate,
    point,
    scan,
    inspect,
    analyze,
    bound,
    maxBytes,
    clockTolerance,
  };
}
if (typeof module !== "undefined") module.exports = fieldEngine();
