"use strict";
const $ = (id) => document.getElementById(id);
const presets = [
  [8, 60],
  [31, 125],
  [20007, 60],
  [20310, 60],
  [20672, 60],
];
const choices = [
  "One decisive test",
  "Full shift",
  "Two tests",
  "A tie or a gain?",
  "Inconclusive",
  "Custom seed",
];
const cn = ["一次测试", "完整班次", "两次测试", "持平还是改善？", "证据仍不足", "自选种子"];
const original = [...document.querySelectorAll("[data-zh]")].map((el) => [el, el.textContent]);
const zhDefault = navigator.language.startsWith("zh");
let zh = zhDefault,
  d,
  changed = true,
  timer,
  steps = 0;
const tr = (en, z) => (zh ? z : en);
const signed = (n) => (n > 0 ? "+" + n : String(n));
const colors = ["#60e1c3", "#ffbf64", "#bca8ff"];
const point = ([x, y]) => [30 + 40 * (x - 1), 29 + 40 * (y - 1)];
const pos = ([x, y], shape) => `<g transform="translate(${x} ${y})">${shape}</g>`;
const label = (word, color = "#b6c5d8", size = 14) =>
  `<text y="5" fill="${color}" text-anchor="middle" font-family="Consolas,monospace" font-size="${size}" font-weight="bold">${word}</text>`;
function floor() {
  let html = '<rect x="10" y="9" width="600" height="360" fill="#1c354e" stroke="#49647e" rx="5"/>';
  for (let i = 1; i < 15; i++) html += `<path d="M${10 + i * 40} 9v360" stroke="#2b445c"/>`;
  for (let i = 1; i < 9; i++) html += `<path d="M10 ${9 + i * 40}h600" stroke="#2b445c"/>`;
  for (const p of d.layout.shelves)
    html += pos(
      point(p),
      `<rect x="-18" y="-15" width="36" height="35" rx="4" fill="#0f2134"/><rect x="-18" y="-18" width="36" height="34" rx="3" fill="#47617a" stroke="#67839c"/><path d="M-3 -18v34h6v-34" fill="#557088"/><path d="M-13 10h9" stroke="#9ab0c4" stroke-width="3"/>`,
    );
  for (const p of d.layout.docks)
    html += pos(
      point(p),
      '<path d="M-12 -14h26v28h-26" stroke="#a5bdcf" fill="#3a5673" stroke-width="2"/>' + label("D"),
    );
  return html;
}
function drawMap(i, t) {
  const side = i ? "right" : "left";
  const scene = changed ? d.alternatives[i] : d.factual;
  const w = d.witnesses[i];
  let h = floor();
  const focus = scene.positions[t];
  for (const [k, xy] of Object.entries(d.layout.gates))
    if (scene.closed[t].includes(k))
      h += pos(
        point(xy),
        `<rect x="-16" y="-16" width="32" height="32" rx="4" fill="#713e38" stroke="#ff956c" stroke-width="2"/>${label("×", "#ffba91", 24)}`,
      );
  focus.forEach((xy, r) => {
    const path = scene.positions
      .slice(Math.max(t - 10, 0), t + 1)
      .map((f) => point(f[r]).join(","))
      .join(" ");
    h += `<polyline points="${path}" fill="none" stroke="${colors[r]}" stroke-width="4" stroke-linecap="round" stroke-dasharray="5 7"/>`;
  });
  focus.forEach((xy, r) => {
    const other = d.alternatives[1 - i].positions[t][r];
    const differs = changed && String(xy) !== String(other);
    const stalled =
      !changed &&
      r === Number(d.removed.target[1]) - 1 &&
      t >= d.removed.at &&
      t < d.removed.at + d.removed.duration;
    h += pos(
      point(xy),
      `${differs ? '<circle r="25" fill="#ffb45033" stroke="#ffba68" stroke-width="3"/>' : ""}<rect x="-16" y="-16" width="32" height="32" rx="9" fill="${colors[r]}" stroke="#0e2336" stroke-width="2"/>${label("R" + (r + 1), "#11273d", 17)}${stalled ? '<circle cx="12" cy="-12" r="9" fill="#ef5525"/><path d="M9 -16v8m6-8v8" stroke="white" stroke-width="3"/>' : ""}`,
    );
  });
  $(side).innerHTML = h;
  $(side + "Name").textContent = `${tr("Twin", "模型")} ${i ? "B" : "A"}  ·  #${w.id}`;
  const delta = changed ? w.delta : 0;
  $(side + "Score").style.color = delta > 0 ? "#7bead1" : delta < 0 ? "#ffad91" : "#d9e7f3";
  $(side + "Score").textContent =
    `T${d.end}　${changed ? w.points : d.observed} ${tr("pts", "分")}  (${signed(delta)})`;
  $(side + "Rules").innerHTML = w.orders
    .map(
      (str, j) =>
        `<span>R${j + 1}  ${str === d.witnesses[1 - i].orders[j] ? str : `<b>${str}</b>`}</span>`,
    )
    .join("");
}
function render() {
  const t = Number($("time").value);
  $("history").classList.toggle("active", !changed);
  $("change").classList.toggle("active", changed);
  $("tick").textContent = `T${t} / ${d.end}`;
  $("proof").textContent = tr(
    `Both match all ${d.end + 1} observed frames`,
    `两套规则均匹配全部 ${d.end + 1} 帧历史`,
  );
  $("jump").textContent = d.first_split
    ? tr(`First split · T${d.first_split} ↗`, `首处分歧 · T${d.first_split} ↗`)
    : tr("Jump to end", "跳至末帧");
  [0, 1].forEach((i) => drawMap(i, t));
  const paused = d.removed.target;
  const different = d.alternatives[0].positions[t].flatMap((xy, i) =>
    String(xy) !== String(d.alternatives[1].positions[t][i]) ? ["R" + (i + 1)] : [],
  );
  let info = tr("Identical positions at this tick.", "当前帧三台机器人的位置一致。");
  if (!changed)
    info = tr(
      `Recorded: ${paused} pauses at T${d.removed.at} for ${d.removed.duration} ticks. Both controllers reproduce this log.`,
      `原记录中，${paused} 从 T${d.removed.at} 起停机 ${d.removed.duration} 步。两套规则都精确复现了这份日志。`,
    );
  else if (different.length)
    info = tr(
      `Different positions: ${different.join(", ")}. The rings mark the divergence.`,
      `出现位置差异的机器人为 ${different.join("、")}。圆环标出了分歧。`,
    );
  const points = (changed ? d.alternatives : [d.factual, d.factual]).map((x) => x.points[t]);
  $("explanation").textContent =
    info +
    tr(
      `  Current score · A ${points[0]} / B ${points[1]}. Headers show end scores.`,
      ` 当前积分 A ${points[0]} / B ${points[1]}。上方显示期末积分。`,
    );
}
function showProbe() {
  let node = d.calibration,
    trail = [];
  for (let i = 0; i < steps; i++) {
    const answer = d.responses[i];
    trail.push(`${node.test[0]} → ${answer}`);
    node = node.answers[answer];
  }
  const r = node.signs.length === 1;
  const btn = $("probe");
  btn.disabled = !node.test;
  const name = tr(["lower", "unchanged", "higher"], ["下降", "不变", "上升"]);
  if (node.test) {
    const [bot, a, b] = node.test;
    $("prompt").textContent = tr(
      `Test ${bot} · ${a} or ${b} on a tie?`,
      `测试 ${bot} · 同等代价时选 ${a} 还是 ${b}？`,
    );
    btn.textContent = tr("Run simulated test", "执行模拟测试");
  } else {
    $("prompt").textContent = r
      ? tr(
          `All remaining rules agree · ${name[node.signs[0] + 1]}`,
          `剩余规则判断一致 · 得分${name[node.signs[0] + 1]}`,
        )
      : tr("Abstain · the evidence still conflicts", "暂不下结论 · 仍有分歧");
    btn.textContent = r ? tr("Sign resolved", "方向已确定") : tr("Budget spent", "次数用尽");
  }
  $("answers").textContent =
    (trail.length ? trail.join("  /  ") + "  ·  " : "") +
    tr(
      `${node.worlds} candidates left. ${steps} of 2 tests used.`,
      `剩余 ${node.worlds} 套规则。已用 ${steps} / 2 次测试。`,
    );
}
function translate() {
  document.documentElement.lang = zh ? "zh-CN" : "en";
  $("lang").textContent = zh ? "English" : "中文";
  for (const [el, english] of original) el.textContent = tr(english, el.dataset.zh);
  const previous = $("cases").selectedIndex;
  $("cases").replaceChildren();
  for (const [i, name] of tr(choices, cn).entries()) {
    if (window.snapshots && i === 5) continue;
    $("cases").add(new Option(`${name}${i < 5 ? "  ·  " + presets[i][0] : ""}`, String(i)));
  }
  $("cases").selectedIndex = Math.max(previous, 0);
  if (!d) return;
  $("eyebrow").textContent = `WEIGHTED   /   SEED ${d.seed}   /   T0 – T${d.end}`;
  const { gain, loss, flat } = d.sign_counts;
  $("title").textContent =
    gain && loss
      ? tr("Same log. Opposite verdicts.", "同一份日志，相反的结论。")
      : d.status === "ambiguous"
        ? tr("Same log. Different verdicts.", "同一份日志，不同的判断。")
        : tr("The log settles the direction.", "这份日志足以判断方向。");
  $("question").textContent = tr(
    `The fleet earned ${d.observed} points. Would preventing ${d.removed.target}’s T${d.removed.at} pause have helped?`,
    `车队原本得了 ${d.observed} 分。若避免 ${d.removed.target} 在 T${d.removed.at} 的停机，会更好吗？`,
  );
  $("numbers").innerHTML = [
    [d.candidates, tr("Prior profiles", "初始规则")],
    [d.matching, tr("Match the log", "匹配历史")],
    [d.paths, tr("Distinct replays", "反事实轨迹")],
  ]
    .map(([num, title]) => `<span><strong>${num.toLocaleString("en")}</strong>${title}</span>`)
    .join("");
  $("distribution").innerHTML = [loss, flat, gain]
    .map(
      (n, i) =>
        `<i style="width:${(100 * n) / d.matching}%;background:${["#dc653d", "#bac6d3", "#198778"][i]}"></i>`,
    )
    .join("");
  $("legend").innerHTML = [loss, flat, gain]
    .map(
      (n, i) => `<span>${tr(["Loss", "No change", "Gain"], ["下降", "持平", "改善"])[i]} · ${n}</span>`,
    )
    .join("");
  $("meaning").textContent = tr(
    "Counts are feasible rule profiles, not real-world odds. One matching replay cannot rule out the others.",
    "数量表示与记录相容的规则组合，不能直接当作现实概率。复现一条轨迹无法排除其他解释。",
  );
  $("notes").innerHTML = tr(
    `<p>Each robot has a fixed preference when equally short moves tie. NESW means north, east, south, west. Three robots and four directions give 24³ possible profiles. Every profile has the same planner. Only local tie order varies.</p><p>The displayed examples attain the minimum and maximum scores among compatible profiles. Dotted lines show the past ten moves. Ordinary orders earn one point on time and rush orders earn three. A pause can change later assignments. This does not imply downtime is desirable.</p><p>Tests read noiseless synthetic preferences. The agent seeks unanimous direction within two tests, assuming a uniform prior. It cannot identify every possible real controller. The dashboard shows fixed-profile runs. Version changes require a separate audit.</p>`,
    `<p>每台机器人遇到等价动作时有固定选择顺序。NESW 表示北、东、南、西。三台车共有 24³ 种组合。所有组合共享相同的调度器，仅底层平局顺序不同。</p><p>画面选取与历史相容的最低分和最高分实例。虚线显示过去十步。普通单按时得 1 分，急单按时得 3 分。停机会改变后续派单，个例不能作为主动停机的建议。</p><p>Agent 在均匀先验下选择最多两次无噪声的模拟比较，目标是让剩余规则对得分方向一致。只在假设范围内成立。演示使用固定规则，版本变化需要单独审计。</p>`,
  );
  showProbe();
  render();
}
function stop() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = "▶";
}
async function load() {
  stop();
  $("error").textContent = "";
  $("cases").disabled = true;
  const i = $("cases").selectedIndex;
  $("custom").hidden = i !== 5;
  const [seed, end] = presets[i] ?? [Number($("seed").value), Number($("end").value)];
  try {
    if (window.snapshots) d = window.snapshots[i];
    else {
      const response = await fetch("/api", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "twins", seed, end }),
      });
      const data = await response.json();
      if (!response.ok) throw Error(data.error);
      d = data;
    }
    steps = 0;
    changed = true;
    $("time").max = d.end;
    $("time").value = d.first_split ?? d.end;
    translate();
  } catch (e) {
    $("error").textContent = e.message;
  } finally {
    $("cases").disabled = false;
  }
}
$("back").hidden = !!window.snapshots;
$("lang").onclick = () => {
  zh = !zh;
  translate();
};
$("probe").onclick = () => {
  steps++;
  showProbe();
};
$("again").onclick = () => {
  steps = 0;
  showProbe();
};
$("change").onclick = () => {
  changed = true;
  render();
};
$("history").onclick = () => {
  changed = false;
  render();
};
$("jump").onclick = () => {
  stop();
  changed = true;
  $("time").value = d.first_split ?? d.end;
  render();
};
$("time").oninput = () => {
  stop();
  render();
};
$("play").onclick = () => {
  if (timer) {
    stop();
    return;
  }
  if (+$("time").value === d.end) $("time").value = 0;
  $("play").textContent = "Ⅱ";
  timer = setInterval(() => {
    $("time").value = Number($("time").value) + 1;
    render();
    if (+$("time").value === d.end) stop();
  }, 330);
};
$("export").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `audit-${d.seed}-${d.end}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1200);
};
$("cases").onchange = load;
$("custom").onsubmit = (e) => {
  e.preventDefault();
  load();
};
translate();
load();
