"use strict";
const $ = (id) => document.getElementById(id);
const glyphs = {
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  reset: "M4 4v6h6M4 10a8 8 0 1 1 1 7",
  next: "M5 5l10 7-10 7zM19 5v14",
  layers: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  prompt: "M4 6l6 6-6 6m9 0h7",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  play: "M7 4v16l13-8z",
  pause: "M6 5h4v14H6zm8 0h4v14h-4z",
};
const icon = (name) =>
  `<svg aria-hidden="true" viewBox="0 0 24 24" fill="${["play", "pause"].includes(name) ? "currentColor" : "none"}" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="${glyphs[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
const names = {
  nearest: "Nearest",
  deadline: "Deadline",
  weighted: "Weighted",
  rollout: "Rollout agent",
};
const colors = ["#57ddc3", "#ffbd58", "#b6a0ff"];
const params = () => ({
  seed: Number($("seed").value),
  mode: $("mode").value,
  policy: $("policy").value,
  edits,
});
let trace,
  edits = [],
  tick = 12,
  speed = 1,
  timer,
  version = 0,
  analysisId = 0;
const point = ([x, y]) => [64 + 48 * (x - 1), 32 + 48 * (y - 1)];
const at = (p, shape) => `<g transform="translate(${point(p).join(" ")})">${shape}</g>`;
const label = (txt, x = 0, y = 5, color = "#b3c3d5", size = 14) =>
  `<text x="${x}" y="${y}" fill="${color}" text-anchor="middle" font-family="Consolas,monospace" font-weight="bold" font-size="${size}">${txt}</text>`;
function baseMap(layout) {
  let src = `<defs>
  <pattern id="stripe" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="10" height="10" fill="#60382f"/><rect width="5" height="10" fill="#f67d59"/></pattern>
  <pattern id="ground" x="40" y="8" width="48" height="48" patternUnits="userSpaceOnUse"><rect width="48" height="48" fill="#1b2c40" stroke="#304158" stroke-width=".9"/><circle cx="24" cy="24" r="1.6" fill="#42566d"/></pattern></defs>
  <rect x="39" y="7" width="722" height="434" rx="8" fill="url(#ground)" stroke="#526378"/>`;
  for (const [i, p] of layout.bays.entries()) {
    src += at(
      p,
      `<path d="M-11 -12l10 12-10 12m12-24 10 12-10 12" stroke="#627891" stroke-width="3" fill="none"/>` +
        label("B" + (i + 1), -44, 5, "#7c90aa", 13),
    );
  }
  for (const [i, p] of layout.docks.entries()) {
    src += at(
      p,
      `<path d="M-10 -17h27v34h-27" stroke-width="3" stroke="#83a6c8" fill="#2a4560"/><path d="M-12 0H7M0 -7l7 7-7 7" stroke="#a9c6e3" stroke-width="2.5" fill="none"/>` +
        label("D" + (i + 1), 44, 5, "#9db4cc", 13),
    );
  }
  for (const [x, y] of layout.shelves) {
    if (layout.shelves.some(([a, b]) => (a == x - 1 && b == y) || (a == x && b == y - 1))) continue;
    let rack = `<rect x="-20" y="-17" width="88" height="136" rx="5" fill="#101d2e"/><rect x="-20" y="-21" width="88" height="136" rx="5" fill="#2d4054" stroke="#52687f"/>`;
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 2; j++) {
        const filled = (i * 5 + j * 3 + x + y) % 9;
        let color = filled === 3 ? "#88755c" : filled > 4 ? "#546d84" : "#455b71";
        rack += `<g transform="translate(${-14 + 40 * j},${-15 + 43 * i})"><rect y="3" width="36" height="36" rx="3" fill="#1c2d40"/><rect width="36" height="34" rx="3" fill="${color}" stroke="#748a9c" stroke-width=".75"/><path d="M16 0h5v34h-5z" fill="#b3c7d4" opacity=".16"/><path d="M4 27h9v3H4z" fill="#c6d6e1" opacity=".5"/></g>`;
      }
    }
    src += at([x, y], rack);
  }
  return src;
}
function draw(frame) {
  let src = "";
  for (const [name, p] of Object.entries(trace.layout.gates)) {
    const closed = frame.closed.includes(name);
    src += at(
      p,
      `<rect x="-20" y="-19" width="40" height="38" rx="4" fill="${closed ? "url(#stripe)" : "#273a50"}" stroke="${closed ? "#f88760" : "#586b82"}" stroke-dasharray="${closed ? "0" : "4 4"}"/>${closed ? '<rect x="-16" y="-11" width="32" height="22" rx="3" fill="#52291e"/>' : ""}` +
        label(name, 0, 5, closed ? "#fff" : "#91a5bc"),
    );
  }
  const gates = src;
  src = "";
  frame.robots.forEach((r, i) => {
    const points = trace.frames
      .slice(Math.max(tick - 11, 0), tick + 1)
      .map((f) => point(f.robots[i].pos).join(","))
      .join(" ");
    src += `<polyline points="${points}" stroke="${colors[i]}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="6 7" fill="none" opacity=".85"/>`;
    if (r.job)
      src += at(
        r.goal,
        `<circle r="16" stroke="${colors[i]}" stroke-width="2.5" stroke-dasharray="5 4" fill="${colors[i]}" fill-opacity=".16"/><circle r="4" fill="${colors[i]}"/>`,
      );
  });
  src += gates;
  frame.robots.forEach((r, i) => {
    src += at(
      r.pos,
      `<title>${r.name} · ${r.job || "Idle"}</title><rect x="-20" y="-20" width="40" height="40" rx="12" fill="#0d1d2d" stroke="${r.pause ? "#ff8057" : colors[i]}" stroke-width="2"/><rect x="-16" y="-16" width="32" height="32" rx="8" fill="${colors[i]}"/>` +
        label(r.name, 0, 5, "#102139", 16) +
        (r.pause
          ? `<circle cx="16" cy="-15" r="10" fill="#d74726"/><path d="M13 -20v10m6-10v10" stroke="white" stroke-width="3"/>`
          : ""),
    );
  });
  $("dynamic").innerHTML = src;
}
function table(headers, rows) {
  const head = headers.map((h) => `<th>${h}</th>`).join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${rows.map(([selected, ...cells]) => `<tr class="${selected ? "selected" : ""}">${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function reason(d) {
  const name = names[d.selected];
  if (!d.candidates.length)
    return `${name} is the fixed policy for this replay. Select Rollout agent for forecasts.`;
  const win = d.candidates.find((c) => c.policy === d.selected);
  let pool = d.candidates;
  for (const [field, what] of [
    ["points", "priority points"],
    ["drops", "deliveries"],
    ["flow", "total flow time"],
    ["changes", "reassignments"],
    ["moves", "moves"],
  ]) {
    const tied = pool.filter((c) => c[field] === win[field]);
    if (tied.length === 1)
      return `${name} wins on ${what}${pool.length < 3 ? " after a tie on points" : ""}. Forecast: ${win.points} points, ${win.drops} deliveries.`;
    pool = tied;
  }
  return `${name} selected by fixed tie order. The top forecasts match on all five metrics.`;
}
function show(t) {
  tick = t;
  const f = trace.frames[t];
  draw(f);
  $("tick").textContent = `T ${String(t).padStart(3, "0")} / 125`;
  const paused = f.robots.filter((r) => r.pause);
  $("incident").textContent = [
    ...f.closed.map((g) => g + " closed"),
    ...paused.map((r) => r.name + " paused"),
  ].join(" · ");
  $("slider").value = t;
  $("slider").style.background = `linear-gradient(to right,#f4592e ${t * 0.8}%,#dce3ec ${t * 0.8}%)`;
  const last = trace.frames
    .slice(0, t + 1)
    .reverse()
    .find((frame) => frame.decision);
  const d = last.decision;
  $("at").textContent = "T " + String(last.tick).padStart(3, "0");
  $("reason").textContent = reason(d);
  $("forecasts").innerHTML = d.candidates.length
    ? table(
        ["Candidate", "Points", "Drops", "Moves"],
        d.candidates.map((c) => [
          c.policy === d.selected,
          names[c.policy] + (c.policy === d.selected ? " ✓" : ""),
          c.points,
          c.drops,
          c.moves,
        ]),
      )
    : "";
  $("horizon").textContent = d.horizon
    ? `${d.horizon}-tick forecast · Released orders only`
    : "No lookahead";
  $("online").textContent = `${3 - paused.length} of 3 online`;
  $("activity").textContent = "Triggered by " + last.events.slice(-2).join(" · ");
  $("robots").innerHTML = f.robots
    .map(
      (r, i) =>
        `<div class="robot"><strong><i style="background:${colors[i]}"></i>${r.name}</strong><span>${r.pause ? `Paused · ${r.pause} ticks` : r.job ? (r.loaded ? "Delivering" : "Picking up") : "Idle"}</span><code>${r.job || "—"} ${r.job ? `→ (${r.goal.join(", ")})` : ""}</code></div>`,
    )
    .join("");
}
async function post(extra) {
  const res = await fetch("/api", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...params(), tick, ...extra }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Could not run this simulation");
  return data;
}
function stop() {
  clearInterval(timer);
  timer = null;
  $("play").innerHTML = icon("play");
  $("play").setAttribute("aria-label", "Play replay");
}
function play() {
  if (timer) {
    stop();
    return;
  }
  if (tick === 125) show(0);
  $("play").innerHTML = icon("pause");
  $("play").setAttribute("aria-label", "Pause replay");
  timer = setInterval(() => {
    show(tick + 1);
    if (tick === 125) stop();
  }, 410 / speed);
}
function message(err) {
  $("notice").hidden = !err;
  $("notice").textContent = err ? err.message : "";
}
async function diagnose() {
  const id = ++analysisId;
  $("recovery").textContent = "";
  $("diagnosis").textContent = "Replaying alternatives…";
  try {
    const { result: r } = await post({ action: "diagnose", order: $("order").value });
    if (id !== analysisId) return;
    const rows = [
      { ...r.observed, description: "Observed" },
      ...r.alternatives.map((a) => ({
        ...a,
        description: `Without ${a.removed.target} at T${a.removed.at}`,
      })),
    ];
    $("diagnosis").innerHTML = table(
      ["Scenario", `Due T${r.due}`, "Shift pts"],
      rows.map((a) => [
        false,
        a.description,
        a.delivery === null ? "Open" : `T${a.delivery} · ${a.on_time ? "on time" : "late"}`,
        a.points,
      ]),
    );
  } catch (err) {
    if (id === analysisId) $("diagnosis").textContent = err.message;
  }
}
async function load() {
  stop();
  message();
  const id = ++version;
  analysisId++;
  $("answer").hidden = true;
  $("lab").inert = true;
  try {
    if (!$("seed").checkValidity() || !$("seed").value)
      throw new Error("Use a seed between 0 and 999999.");
    const data = await post({ action: "replay" });
    if (id !== version) return;
    trace = data.trace;
    $("router").textContent = data.router;
    $("map").innerHTML = baseMap(trace.layout) + '<g id="dynamic"></g>';
    $("markers").replaceChildren();
    trace.incidents.forEach((e) => {
      const b = document.createElement("button");
      b.title = `T${e.at} · ${e.kind} ${e.target}`;
      b.ariaLabel = b.title;
      b.style.left = `calc(${e.at * 0.8}% - 4px)`;
      b.onclick = () => {
        stop();
        show(e.at);
      };
      $("markers").append(b);
    });
    $("undo").hidden = !edits.length;
    $("scores").innerHTML = table(
      ["Policy", "Points", "On time", "Delivered"],
      Object.entries(data.scores)
        .sort((a, b) => b[1].points - a[1].points)
        .map(([p, s]) => [
          p === trace.policy,
          names[p],
          `${s.points} / ${s.available}`,
          s.on_time,
          s.delivered,
        ]),
    );
    $("checks").textContent =
      `✓ ${trace.checked_steps} joint moves checked · ${trace.summary.decisions} dispatch decisions`;
    show(tick);
    diagnose();
  } catch (err) {
    message(err);
  } finally {
    if (id === version) $("lab").inert = false;
  }
}
async function ask() {
  stop();
  const answer = $("answer");
  answer.hidden = false;
  answer.textContent = "Running tool…";
  $("lab").inert = true;
  try {
    const { call, result: r } = await post({ action: "ask", request: $("request").value });
    if (call.tool === "explain") answer.textContent = `At T${r.tick} · ` + reason(r);
    else if (call.tool === "inspect")
      answer.textContent =
        `At T${r.tick} · ${Object.keys(r.done).length} delivered · ` +
        r.robots
          .map((bot) => `${bot.name} at (${bot.pos.join(", ")})${bot.pause ? " paused" : ""}`)
          .join(" · ");
    else if (call.tool === "compare")
      answer.textContent =
        "Full shift · " +
        Object.entries(r)
          .map(([p, s]) => `${names[p]} ${s.points} pts`)
          .join(" · ");
    else {
      answer.textContent = `T${r.event.at} · ${call.tool} ${call.target} for ${call.duration} ticks. Shift points ${r.before.points} → ${r.after.points}. On time ${r.before.on_time} → ${r.after.on_time}.`;
      const btn = document.createElement("button");
      btn.textContent = "View branch";
      btn.onclick = () => {
        edits.push(r.event);
        tick = r.event.at;
        load();
      };
      answer.append(btn);
    }
  } catch (err) {
    answer.textContent = err.message;
  } finally {
    $("lab").inert = false;
  }
}
$("ask").onsubmit = (e) => {
  e.preventDefault();
  ask();
};
document.querySelectorAll(".chips button:not(#undo)").forEach(
  (b) =>
    (b.onclick = () => {
      $("request").value = b.textContent;
      ask();
    }),
);
$("reset").onclick = () => {
  tick = 0;
  edits = [];
  load();
};
$("undo").onclick = () => {
  edits.pop();
  load();
};
$("play").onclick = play;
$("speed").onclick = () => {
  speed = speed === 4 ? 1 : speed * 2;
  $("speed").textContent = speed + "×";
  if (timer) {
    stop();
    play();
  }
};
$("slider").oninput = (e) => {
  stop();
  show(Number(e.target.value));
};
$("next").onclick = () => {
  stop();
  show(trace.frames.find((f) => f.tick > tick && f.decision)?.tick ?? (tick === 125 ? 0 : 125));
};
$("order").innerHTML = Array.from(
  { length: 18 },
  (_, i) => `<option>J${String(i + 1).padStart(2, "0")}</option>`,
).join("");
$("order").onchange = diagnose;
$("recover").onclick = async () => {
  const id = analysisId;
  $("recover").disabled = true;
  const result = $("recovery");
  result.textContent = "Testing shorter outages…";
  try {
    const { result: r } = await post({ action: "recover", order: $("order").value });
    if (id !== analysisId) return;
    const s = r.solution;
    result.textContent = s
      ? `Reduce ${s.robot}’s T${s.tick} outage from ${s.from} to ${s.to} ticks. ${r.order} arrives at T${s.delivery}. Shift points change from ${r.points} to ${s.points}. Verified in ${r.trials.length} replays.`
      : {
          already_on_time: "Already on time.",
          budget_exhausted: "Trial limit reached. No verified fix yet.",
          no_single_pause_fix:
            "No single shorter outage restored this order while preserving shift points.",
        }[r.status];
    if (r.trials.length) {
      const details = document.createElement("details");
      details.innerHTML =
        `<summary>Inspect ${r.trials.length} trials</summary>` +
        table(
          ["Robot", "Reduction", "Arrival", "Points"],
          r.trials.map((t) => [
            false,
            t.robot + " · T" + t.tick,
            t.cut,
            t.delivery ?? "Open",
            t.points,
          ]),
        );
      result.append(details);
    }
  } catch (err) {
    if (id === analysisId) result.textContent = err.message;
  } finally {
    $("recover").disabled = false;
  }
};
for (const key of ["mode", "seed", "policy"])
  $(key).onchange = () => {
    if (key === "seed" && (!$("seed").checkValidity() || !$("seed").value)) {
      $("seed").value = trace.seed;
      message(new Error("Seed unchanged. Use an integer from 0 to 999999."));
      return;
    }
    if (key !== "policy") edits = [];
    load();
  };
$("export").onclick = () => {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(trace, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = `aislepilot-${trace.seed}-${trace.policy}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
load();
