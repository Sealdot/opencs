// The baseline contains only opaque case keys and compact signatures. Neither
// a filename nor any event payload is needed to compare two runs.
function createComparison(rules, version) {
  const format = "opencs.baseline.v1";
  const success = new Set(["passed", "expected_failure", "fixed"]);
  const states = new Set(["not_verified", "missing", "requested", ...Object.values(rules.callbacks).map(c => c[0])]);
  const isRef = ref => typeof ref === "string" && /^(?:(?:events|audit)\[[0-9]{1,10}\]|audit:[0-9]{1,10})$/.test(ref);
  function requireValid(ok) {
    if (!ok) throw new Error("基线无效，请检查版本、重复编号和预期证据。");
  }
  function shape(value, keys) {
    return value && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value, k));
  }
  function clean(value) {
    requireValid(shape(value, ["state", "issues"]) && states.has(value.state) && Array.isArray(value.issues));
    const issues = value.issues.map(point => {
      requireValid(shape(point, ["code", "stage", "at", "evidence_refs"]));
      const {code, stage, at, evidence_refs} = point;
      requireValid(typeof code === "string" && Object.hasOwn(rules.advice, code) &&
        typeof stage === "string" && (["audit", "replay"].includes(stage) || Object.hasOwn(rules.columns, stage)) &&
        (at === null || isRef(at)) && Array.isArray(evidence_refs) && evidence_refs.every(isRef));
      return {code, stage, at, evidence_refs};
    });
    return {state: value.state, issues};
  }
  function validate(doc) {
    requireValid(shape(doc, ["format", "version", "cases"]) && doc.format === format &&
      typeof doc.version === "string" && /^[0-9A-Za-z._-]{1,32}$/.test(doc.version) &&
      Array.isArray(doc.cases) && doc.cases.length);
    const index = new Map();
    for (const item of doc.cases) {
      requireValid(shape(item, ["case_id", "expected", "observed"]));
      const {case_id, expected, observed} = item;
      requireValid(typeof case_id === "string" && /^(?:CS-[0-9]{3,8}|F-[0-9a-f]{16})$/.test(case_id) &&
        !index.has(case_id));
      index.set(case_id, {expected: clean(expected), observed: clean(observed)});
    }
    return index;
  }
  async function fileKey(name) {
    const input = new TextEncoder().encode(name.normalize("NFC"));
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", input));
    return "F-" + [...digest.slice(0, 8)].map(b => b.toString(16).padStart(2, "0")).join("");
  }
  function signature(review) {
    return {state: review.lifecycle?.state ?? "not_verified", issues: review.issues.flatMap(issue =>
      (issue.occurrences || [issue]).map(point => ({
        code: issue.code, stage: point.stage || "audit", at: point.event_ref ?? null, evidence_refs: point.evidence_refs
      })))};
  }
  const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const currentMatches = row => row.adjustment?.matches ?? row.matches;
  function classify(expected, previous, actual) {
    if (equal(expected, actual)) {
      if (previous && !equal(previous, expected)) return "fixed";
      return expected.issues.length ? "expected_failure" : "passed";
    }
    if (expected.issues.length && !actual.issues.length) return "unexpected_pass";
    if (!previous) return "failure";
    return equal(previous, expected) ? "new_failure" : "persistent";
  }
  function compare(cases, baseline = null, overrides = new Map()) {
    const index = baseline ? validate(baseline) : new Map();
    const seen = new Set(), duplicates = new Set();
    for (const {case_id} of cases) {
      if (seen.has(case_id)) duplicates.add(case_id);
      seen.add(case_id);
    }
    const results = cases.map(({case_id, review}) => {
      const prior = index.get(case_id);
      const previous = prior?.observed ?? null;
      const actual = review ? signature(review) : null;
      // Only the original expectation can establish a regression or a fix.
      let expected = prior?.expected ?? null;
      let status;
      if (duplicates.has(case_id) || !actual) status = "invalid";
      else if (baseline && !expected) status = "added";
      else {
        expected ??= {state: actual.state, issues: []};
        status = classify(expected, previous, actual);
      }
      const row = {case_id, status, matches: success.has(status), expected, previous, actual};
      if (status !== "invalid" && overrides.has(case_id)) {
        const revised = clean(overrides.get(case_id));
        if (!equal(revised, expected)) row.adjustment = {expected: revised, matches: equal(revised, actual)};
      }
      return row;
    });
    for (const [case_id, prior] of index) {
      if (!seen.has(case_id)) results.push({case_id, status: "missing", matches: false,
        expected: prior.expected, previous: prior.observed, actual: null});
    }
    const counts = {};
    for (const {status} of results) counts[status] = (counts[status] || 0) + 1;
    const matched = results.filter(r => r.matches).length;
    const report = {version, baseline_version: baseline?.version ?? null, passed: matched === results.length,
      matched, total: results.length, counts, cases: results};
    // Leave unedited reports identical to the CLI, including added and missing cases.
    const adjusted = results.filter(row => row.adjustment).length;
    if (adjusted) {
      const current = results.filter(currentMatches).length;
      report.current = {adjusted, matched: current, passed: current === results.length};
    }
    return report;
  }
  function snapshot(comparison) {
    requireValid(!comparison.counts.invalid && !comparison.counts.missing);
    const cases = comparison.cases.map(({case_id, expected, actual, adjustment}) =>
      ({case_id, expected: adjustment?.expected ?? expected ?? {state: actual.state, issues: []}, observed: actual}));
    const result = {format, version, cases};
    validate(result);
    return result;
  }
  return {compare, snapshot, validate, signature, fileKey, equal, currentMatches};
}
if (typeof module !== "undefined") module.exports = createComparison;
