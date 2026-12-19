import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const htmlPath = path.join(__dirname, "index.html");
const html = fs.readFileSync(htmlPath, "utf8");

// 1. Offline / privacy invariants
assert.equal(/<script\s[^>]*src=/i.test(html), false, "External <script src> not allowed");
assert.equal(/https:\/\/cdn/i.test(html), false, "External CDN URL not allowed");
assert.equal(/\bfetch\s*\(/i.test(html), false, "fetch() calls not allowed in offline pilot");
assert.ok(html.includes('rel="icon"'), "Inline favicon missing");

// 2. Extract and run inline script in isolated VM (headless mode)
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
assert.equal(scripts.length, 1, `Expected 1 inline script, found ${scripts.length}`);
const code = scripts[0][1];

const sandbox = {
  console,
  globalThis: null,
  Map,
  Set,
  Date,
  Math,
  Number,
  String,
  Boolean,
  Array,
  Object,
  RegExp,
  JSON,
};
sandbox.globalThis = sandbox;
vm.runInNewContext(code, sandbox, { filename: "auditeye-inline.js" });

const engine = sandbox.__COIPO_AUDIT_ENGINE__;
assert.ok(engine, "__COIPO_AUDIT_ENGINE__ hook missing");

// 3. Exact parity vs DuckDB 2.0.1 (PR #235 / pilot_report.json)
const ds = engine.decodeCompactDataset(engine.SAMPLE_DATASET_COMPACT);
const report = engine.runAuditJS(ds);

const EXPECTED = {
  DUPLICATE_INVOICE: { count: 10, clp: 11630600 },
  SPLIT_ORDER_THRESHOLD: { count: 8, clp: 76852500 },
  PRICE_OUTLIER: { count: 12, clp: 4294895 },
  QTY_OVERBILLING: { count: 10, clp: 12792500 },
  EXPIRED_CONTRACT_BILLING: { count: 10, clp: 1090900 },
};

assert.equal(report.overall.total_findings, 50, `Expected 50 findings, got ${report.overall.total_findings}`);
assert.equal(report.overall.detected_recoverable_clp, 106661395, `CLP mismatch: ${report.overall.detected_recoverable_clp}`);
for (const [rule, exp] of Object.entries(EXPECTED)) {
  const actual = report.metrics_by_rule[rule];
  assert.equal(actual.findings_count, exp.count, `${rule} count mismatch`);
  assert.equal(actual.detected_recoverable_clp, exp.clp, `${rule} CLP mismatch`);
}

// 4. Negative control: clean dataset -> 0 findings (0 false positives)
const cleanDs = engine.filterCleanDataset(ds);
const cleanReport = engine.runAuditJS(cleanDs);
assert.equal(cleanReport.overall.total_findings, 0, "Clean control must produce 0 findings");
assert.equal(cleanReport.overall.detected_recoverable_clp, 0);

// 5. Chilean CSV (;) + RFC 4180 quotes + ISO dates + CSV-injection & XSS defenses
const parsedSemicolon = engine.parseCsvText(
  '\uFEFFcontract_id;supplier_id;sku_id;agreed_unit_price_clp;valid_to\r\n' +
  'CTR-1;"PROV; ""A""";SKU-1;10000;2026-06-30\r\n'
);
assert.equal(parsedSemicolon.length, 1);
assert.equal(parsedSemicolon[0].supplier_id, 'PROV; "A"');

const parsedInv = engine.parseCsvText(
  "invoice_id,contract_id,supplier_id,sku_id,invoice_date,qty_billed,qty_received,unit_price_clp,total_clp\n" +
  "INV-X,CTR-1,PROV-1,SKU-1,2026-07-15,10,8,12000,120000\n"
);
const customReport = engine.runAuditJS({
  synthetic: true,
  contracts: parsedSemicolon,
  purchase_orders: [],
  invoices_receipts: parsedInv,
});
assert.equal(customReport.metrics_by_rule.QTY_OVERBILLING.findings_count, 1);
assert.equal(customReport.metrics_by_rule.QTY_OVERBILLING.detected_recoverable_clp, 24000);
assert.equal(customReport.metrics_by_rule.EXPIRED_CONTRACT_BILLING.findings_count, 1);
assert.equal(customReport.metrics_by_rule.EXPIRED_CONTRACT_BILLING.detected_recoverable_clp, 20000);

assert.equal(engine.sanitizeCsvCell('=HYPERLINK("http://x","y")'), "'\"=HYPERLINK(\"\"http://x\"\",\"\"y\"\")\"".replace(/^'"/, "\"'"));
assert.ok(engine.sanitizeCsvCell("+cmd|' /C calc'!A0").startsWith("'+") || engine.sanitizeCsvCell("+cmd|' /C calc'!A0").startsWith("\"'"));
assert.equal(engine.escapeHtml('<img src=x onerror="1">'), "&lt;img src=x onerror=&quot;1&quot;&gt;");

const summary = {
  pilot: "COIPO-224-LOSS-AUDIT-WEB",
  parity_vs_duckdb_2_0_1: "EXACT_PASS",
  row_counts: report.row_counts,
  total_findings: report.overall.total_findings,
  total_recoverable_clp: report.overall.detected_recoverable_clp,
  metrics_by_rule: report.metrics_by_rule,
  clean_control_findings: cleanReport.overall.total_findings,
  html_bytes: Buffer.byteLength(html, "utf8"),
  html_sha256: crypto.createHash("sha256").update(html, "utf8").digest("hex"),
  security_invariants: {
    external_scripts: 0,
    cdn_urls: 0,
    fetch_calls: 0,
    inline_favicon: true,
    xss_escape_ok: true,
    csv_injection_neutralized: true,
  },
};

const outIdx = process.argv.indexOf("--out");
if (outIdx !== -1 && process.argv[outIdx + 1]) {
  const outFile = path.resolve(process.argv[outIdx + 1]);
  fs.mkdirSync(path.dirname(outFile), { recursive: true });
  fs.writeFileSync(outFile, JSON.stringify(summary, null, 2) + "\n", "utf8");
}

console.log(JSON.stringify(summary, null, 2));
