"use strict";
const $ = (id) => document.getElementById(id);
const engine = fieldEngine();
const labels = {
  inside: "全域命中",
  outside: "全域未达",
  flip: "时差敏感",
  unknown: "待补证",
  missing: "无交集",
};
const colors = ["#58e4c6", "#ff956b"];
const offline = location.protocol === "file:";
const sampleCSV = "time,robot_id,x,y\n0,A,-1,0\n0,B,0,-1\n0.2,A,1,0\n0.2,B,0,1\n";
const inputs = ["radius", "skew", "gap", "errorM", "budget"];
const cols = ["ctime", "cid", "cx", "cy"];
const fmt = (x, n = 3) => x.toFixed(n);
const nice = (x) => x.toLocaleString("en-US");
const sec = (x) => "T+" + fmt(x) + " s";
const nameOf = (pair) => pair.ids.join(" · ");
const deltaText = (p) => `${p.delta > 0 ? "+" : ""}${Number(fmt(p.delta * 1000, 5))} ms`;
const txt = (id, str) => ($(id).textContent = str);
const el = (tag, text = "", cls = "") => {
  const a = document.createElement(tag);
  a.textContent = text;
  a.className = cls;
  return a;
};
const badge = (status) => el("span", labels[status], "badge " + status);
function showError(msg) {
  $("error").hidden = !msg;
  txt("error", msg);
  if (msg) $("error").scrollIntoView({ block: "center" });
}
function save(name, value, type) {
  const a = el("a");
  const url = URL.createObjectURL(new Blob([value], { type }));
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}
function csv(name, rows) {
  const field = (s) =>
    typeof s === "string"
      ? '"' + (/^[=+\-@\t\r]/.test(s) ? "'" : "") + s.replaceAll('"', '""') + '"'
      : String(s ?? "");
  save(
    name,
    "\ufeff" + rows.map((r) => r.map(field).join(",")).join("\r\n") + "\r\n",
    "text/csv;charset=utf-8",
  );
}
let source,
  report,
  tracks,
  pair,
  probe,
  selected = [],
  view = [],
  frame = 0,
  t = 0,
  focus = 0,
  start = 0,
  end = 0,
  zoom = true,
  job;
function stop() {
  cancelAnimationFrame(frame);
  frame = 0;
  txt("play", "▶");
}
function config() {
  const params = {};
  for (const id of inputs) params[id === "errorM" ? "error" : id] = Number($(id).value);
  return params;
}
function preset(opts = engine.defaults) {
  for (const id of inputs) $(id).value = opts[id === "errorM" ? "error" : id];
}
function cancel() {
  if (job) job.terminate();
  job = null;
  $("progress").hidden = true;
}
async function workerMain() {
  self.onmessage = async ({ data: { files, opts, dual } }) => {
    try {
      const data = [];
      for (const file of files) {
        const bytes =
          typeof file.text === "string"
            ? new TextEncoder().encode(file.text)
            : new Uint8Array(await file.arrayBuffer());
        const sha256 = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), (x) =>
          x.toString(16).padStart(2, "0"),
        ).join("");
        data.push({
          name: file.name,
          text: new TextDecoder("utf-8", { fatal: true }).decode(bytes),
          sha256,
        });
      }
      const result = dual
        ? reviewEngine(fieldEngine()).compare(data, opts)
        : fieldEngine().analyze(data, opts, (progress) => self.postMessage({ progress }));
      self.postMessage({ result });
    } catch (e) {
      self.postMessage({ error: e.message });
    }
  };
}
function run(data, target) {
  cancel();
  stop();
  showError("");
  if (!$("settings").reportValidity()) return;
  const opts = { ...config(), ...data.mapping };
  $("progress").hidden = false;
  txt("work", "正在本地校验文件、哈希和坐标…");
  $("progress").scrollIntoView({ block: "center" });
  const code = fieldEngine.toString() + "\n(" + workerMain.toString() + ")();";
  const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
  job = new Worker(url);
  URL.revokeObjectURL(url);
  job.onerror = () => {
    cancel();
    showError("分析线程启动失败，请使用新版 Chrome 或 Edge 打开本地 HTML。");
  };
  job.onmessage = ({ data: msg }) => {
    if (msg.progress) {
      const p = msg.progress;
      txt("work", `Agent 正在检查 ${p.pair.join(" · ")}　${p.step} / ${p.total}`);
      return;
    }
    cancel();
    if (msg.error) {
      showError(
        msg.error + "。本次未生成报告。" + ($("workspace").hidden ? "" : "下方保留上一次成功的结果。"),
      );
      return;
    }
    source = data;
    report = msg.result.report;
    tracks = msg.result.tracks;
    $("workspace").hidden = false;
    $("landing").hidden = true;
    $("presets").hidden = !["utias", "dat"].includes(data.type);
    $("pending").hidden = false;
    dirty();
    const meta = report.meta;
    txt("source", data.label + "　 /　" + nice(meta.count) + " ROWS");
    txt(
      "quality",
      `${meta.files.map((f) => f.name).join("、")}。时间原点 ${fmt(meta.origin, 6)} s。重复 ${meta.duplicates} 条，逆序 ${meta.unordered} 次，超限间隔 ${meta.robots.reduce((s, r) => s + r.gaps, 0)} 个。CSV 按 ${report.options.timeUnit}、${report.options.lengthUnit} 解析。DAT 固定秒、米。`,
    );
    const hits = report.pairs.filter((p) => p.status === "inside").length;
    const flips = report.pairs.filter((p) => p.status === "flip").length;
    const unresolved = report.pairs.filter((p) => ["missing", "unknown"].includes(p.status)).length;
    const metrics = [
      ["机器人 / 配对", `${tracks.length} / ${report.pairs.length}`],
      ["全域命中 · 对", hits],
      ["时差敏感 · 对", flips],
      ["待补证或无交集", unresolved],
      [
        "实际探测 / 预算",
        `${report.pairs.reduce((n, p) => n + p.probes.length, 0)} / ${report.pairs.length * opts.budget}`,
      ],
    ];
    $("summary").replaceChildren(
      ...metrics.map(([key, value]) => {
        const block = el("div", "", "metric");
        block.append(el("span", key), el("strong", value));
        return block;
      }),
    );
    $("rank").replaceChildren(
      ...report.pairs.map((p) => {
        const b = el("button");
        b.append(
          el("span", nameOf(p)),
          el("strong", p.probes.length ? fmt(p.probes[0].min) + " m" : "—"),
          badge(p.status),
        );
        b.onclick = () => choose(p);
        return b;
      }),
    );
    choose(report.pairs.find((p) => p.ids.join(",") === target) || report.pairs[0]);
    window.scrollTo(0, 0);
  };
  job.postMessage({ files: data.files, opts });
}
function choose(p) {
  pair = p;
  view = p.ids.map((id) => tracks.find((a) => a.id === id));
  const r = report.options;
  Array.from($("rank").children).forEach((b, i) => b.classList.toggle("active", p === report.pairs[i]));
  txt("pair", nameOf(p));
  $("status").replaceChildren(badge(p.status));
  $("probe").replaceChildren(
    ...p.probes.map((item, i) => new Option(`探测 ${i + 1} · ${deltaText(item)}`, i)),
  );
  const nominal = p.probes[0];
  $("event").replaceChildren(
    new Option(`零时差 · ${nominal?.episodes || 0} 次接近`, ""),
    ...(nominal?.events || []).map((item, i) => new Option(`#${i + 1} · ${sec(item.time)}`, i)),
  );
  txt(
    "coverage",
    `共同时段 ${fmt(p.covered)} / ${fmt(p.duration)} s，分为 ${p.windows} 段。排除断档及边缘时段。时间从 ${fmt(report.meta.origin, 6)} s 起算。`,
  );
  const valid = !!nominal;
  for (const id of ["slice", "play", "closest", "scrub", "probe", "zoom"]) $(id).disabled = !valid;
  $("event").disabled = !nominal?.episodes;
  const line = valid
    ? `在 ±${r.skew} ms 时差和每车 ${r.error} m 误差下，最近中心距的保守范围为 ${fmt(p.lower, 5)} – ${fmt(p.upper, 5)} m。筛查线为 ${r.radius} m。`
    : "两车没有可在整个时差范围内连续比较的共同片段。";
  const decisions = {
    inside: "每一种允许的时差下都至少有一次接近，具体时刻可能不同。",
    outside: "在可分析的时段内，没有一种允许的时差会触及筛查线。",
    flip: "至少有两种时间对齐方式给出相反结论。",
    unknown: "当前证据不足以确定是否接近。",
    missing: "",
  };
  txt("answer", line + decisions[p.status]);
  const hit = p.probes.find((x) => x.min + 2 * r.error <= r.radius),
    miss = p.probes.find((x) => x.min - 2 * r.error > r.radius);
  const suggestions = {
    inside: "建议调取最近时刻前后 10 秒的视频与机身尺寸，核实实际间隙。",
    outside: "如需排除漏报，请补查断档及未覆盖时段。未达到阈值不代表全程安全。",
    flip: `对照 ${hit && deltaText(hit)} 与 ${miss && deltaText(miss)} 两次探测。优先核对时钟同步记录。`,
    unknown:
      r.skew && p.probes.length < 65
        ? "可增加每对探测预算。若位置误差仍跨越阈值，需要精度更高的定位记录。"
        : "需要精度更高的位置或时钟记录。",
    missing: "检查时间单位、记录时段和时钟原点。不要为了得到结果随意跨越长时间断档。",
  };
  let guidance = suggestions[p.status];
  if (["flip", "unknown"].includes(p.status) && p.sufficientSkewMs > 0) {
    guidance +=
      " 在当前可用时段内，若能证明相对时差绝对值小于 " +
      p.sufficientSkewMs +
      " ms，零时差判断就能保持。这是充分条件，调整参数重跑会重新划定时段。";
  }
  txt("next", guidance);
  $("log").replaceChildren(
    ...p.probes.map((q, i) => {
      const row = el("tr"),
        cell = el("td"),
        b = el("button", "#" + (i + 1) + " ↗", "link");
      b.onclick = () => select(i);
      cell.append(b);
      row.append(
        cell,
        el("td", deltaText(q)),
        el("td", fmt(q.min, 6) + " m"),
        el("td", fmt(q.after.lower, 5) + " – " + fmt(q.after.upper, 5)),
        el("td", labels[q.after.status]),
      );
      return row;
    }),
  );
  select(0);
}
function select(index, eventIndex = "") {
  stop();
  probe = pair.probes[index];
  $("probe").value = index;
  $("event").value = eventIndex;
  [...$("log").rows].forEach((r, i) => r.classList.toggle("chosen", i === index));
  const legend = $("legend");
  legend.replaceChildren();
  $("lines").replaceChildren();
  if (!probe) {
    draw();
    return;
  }
  focus = eventIndex === "" ? probe.time : probe.events[eventIndex].time;
  const h = probe.delta / 2;
  const spans = engine.overlap(...view, report.options.skew / 1000);
  const [l, r] = spans.find(([a, b]) => focus >= a - 1e-9 && focus <= b + 1e-9);
  start = Math.max(l, focus - 10);
  end = Math.min(r, focus + 10);
  t = focus;
  for (const [i, a] of view.entries()) {
    const label = el("span", "● " + a.id + "　");
    label.style.color = colors[i];
    legend.append(label);
    const time = focus + (i ? h : -h);
    const j = engine.locate(a.rows, time),
      block = el("div");
    block.append(el("b", a.id + "　" + sec(time)));
    for (const point of a.rows.slice(j, j + 2)) {
      const { name } = report.meta.files[point.file];
      block.append(
        el("br"),
        document.createTextNode(
          `${name} #${point.line}　${fmt(point.t, 6)} s　(${fmt(point.x, 5)}, ${fmt(point.y, 5)})`,
        ),
      );
    }
    $("lines").append(block);
  }
  txt("window", `${fmt(start, 2)} – ${fmt(end, 2)} s`);
  zoom = true;
  draw();
}
function canvas(id) {
  const c = $(id),
    w = c.clientWidth,
    h = c.clientHeight,
    dpr = Math.min(2, devicePixelRatio || 1);
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
  }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  return { g, w, h };
}
function at(a, u) {
  const rows = a.rows,
    i = engine.locate(rows, u);
  if (Math.abs(u - rows[i].t) < 1e-9) return rows[i];
  if (Math.abs(u - rows[i + 1].t) < 1e-9) return rows[i + 1];
  if (
    u < rows[0].t - 1e-9 ||
    u > rows.at(-1).t + 1e-9 ||
    rows[i + 1].t - rows[i].t > report.options.gap + engine.clockTolerance(report.meta.origin)
  )
    return null;
  return engine.point(rows, i, u);
}
function positions(time) {
  return view.map((a, i) => at(a, time + ((i ? 1 : -1) * probe.delta) / 2));
}
function distance(ps) {
  return Math.hypot(ps[0].x - ps[1].x, ps[0].y - ps[1].y);
}
function path(g, points, color, width = 1, dash = []) {
  g.beginPath();
  points.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
  g.strokeStyle = color;
  g.lineWidth = width;
  g.setLineDash(dash);
  g.stroke();
  g.setLineDash([]);
}
function dot(g, x, y, r, fill, stroke) {
  g.beginPath();
  g.arc(x, y, r, 0, Math.PI * 2);
  g.fillStyle = fill;
  g.fill();
  if (stroke) {
    g.strokeStyle = stroke;
    g.lineWidth = 2;
    g.stroke();
  }
}
function draw() {
  if ($("workspace").hidden) return;
  const { g, w, h } = canvas("map");
  if (!probe) {
    canvas("chart");
    txt("clock", "无有效时段");
    txt("dist", "—");
    txt("window", "");
    return;
  }
  const ps = positions(t),
    d = distance(ps),
    radius = report.options.radius;
  txt("clock", sec(t));
  txt("dist", fmt(d, 4) + " m");
  $("dist").style.color = d <= radius ? "#ffaa83" : "#d9f8f3";
  $("scrub").value = (10000 * (t - start)) / (end - start);
  txt("zoom", zoom ? "查看全场" : "聚焦两车");
  let minX = Infinity,
    maxX = -Infinity,
    minY = Infinity,
    maxY = -Infinity;
  const include = ({ x, y }) => {
    minX = Math.min(x, minX);
    maxX = Math.max(x, maxX);
    minY = Math.min(y, minY);
    maxY = Math.max(y, maxY);
  };
  const trails = view.map((a, i) => {
    const points = [];
    for (let k = 0; k <= 160; k++) {
      const u = start + ((end - start) * k) / 160;
      const p = positions(u)[i];
      if (p) {
        include(p);
        points.push([p, u]);
      }
    }
    return points;
  });
  const others = tracks
    .filter((a) => !view.includes(a))
    .map((a) => [a.id, at(a, t)])
    .filter(([, p]) => p);
  ps.forEach(include);
  if (!zoom) others.forEach(([, p]) => include(p));
  const scale = Math.min((w - 75) / Math.max(0.4, maxX - minX), (h - 123) / Math.max(0.4, maxY - minY));
  const X = (x) => w / 2 + scale * (x - (minX + maxX) / 2),
    Y = (y) => h / 2 - scale * (y - (minY + maxY) / 2);
  const pixel = (p) => [X(p.x), Y(p.y)];
  const step =
    10 ** Math.floor(Math.log10(75 / scale)) *
    (75 / scale / 10 ** Math.floor(Math.log10(75 / scale)) > 4 ? 5 : 1);
  const size = step * scale;
  for (let x = X(0) % size; x < w; x += size)
    path(
      g,
      [
        [x, 0],
        [x, h],
      ],
      "#263b50",
    );
  for (let y = Y(0) % size; y < h; y += size)
    path(
      g,
      [
        [0, y],
        [w, y],
      ],
      "#263b50",
    );
  g.font = "12px Consolas,monospace";
  g.fillStyle = "#c4d2dc";
  path(
    g,
    [
      [w - 22 - size, h - 60],
      [w - 22, h - 60],
    ],
    "#c4d2dc",
    2,
  );
  g.textAlign = "right";
  g.fillText(Number(step.toPrecision(3)) + " m", w - 22, h - 67);
  if (!zoom)
    for (const [id, p] of others) {
      const [x, y] = pixel(p);
      dot(g, x, y, 5, "#9faec1");
      g.fillStyle = "#bfcbd8";
      g.fillText(id.slice(0, 14), x - 9, y + 3);
    }
  for (const [i, points] of trails.entries()) {
    const past = points.filter(([, u]) => u < t).map(([p]) => pixel(p)),
      future = points.filter(([, u]) => u > t).map(([p]) => pixel(p));
    path(g, [...past, pixel(ps[i])], colors[i], 2.6);
    path(g, [pixel(ps[i]), ...future], colors[i], 1.6, [4, 6]);
  }
  const [a, b] = ps.map(pixel);
  if (radius * scale < 2 * Math.max(w, h)) dot(g, ...a, radius * scale, "#fb86540e", "#fca37760");
  path(g, [a, b], "#f7f9fc", 1.5, [3, 4]);
  ps.forEach((p, i) => {
    const [x, y] = pixel(p);
    dot(g, x, y, 13, colors[i] + "32");
    dot(g, x, y, 7, colors[i], "#fff");
    g.fillStyle = colors[i];
    g.textAlign = x > w - 75 ? "right" : x < 75 ? "left" : "center";
    g.font = "bold 13px Consolas,monospace";
    g.fillText(view[i].id.slice(0, 14), x, y + (i ? 27 : -18));
  });
  plot(radius);
}
function plot(radius) {
  const { g, w, h } = canvas("chart");
  const times = [start, end, focus, t];
  view.forEach((a, i) => {
    const shift = ((i ? 1 : -1) * probe.delta) / 2;
    for (
      let j = engine.locate(a.rows, start + shift) + 1;
      j < a.rows.length && a.rows[j].t - shift < end;
      j++
    ) {
      if (times.length > 4500) break;
      times.push(a.rows[j].t - shift);
    }
  });
  for (let i = 1; i < 180; i++) times.push(start + ((end - start) * i) / 180);
  const series = times.sort((a, b) => a - b).map((u) => [u, distance(positions(u))]);
  const max = Math.max(radius, ...series.map((a) => a[1])) * 1.2;
  const x = (u) => 2 + ((u - start) / (end - start)) * (w - 4),
    y = (d) => h - 9 - (d / max) * (h - 18);
  path(
    g,
    series.map(([u, d]) => [x(u), y(d)]),
    "#227e91",
    1.8,
  );
  path(
    g,
    [
      [0, y(radius)],
      [w, y(radius)],
    ],
    "#ee6438",
    1.4,
    [4, 4],
  );
  g.fillStyle = "#b8451a";
  g.font = "11px Consolas,monospace";
  g.fillText(radius + " m", 4, y(radius) - 4);
  path(
    g,
    [
      [x(t), 3],
      [x(t), h],
    ],
    "#364858",
  );
  dot(g, x(t), y(distance(positions(t))), 4, "#143652", "#fff");
}
function dirty() {
  $("pending").hidden = !report || !Object.entries(config()).some(([k, v]) => report.options[k] !== v);
}
function filesReady(list) {
  selected = Array.from(list);
  if (!$("importer").open) $("importer").showModal();
  const valid =
    selected.length > 0 &&
    selected.length <= 32 &&
    selected.reduce((n, f) => n + (f.size ?? f.text.length), 0) <= engine.maxBytes;
  $("submitFiles").disabled = !valid;
  txt(
    "selected",
    valid ? selected.map((f) => f.name).join(" · ") : "请选择 1–32 个文件，合计不超过 64 MiB",
  );
}
function loadReal() {
  if (!offline) {
    $("guide").showModal();
    return;
  }
  const analyze = () => {
    preset();
    run({ files: window.utiasData, label: "UTIAS　/　MR.CLAM 01　·　实测定位", type: "utias" });
  };
  if (window.utiasData) return analyze();
  const script = document.createElement("script");
  script.src = "../.local/utias.js";
  script.onload = analyze;
  script.onerror = () => {
    $("guide").showModal();
    showError("尚未准备本地实测包。可直接导入五份 DAT 或按指南下载。");
  };
  document.head.append(script);
}
if (offline) $("sim").href = "simulation-lab.html";
else document.querySelectorAll(".sample").forEach((b) => (b.textContent = "UTIAS 数据指南"));
$("help").onclick = $("aboutSample").onclick = () => $("guide").showModal();
document.querySelectorAll(".close").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
document.querySelectorAll(".pick").forEach(
  (b) =>
    (b.onclick = () => {
      $("files").value = "";
      $("files").click();
    }),
);
document.querySelectorAll(".sample").forEach((b) => (b.onclick = loadReal));
document
  .querySelectorAll(".template")
  .forEach((b) => (b.onclick = () => save("crossing.csv", sampleCSV, "text/csv")));
document.querySelectorAll(".toy").forEach(
  (b) =>
    (b.onclick = () => {
      preset();
      run({
        type: "toy",
        files: [{ name: "crossing.csv", text: sampleCSV }],
        label: "教学样例　/　四行交叉轨迹",
      });
    }),
);
$("change").onclick = () => {
  stop();
  cancel();
  preset();
  $("mapping").reset();
  source = report = tracks = pair = probe = null;
  selected = [];
  view = [];
  $("workspace").hidden = true;
  $("landing").hidden = false;
  showError("");
};
$("files").onchange = (e) => {
  if (e.target.files.length) filesReady(e.target.files);
};
document.ondragover = (e) => e.preventDefault();
document.ondrop = (e) => {
  e.preventDefault();
  if (e.dataTransfer.files.length && !$("guide").open) filesReady(e.dataTransfer.files);
};
$("edit").onclick = () => filesReady(source.files);
$("mapping").onsubmit = (e) => {
  e.preventDefault();
  const mapping = {
    columns: cols.map((id) => $(id).value),
    timeUnit: $("timeUnit").value,
    lengthUnit: $("lengthUnit").value,
  };
  const isSet =
    selected.length === 5 &&
    [1, 2, 3, 4, 5].every((i) => selected.some((f) => f.name === `Robot${i}_Groundtruth.dat`));
  $("importer").close();
  run({
    type: isSet ? "dat" : "upload",
    label: `外部日志　/　${selected.length} FILES`,
    files: selected,
    mapping,
  });
};
$("cancel").onclick = cancel;
$("settings").oninput = dirty;
$("settings").onsubmit = (e) => {
  e.preventDefault();
  run(source, pair.ids.join(","));
};
$("reset").onclick = () => {
  preset();
  dirty();
};
$("flipPreset").onclick = () => {
  preset();
  $("radius").value = "1.10";
  run(source, "R1,R3");
};
$("lossPreset").onclick = () => {
  preset();
  $("budget").value = "1";
  run(source, "R2,R3");
};
$("probe").onchange = () => select(Number($("probe").value));
$("event").onchange = () => select(0, $("event").value);
$("zoom").onclick = () => {
  zoom = !zoom;
  draw();
};
$("closest").onclick = () => select(Number($("probe").value));
$("scrub").oninput = () => {
  stop();
  t = start + ((end - start) * Number($("scrub").value)) / 10000;
  draw();
};
$("chart").onclick = (e) => {
  if (probe) {
    stop();
    t = start + ((end - start) * e.offsetX) / $("chart").clientWidth;
    draw();
  }
};
$("play").onclick = () => {
  if (frame) return stop();
  if (t >= end - 1e-6 || Math.abs(t - focus) < 1e-6) t = start;
  txt("play", "Ⅱ");
  let last = performance.now();
  function step(now) {
    t = Math.min(end, t + ((now - last) / 1000) * Math.min(1, (end - start) / 4));
    last = now;
    draw();
    if (t >= end) stop();
    else frame = requestAnimationFrame(step);
  }
  frame = requestAnimationFrame(step);
};
window.addEventListener("resize", draw);
$("export").onclick = () =>
  save("aislepilot-evidence.json", JSON.stringify(report, null, 2), "application/json");
$("csv").onclick = () =>
  csv("aislepilot-pairs.csv", [
    [
      "robot_a",
      "robot_b",
      "status",
      "nominal_min_m",
      "time_s",
      "episodes",
      "lower_m",
      "upper_m",
      "covered_s",
      "overlap_s",
      "probes",
      "threshold_m",
      "skew_ms",
      "error_m",
      "gap_s",
    ],
    ...report.pairs.map((p) => [
      ...p.ids,
      p.status,
      p.probes[0]?.min,
      p.probes[0]?.time,
      p.probes[0]?.episodes,
      p.lower,
      p.upper,
      p.covered,
      p.duration,
      p.probes.length,
      report.options.radius,
      report.options.skew,
      report.options.error,
      report.options.gap,
    ]),
  ]);
$("slice").onclick = () =>
  csv("aislepilot-window.csv", [
    ["time", "robot_id", "x", "y", "source", "line"],
    ...view.flatMap((a, i) =>
      a.rows
        .filter((p) => Math.abs(p.t - (focus + ((i ? 1 : -1) * probe.delta) / 2)) <= 10)
        .map((p) => [p.t, a.id, p.x, p.y, report.meta.files[p.file].name, p.line]),
    ),
  ]);

// Compare independent tracker outputs without pooling their rows.
let dualFiles, dualReport, dualWorker;
const reviews = {
  missing: "缺少记录",
  conflict: "稳定但相反",
  agree: "稳定且一致",
  unresolved: "待补证",
};
function clearReview() {
  dualWorker?.terminate();
  dualWorker = null;
  dualReport = null;
  $("dualResult").hidden = true;
  txt("dualMessage", "");
}
function displayReview(result) {
  dualReport = result;
  const rows = result.selected;
  const n = (state) => rows.filter((q) => q.state === state).length;
  txt(
    "dualMessage",
    `主记录有 ${nice(result.eligible)} 个完整配对窗口，排除 ${nice(result.excluded)} 个。已复核 ${nice(rows.length)} 个，零时差分歧 ${rows.filter((q) => q.disagree).length} 个，稳定但相反 ${n("conflict")} 个，待补证 ${n("unresolved")} 个，缺少记录 ${n("missing")} 个。`,
  );
  $("dualResult").hidden = false;
  function show(q, i) {
    txt(
      "dualTitle",
      `#${i + 1}　${nameOf(q)}　·　${q.start.toFixed(3)} – ${(q.start + result.options.window).toFixed(3)} s`,
    );
    $("sources").replaceChildren(
      ...[q.left, q.right].map((x, j) => {
        const card = el("article");
        card.append(el("small", result.sources[j].files[0].name));
        if (!x) card.append(el("p", "无完整覆盖"));
        else {
          card.append(
            el("b", fmt(x.min, 6) + " m　"),
            badge(x.status),
            el("div", `零时差最近时刻 ${fmt(x.time, 5)} s　·　${x.probes} 次探测`),
            el(
              "div",
              `原始行 ${q.ids[0]} #${x.lines[0].join("–")}　${q.ids[1]} #${x.lines[1].join("–")}`,
            ),
          );
        }
        return card;
      }),
    );
    const explain = {
      missing: "第二份记录未覆盖这对车的完整窗口。请核对 ID、时间起点或丢帧。",
      conflict: "两套结果各自对时差稳定，却给出相反结论。应回查传感器和标定，不能指定任一套为真值。",
      agree: "两套记录的判断在当前时差模型内一致。仍需机身轮廓和独立观测才能判断实际接触。",
      unresolved: "至少一套记录无法排除时差影响。建议复查时间对齐和位置误差，保留判断。",
    };
    const trim = q.trims?.find((item) => !item.disagree);
    let note = "";
    if (trim) {
      note =
        " 追加复核发现，窗口两端各缩短 " +
        trim.ms +
        " ms 后，两份记录的最小距离分别为 " +
        trim.minima.map((x) => fmt(x, 6)).join(" 和 ") +
        " m，零时差分歧消失。请优先查看窗口边缘。";
    } else if (q.trims?.length) {
      note = " 追加复核了 " + q.trims.length + " 种窗口裁剪，零时差分歧依然存在。";
    }
    txt(
      "dualNote",
      (q.right ? (q.disagree ? "零时差下两套追踪器给出相反判断。" : "零时差下判断一致。") : "") +
        explain[q.state] +
        note,
    );
    [...$("dualRows").rows].forEach((tr, j) => tr.classList.toggle("chosen", i === j));
  }
  const top = rows.slice(0, 200);
  $("dualRows").replaceChildren(
    ...top.map((q, i) => {
      const tr = el("tr"),
        td = el("td"),
        b = el("button", `#${i + 1} ↗`, "link");
      b.type = "button";
      b.onclick = () => show(q, i);
      td.append(b);
      tr.append(
        td,
        el("td", fmt(q.start)),
        el("td", nameOf(q)),
        el("td", fmt(q.left.min, 5)),
        el("td", q.right ? fmt(q.right.min, 5) : "—"),
        el("td", !q.right ? "—" : q.disagree ? "分歧" : "一致"),
        el("td", reviews[q.state]),
      );
      return tr;
    }),
  );
  txt(
    "dualLimit",
    `表中显示前 ${top.length} 项。时段列为起始秒数，每段 5 秒。复核结果仅代表本次选择的窗口。`,
  );
  show(rows[0], 0);
}
function launchReview() {
  clearReview();
  if (!dualFiles?.[0] || !dualFiles?.[1])
    return txt("dualMessage", "请先选择两份 CSV，或点击上方样例。");
  if (dualFiles.reduce((s, f) => s + (f.size ?? f.text.length), 0) > engine.maxBytes)
    return txt("dualMessage", "两份文件合计需小于等于 64 MiB。");
  const opts = { radius: Number($("dualRadius").value), fraction: Number($("dualBudget").value) };
  if ($("dualStart").value) opts.start = Number($("dualStart").value);
  txt("dualMessage", "正在校验文件，并按主记录排定复核顺序…");
  const url = URL.createObjectURL(
    new Blob(
      [fieldEngine.toString(), "\n", reviewEngine.toString(), "\n(", workerMain.toString(), ")()"],
      { type: "text/javascript" },
    ),
  );
  dualWorker = new Worker(url);
  URL.revokeObjectURL(url);
  dualWorker.onerror = () => {
    clearReview();
    txt("dualMessage", "无法启动计算线程。请用新版桌面浏览器重试。");
  };
  dualWorker.onmessage = ({ data }) => {
    clearReview();
    if (data.error) return txt("dualMessage", data.error);
    displayReview(data.result);
  };
  dualWorker.postMessage({ files: dualFiles, opts, dual: true });
}
$("dualOpen").onclick = () => $("dual").showModal();
$("dual").onclose = () => {
  if (dualWorker) clearReview();
};
$("dualExport").onclick = () =>
  save("aislepilot-cross-check.json", JSON.stringify(dualReport, null, 2), "application/json");
$("dualForm").onsubmit = (e) => {
  e.preventDefault();
  launchReview();
};
$("dualForm").oninput = (e) => {
  clearReview();
  if (e.target.type === "file") {
    dualFiles = [$("primaryFile").files[0], $("otherFile").files[0]];
  }
};
function demoReview(files, start) {
  $("dualForm").reset();
  $("dualStart").value = start;
  dualFiles = files;
  launchReview();
}
$("dualToy").onclick = () => {
  const toy = (width) =>
    [
      "time,robot_id,x,y",
      ...Array.from({ length: 51 }, (_, i) => `${i / 10},A,0,0\n${i / 10},B,${width},0`),
    ].join("\n");
  demoReview(
    [
      { name: "教学 A.csv", text: toy(0.28) },
      { name: "教学 B.csv", text: toy(0.32) },
    ],
    0,
  );
};
$("sslSample").onclick = () => {
  const load = () => demoReview(window.sslData, 10.5);
  if (window.sslData) return load();
  clearReview();
  if (!offline)
    return txt("dualMessage", "本地服务请手动导入两份追踪 CSV。离线 HTML 可加载已准备的实测包。");
  const script = el("script");
  script.src = "../.local/ssl.js";
  script.onload = load;
  script.onerror = () => {
    txt("dualMessage", "尚未准备比赛日志，请按数据准备说明操作。");
    $("dual").querySelector("details").open = true;
  };
  document.head.append(script);
};
