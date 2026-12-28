"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, text) => {
  const a = document.createElement(tag);
  a.textContent = text;
  return a;
};
const status = (msg, error = false) => {
  $("statusLine").setAttribute("role", error ? "alert" : "status");
  $("statusLine").textContent = msg;
};
const names = {
  loop: "反馈规划",
  frozen: "冻结计划",
  rule: "分支规则",
  fixed: "固定顺序",
  direct: "无工具模型",
};
const labels = {
  stable: "结论稳定",
  escalate: "时差需要复核",
  edge: "裁剪后分歧消失",
  persistent: "裁剪后分歧仍在",
  missing: "复核记录缺失",
  abstain: "拒判，转人工复核",
};
const clock = {
  inside: "始终触及",
  outside: "始终未达",
  flip: "时差敏感",
  unknown: "待补证",
  missing: "无覆盖",
};
const side = (v) => (v ? `${v.minimum.toFixed(6)} m · ${v.side}` : "无覆盖");
function detail(tool, v) {
  if (tool === "peer") return "复核记录 " + side(v);
  if (tool === "clock") return v.map((x) => (x ? clock[x.status] : "无覆盖")).join(" / ");
  return "裁剪后 " + v.map(side).join(" / ");
}
async function request(data) {
  const r = await fetch("/api", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "investigate", ...data }),
  });
  const result = await r.json();
  if (!r.ok) throw Error(result.error);
  return result;
}
function time(r) {
  return (
    (r.turns.reduce((s, x) => s + x.latency_ms, 0) + r.tool_ms.reduce((a, b) => a + b, 0)).toFixed(1) +
    " ms"
  );
}
function render(data) {
  const r = data.runs.loop,
    plan = r.turns[0].output;
  const trace = $("trail");
  trace.replaceChildren();
  function step(name, v, s) {
    const card = el("article", "");
    card.append(el("small", name), el("b", v), el("p", s));
    trace.append(card);
  }
  step("01　/　模型首轮计划", plan, "先提出完整计划。只有实际调用后，结果才会成为证据。");
  r.tools.forEach((tool, i) => {
    const prior =
      i === 0 ? "执行首步" : plan.split(" ")[1] === tool ? "观测后保留原计划" : "观测后调整工具";
    step(`0${i + 2}　/　${prior}`, tool, detail(tool, r.observations[tool]));
  });
  if (r.tools.length < 2) step("停止取证", "stop", "模型主动结束了调查。");
  $("load").textContent = `${r.tools.length} / 2　·　${time(r)}`;
  $("initial").textContent = `主记录 ${side(data.primary)}，阈值 ${data.query.radius} m。`;
  $("outcome").textContent = "模型判断 · " + labels[r.answer];
  $("readout").textContent =
    "同一批证据交给规则解读 → " +
    labels[data.rule_from_loop_evidence] +
    "。此项只作对照，不修改模型原判。";
  $("guard").className = r.supported ? "" : "hold";
  $("guard").textContent = r.supported
    ? "审查通过。已执行工具提供的证据支持这项结论。"
    : r.answer === "abstain"
      ? "模型拒判。请人工复核。"
      : "审查拦截。已有观测与模型判断不符或缺少必要证据，系统保留原始回答供复盘。";
  $("input").textContent =
    data.system + "\n\n" + r.turns.map((v, i) => `#${i + 1}\n${v.prompt}\n→ ${v.output}`).join("\n\n");
  $("obs").textContent = JSON.stringify({ primary: data.primary, ...r.observations }, null, 2);
  $("rows").replaceChildren(
    ...Object.entries(data.runs).map(([key, x]) => {
      const tr = el("tr", "");
      for (const v of [
        names[key],
        x.tools.join(" → ") || "—",
        labels[x.answer],
        labels[x.guarded],
        x.turns.length,
        time(x),
      ])
        tr.append(el("td", v));
      return tr;
    }),
  );
  $("export").onclick = () => {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    const a = el("a", "");
    a.href = url;
    a.download = "investigation.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  };
  $("result").hidden = false;
  $("empty").hidden = true;
}
function reset() {
  $("result").hidden = true;
  $("empty").hidden = false;
  status("参数已调整，请重新运行。");
}
$("run").oninput = reset;
for (const n of [1, 2])
  $("example" + n).onclick = () => {
    $("a").value = "Y3";
    $("b").value = "Y4";
    $("start").value = n === 1 ? "25.5" : "30.5";
    $("radius").value = ".30";
    reset();
  };
$("run").onsubmit = async (e) => {
  e.preventDefault();
  reset();
  const controls = document.querySelectorAll("#run input,#run button,#example1,#example2");
  const body = {
    ids: [$("a").value.trim(), $("b").value.trim()],
    start: Number($("start").value),
    radius: Number($("radius").value),
    compare: $("compare").checked,
  };
  controls.forEach((a) => (a.disabled = true));
  status("正在本机规划、调用轨迹工具并核对证据…");
  try {
    const data = await request(body);
    render(data);
    status(
      `${data.query.ids.join(" / ")}　·　${body.start} – ${body.start + 5} s　·　${body.compare ? "五种决策已完成" : "已完成一次模型调查"}`,
    );
  } catch (e) {
    status(e.message, true);
  } finally {
    controls.forEach((a) => (a.disabled = false));
  }
};
request({ list: true })
  .then((r) => {
    if (r.available === false) {
      $("sourcesText").textContent = "当前服务未加载模型。";
      $("example1").hidden = $("example2").hidden = true;
      return status("请用 Start Planner.cmd 启动本地规划器。", true);
    }
    $("sourcesText").textContent = r.files.join("　/　");
    $("go").disabled = false;
    if (!r.files[0].includes("ssl-3-") || !r.files[1].includes("ssl-3-"))
      $("example1").hidden = $("example2").hidden = true;
  })
  .catch((e) => status(e.message, true));
