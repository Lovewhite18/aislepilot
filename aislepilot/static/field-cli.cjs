// Standalone invocation with paths, or a bounded inline CSV request from MCP.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const engine = require("./audit.js");
function file(name, bytes) {
  return {
    name,
    text: new TextDecoder("utf-8", { fatal: true }).decode(bytes),
    sha256: crypto.createHash("sha256").update(bytes).digest("hex"),
  };
}
function run(args) {
  let files,
    options = {};
  if (args.length === 1 && args[0] === "--inline") {
    const { csv, other, ...params } = JSON.parse(fs.readFileSync(0, "utf8"));
    files = [file("input.csv", Buffer.from(csv))];
    if (other !== undefined) {
      files.push(file("other.csv", Buffer.from(other)));
      return require("./review.js").compare(files, params);
    }
    options = params;
  } else {
    const paths = [];
    for (let i = 0; i < args.length; i++) {
      const key = args[i].slice(2);
      if (!args[i].startsWith("--")) paths.push(args[i]);
      else if (Object.hasOwn(engine.defaults, key) && i + 1 < args.length) {
        const value = args[++i];
        options[key] = typeof engine.defaults[key] === "string" ? value : Number(value);
      } else throw Error("Unknown or incomplete option " + args[i]);
    }
    if (!paths.length)
      throw Error(
        "Usage: node aislepilot/static/field-cli.cjs [--radius 0.5 --skew 100 --budget 9] a.csv [b.csv ...]",
      );
    if (paths.length > 32 || paths.reduce((s, p) => s + fs.statSync(p).size, 0) > engine.maxBytes)
      throw Error("Input too large");
    files = paths.map((p) => file(path.basename(p), fs.readFileSync(p)));
  }
  return engine.analyze(files, options).report;
}
if (require.main === module) {
  try {
    console.log(JSON.stringify(run(process.argv.slice(2))));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
module.exports = { file, run };
