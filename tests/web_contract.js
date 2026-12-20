// H01: run the browser twins of the drought simulator and the planning-unit economics on cases read from
// stdin (JSON) and print their results, so tests/test_contract_h01.py can compare them with the server.
const fs = require("fs"), path = require("path");
const src = fs.readFileSync(path.join(process.argv[2], "site.js"), "utf8");
const block = tag => {
  const m = new RegExp(`// <${tag}>[^\\n]*\\n([\\s\\S]*?)// </${tag}>`).exec(src);
  if (!m) throw new Error("missing block " + tag);
  return m[1];
};
const fns = new Function(`${block("drought-sim")}\n${block("client-economics")}\nreturn { droughtPolicySim, computeClientEconomics };`)();
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
const out = {
  drought: cases.drought.map(c => fns.droughtPolicySim(cases.drought_doc, c.cut, c.rain, c.thr)),
  economics: cases.economics.map(c => fns.computeClientEconomics(c)),
};
process.stdout.write(JSON.stringify(out));
