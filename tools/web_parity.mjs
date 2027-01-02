// Web parity: run the shipped browser package (docs/py/) under Pyodide
// (Node) over the same corpus as tools/web_parity_expected.py and compare
// verdict + finding sets exactly against CPython.
// Usage: PYODIDE_DIR=/path/to/node_modules/pyodide node tools/web_parity.mjs /tmp/dwccheck-expected.json
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const dir = process.env.PYODIDE_DIR;
if (!dir) { console.error("set PYODIDE_DIR to the pyodide npm package dir"); process.exit(2); }
const { loadPyodide } = await import(pathToFileURL(dir + "/pyodide.mjs").href);
const pyodide = await loadPyodide({ indexURL: dir + "/" });

pyodide.FS.mkdir("/pkg"); pyodide.FS.mkdir("/pkg/dwccheck");
for (const f of ["__init__.py", "__main__.py", "cli.py", "core.py", "countries_data.py", "report.py", "terms_data.py"]) {
  pyodide.FS.writeFile("/pkg/dwccheck/" + f, readFileSync("docs/py/dwccheck/" + f, "utf8"));
}
pyodide.runPython("import sys; sys.path.insert(0, '/pkg')");
try { pyodide.FS.mkdir("/work"); } catch (e) {}

const expected = JSON.parse(readFileSync(process.argv[2], "utf8"));
let fail = 0;
for (const item of expected) {
  const bytes = new Uint8Array(readFileSync(item.file));
  const base = item.file.split("/").pop();
  pyodide.globals.set("inp", bytes); pyodide.globals.set("fname", base);
  const got = JSON.parse(pyodide.runPython([
    "import json",
    "from dwccheck import core",
    "path = '/work/' + fname",
    "open(path, 'wb').write(bytes(inp.to_py()))",
    "try:",
    "    r = core.check_file(path)",
    "    out = {'rows': r['rows'], 'summary': r['summary'], 'findings': [[f.row, f.flag, f.severity, f.term, f.value, f.message, f.source] for f in r['findings']]}",
    "except core.DwcError as exc:",
    "    out = {'error': str(exc)}",
    "json.dumps(out)",
  ].join("\n")));
  const want = item.error ? { error: item.error } : { rows: item.rows, summary: item.summary, findings: item.findings };
  if (JSON.stringify(got) !== JSON.stringify(want)) {
    fail++; console.log("MISMATCH " + item.file);
    console.log("  cpython:", JSON.stringify(want));
    console.log("  pyodide:", JSON.stringify(got));
  }
}
console.log(`web parity: ${expected.length - fail}/${expected.length} files match`);
process.exit(fail ? 1 : 0);
