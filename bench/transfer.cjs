// The benchmark alone opens every secondary window, to score frozen primary-only rankings.
const fs = require("node:fs");
const { file } = require("../aislepilot/static/field-cli.cjs");
const engine = require("../aislepilot/static/audit.js");
const dual = require("../aislepilot/static/review.js");
const root = "results/transfer";
function counts(rows) {
  return {
    requested: rows.length,
    missing: rows.filter((r) => !r.right).length,
    disagree: rows.filter((r) => r.disagree).length,
    conflict: rows.filter((r) => r.state === "conflict").length,
    unresolved: rows.filter((r) => r.state === "unresolved").length,
  };
}
function compare(primary, other, game, radius, reverse) {
  const p = dual.plan(primary, { radius, start: 10.5, windows: 36 });
  const rows = dual.review(p, other, p.queue.length);
  const base = counts(rows);
  dual.challenge(rows, primary, other, p.options);
  const followups = rows
    .filter((r) => r.disagree)
    .map(({ start, ids, trims }) => ({ start, ids, trims }));
  const order = {
    boundary: rows,
    uncertainty: [...rows].sort(
      (a, b) => Number(dual.stable(a.left.status)) - Number(dual.stable(b.left.status)),
    ),
    closest: [...rows].sort((a, b) => a.left.min - b.left.min),
    chronological: [...rows].sort(
      (a, b) => a.start - b.start || a.ids.join().localeCompare(b.ids.join()),
    ),
  };
  const budgets = [0.01, 0.1].map((fraction) => {
    const k = Math.ceil(rows.length * fraction);
    return {
      fraction,
      randomExpected: (base.disagree * k) / rows.length,
      ...Object.fromEntries(
        Object.entries(order).map(([method, list]) => [method, counts(list.slice(0, k))]),
      ),
    };
  });
  return {
    game,
    radius,
    reverse,
    eligible: rows.length,
    excluded: p.excluded,
    base,
    budgets,
    followups,
    rows,
  };
}
const cases = [],
  details = [];
for (let game = 1; game <= 3; game++) {
  const [a, b] = ["ER-FORCE", "TIGERs"].map((s) => {
    const name = "ssl-" + game + "-" + s + ".csv";
    return engine.read([file(name, fs.readFileSync(".local/" + name))]);
  });
  for (const radius of [0.3, 0.2, 0.5])
    for (const reverse of [false, true]) {
      const { rows, ...summary } = compare(reverse ? b : a, reverse ? a : b, game, radius, reverse);
      cases.push(summary);
      if (radius === 0.3 && !reverse) {
        console.log(JSON.stringify(summary));
        for (const [rank, r] of rows.entries())
          details.push(
            [
              game,
              rank + 1,
              r.start,
              ...r.ids,
              r.left.min,
              r.left.status,
              r.right?.min,
              r.right?.status,
              r.disagree,
              r.state,
              r.left.lower,
              r.left.upper,
              r.right?.lower,
              r.right?.upper,
            ].join(","),
          );
      }
    }
}
fs.mkdirSync(root, { recursive: true });
fs.writeFileSync(
  root + "/cases.csv",
  "game,rank,start,a,b,primary_m,primary_status,secondary_m,secondary_status,disagree,state,low_a,high_a,low_b,high_b\n" +
    details.join("\n") +
    "\n",
);
fs.writeFileSync(root + "/summary.json", JSON.stringify(cases, null, 2) + "\n");
