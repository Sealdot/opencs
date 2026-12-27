// Batch state stays in this tab. A baseline carries expectations and observations,
// while the local documents are held separately for drill-down.
const compareEngine = createComparison(config.rules, config.version);
const batch = {items: [], baseline: null, overrides: new Map(), demo: false, result: null};
const basis = () => batch.baseline ? "原基线" : "默认预期";
const statuses = {
  new_failure: "新增失败", fixed: "已修复", persistent: "遗留问题",
  expected_failure: "预期失败", unexpected_pass: "意外通过", invalid: "无效输入",
  passed: "通过", failure: "检查失败", added: "新增案例", missing: "缺失案例"
};
const editFilters = {adjusted: "手动调整", current_match: "符合当前预期", current_mismatch: "不符合当前预期"};

function inFilter(entry, key) {
  switch (key) {
    case "all": return true;
    case "match": return entry.matches;
    case "mismatch": return !entry.matches;
    case "adjusted": return Boolean(entry.adjustment);
    case "current_match": return compareEngine.currentMatches(entry);
    case "current_mismatch": return !compareEngine.currentMatches(entry);
    default: return entry.status === key;
  }
}

function workspace(mode) {
  pause();
  const single = mode === "single";
  $("single-view").hidden = !single;
  $("batch-view").hidden = single;
  pressed("view-single", single);
  pressed("view-batch", !single);
  if (single) refresh();
  else if (!batch.result) demoBatch();
  window.scrollTo(0, 0);
}

function notice(message = "", error = false) {
  $("batch-notice").hidden = !message;
  $("batch-notice").textContent = message;
  $("batch-notice").className = error ? "error" : "";
}

function demoBatch() {
  // Deliberately different prior observations illustrate regressions, recoveries
  // and negative controls. They are labelled examples, never real history.
  const sampleKeys = ["wrong-team", "two-turns", "note-503", "team-timeout",
    "mapped", "first-service", "retry-success", "stale-callback", "mapped"];
  const clean = {state: "not_verified", issues: []};
  const wrong = {state: "not_verified", issues: [{code: "team_mismatch", stage: "assignment",
    at: "events[12]", evidence_refs: ["events[9]", "events[12]"]}]};
  const items = sampleKeys.map((key, i) => {
    const case_id = "CS-00" + (i + 1);
    const doc = {...config.examples[key], case_id};
    return {case_id, doc, review: reader.inspect(doc).report};
  });
  const cases = items.map(({case_id, review}, i) => {
    const actual = compareEngine.signature(review);
    const expected = i === 8 ? wrong : [2, 7].includes(i) ? actual : {...clean, state: actual.state};
    const observed = i === 1 ? wrong : i === 3 ? actual : expected;
    return {case_id, expected, observed};
  });
  batch.baseline = {format: "opencs.baseline.v1", version: "demo-1", cases};
  replaceBatch(items, true);
}

function replaceBatch(items, demo = false) {
  if (batch.demo && !demo) batch.baseline = null;
  batch.demo = demo;
  batch.items = items;
  batch.overrides.clear();
  if (!$("return-batch").hidden) loadCase(config.examples["wrong-team"], "wrong-team");
  resetFilters();
  notice();
  renderBatch();
}

function resetFilters() {
  $("filter").value = "all";
  $("find-id").value = "";
}

function filterButton(key, cls, label, ...content) {
  const card = button(cls, label, () => {
    $("filter").value = $("filter").value === key ? "all" : key;
    drawTable();
  }, ...content);
  card.dataset.filter = key;
  return card;
}

function renderFilters({counts, total, matched, current}) {
  const labels = {match: "符合" + basis(), mismatch: "不符合" + basis(), ...statuses};
  const totals = {match: matched, mismatch: total - matched, ...counts};
  function metric(key, glyph, tone) {
    const value = totals[key] || 0;
    const small = key === "match" ? "/ " + total : "";
    return filterButton(key, "panel metric " + tone, labels[key] + " " + value + small,
      el("span", "metric-title", labels[key], el("i", "", icon(glyph))),
      el("span", "metric-value", String(value), el("small", "", small)));
  }
  $("metrics").setAttribute("aria-label", "按" + basis() + "筛选");
  $("metrics").replaceChildren(
    metric("match", "check", "green"), metric(batch.baseline ? "new_failure" : "failure", "alert", "red"),
    metric("fixed", "shield", "green"), metric("persistent", "clock", "amber"),
    metric("unexpected_pass", "search", "purple"));
  const filter = $("filter"), selected = filter.value;
  function options(name, names, values) {
    const group = el("optgroup");
    group.label = name;
    for (const [key, label] of Object.entries(names)) group.append(new Option(label + "  " + (values[key] || 0), key));
    return group;
  }
  filter.replaceChildren(new Option("全部状态  " + total, "all"), options(basis(), labels, totals));
  const summary = $("current-summary");
  summary.hidden = !current;
  summary.replaceChildren();
  if (current) {
    const values = {adjusted: current.adjusted, current_match: current.matched, current_mismatch: total - current.matched};
    filter.append(options("当前预期", editFilters, values));
    for (const [key, label] of Object.entries(editFilters)) {
      const value = values[key] + (key === "current_match" ? " / " + total : "");
      summary.append(filterButton(key, "", label + " " + value, label, el("strong", "", value)));
    }
    summary.append(el("span", "", "调整预期不计入修复，以上指标仍按" + basis() + "统计。"));
  }
  if (Object.hasOwn(labels, selected) || (current && Object.hasOwn(editFilters, selected))) filter.value = selected;
}

function renderBatch() {
  batch.result = compareEngine.compare(batch.items, batch.baseline, batch.overrides);
  const {counts, total, current, baseline_version: version} = batch.result;
  $("batch-source").textContent = batch.demo ? "合成示例" : batch.items.length ? "本地批次" : "待导入";
  const before = version ? "原基线 " + version : "未载入基线，默认预期通过";
  $("batch-meta").textContent = before + "  ·  本次 " + config.version + "  ·  " + batch.items.length + " 个案例";
  $("basis-heading").textContent = basis() + "结果";
  $("current-heading").hidden = !current;
  renderFilters(batch.result);
  $("save-base").disabled = !total || Boolean(counts.invalid || counts.missing);
  $("export-diff").disabled = !total;
  $("clear-base").hidden = !version;
  $("clear-batch").hidden = !batch.items.length && !version;
  $("demo").hidden = batch.demo;
  $("batch-tip").textContent = counts.invalid || counts.missing ?
    "请先修正无效输入、重复编号或缺失案例，再保存基线。" :
    "按编号匹配。预期失败也需核对失败原因和证据位置。";
  $("empty").textContent = batch.items.length || total ?
    "没有符合当前条件的案例" : "选择右上方的「导入案例」开始批量验收";
  drawTable();
}

function resultName(value) {
  if (!value) return "—";
  if (!value.issues.length) return value.state === "not_verified" ? "通过" : "通过 · " + stateNames[value.state];
  const code = value.issues[0].code;
  return (descriptions[code]?.[0] || code) + (value.issues.length > 1 ? " +" + (value.issues.length - 1) : "");
}

function drawTable() {
  const filter = $("filter").value;
  const search = $("find-id").value.toUpperCase().trim();
  $("batch-view").querySelectorAll("[data-filter]").forEach(card => {
    card.setAttribute("aria-pressed", String(card.dataset.filter === filter));
  });
  const headers = document.querySelectorAll(".batch-panel th:not([hidden])");
  const rows = [];
  batch.result.cases.forEach((entry, i) => {
    const {case_id, expected, previous, actual, status, matches, adjustment} = entry;
    if (!case_id.includes(search) || !inFilter(entry, filter)) return;
    const item = batch.items[i];
    let text = resultName(actual);
    if (status === "invalid") text = item?.error || "编号重复，请为每个案例设置唯一编号";
    const tone = matches ? status === "expected_failure" ? "blue" : "green" :
      ["persistent", "added"].includes(status) ? "amber" : "red";
    const actions = el("div", "row-actions");
    if (item?.doc) {
      actions.append(button("link", "回放 " + case_id, () => {
        loadCase(item.doc, null, case_id);
        workspace("single");
      }, "回放", icon("right")));
    }
    if (actual && status !== "invalid") {
      actions.append(button("link secondary", "核对 " + case_id, () => editExpected(entry), "核对"));
    }
    const id = el("td", "case-key", case_id);
    if (adjustment) id.append(el("small", "edit-tag", "手动调整"));
    const tr = el("tr", "", id, el("td", "", resultName(expected)), el("td", "", resultName(previous)),
      el("td", status === "invalid" ? "bad" : "", text),
      el("td", "", el("span", "state-pill " + tone, statuses[status])));
    if (batch.result.current) {
      const current = el("td", "current-value");
      if (adjustment) {
        current.append(el("div", "", resultName(adjustment.expected),
          el("small", adjustment.matches ? "edit-match" : "bad",
            adjustment.matches ? editFilters.current_match : editFilters.current_mismatch)));
      } else current.textContent = matches ? "符合" : "不符合";
      tr.append(current);
    }
    tr.append(el("td", "", actions));
    tr.dataset.status = status;
    headers.forEach((header, n) => { tr.children[n].dataset.label = header.textContent; });
    rows.push(tr);
  });
  $("batch-rows").replaceChildren(...rows);
  $("rows-count").textContent = rows.length + " / " + batch.result.total;
  $("empty").hidden = rows.length > 0;
}

function signaturePanel(label, value) {
  const section = el("section", "signature", el("h4", "", label + " · " + resultName(value)));
  if (value?.issues.length && value.state !== "not_verified") {
    section.append(el("p", "subtle", "交接进度 · " + stateNames[value.state]));
  }
  const position = ref => ref.startsWith("events[") ? number(indexOfRef(ref)) : ref;
  for (const item of value?.issues || []) {
    const stage = titles[item.stage] || (item.stage === "replay" ? "重复执行" : "审计");
    const reason = value.issues.length > 1 ? " · " + (descriptions[item.code]?.[0] || item.code) : "";
    section.append(el("p", "subtle", stage + reason +
      " · " + (item.at ? position(item.at) : "无单条定位") +
      (item.evidence_refs.length ? " · 证据 " + item.evidence_refs.map(position).join("、") : "")));
  }
  return section;
}

function expectationPanels({expected, adjustment}) {
  const panels = el("div", "expectations", signaturePanel("原预期", expected));
  if (adjustment) panels.append(signaturePanel("当前预期", adjustment.expected));
  return panels;
}

function comparisonLine({status, adjustment}) {
  const line = el("p", "comparison-line", basis() + " · " + statuses[status]);
  if (adjustment) line.append(el("span", adjustment.matches ? "edit-match" : "bad",
    "手动调整 · " + (adjustment.matches ? editFilters.current_match : editFilters.current_mismatch)));
  return line;
}

function editExpected(entry) {
  const {case_id, expected, previous, actual, adjustment} = entry;
  const current = adjustment?.expected ?? expected;
  const pass = {state: actual.state, issues: []};
  $("compare-title").textContent = case_id + " · 核对验收预期";
  $("compare-body").replaceChildren(comparisonLine(entry), expectationPanels(entry),
    signaturePanel("上次检查", previous), signaturePanel("本次检查", actual),
    el("p", "subtle", "“采用本次结果”将交接进度、原因和证据位置设为当前预期。调整预期不会改变本次检查，也不计入修复。"));
  function set(value) {
    const restore = !value || compareEngine.equal(value, expected);
    if (restore) batch.overrides.delete(case_id);
    else batch.overrides.set(case_id, value);
    $("compare-dialog").close();
    renderBatch();
    notice(restore ? "已还原 " + case_id + " 的预期，" + basis() + "结果仍为“" + statuses[entry.status] + "”。" : "");
  }
  $("expect-pass").disabled = compareEngine.equal(pass, current);
  $("expect-exact").disabled = compareEngine.equal(actual, current);
  $("expect-reset").disabled = !adjustment;
  $("expect-pass").onclick = () => set(pass);
  $("expect-exact").onclick = () => set(actual);
  $("expect-reset").onclick = () => set(null);
  openDialog("compare-dialog");
}

function saveBaseline() {
  const base = compareEngine.snapshot(batch.result);
  download("opencs-baseline.json", base);
  notice("已生成新基线，包含当前预期和本次检查结果。页面仍按" + basis() + "统计，下一轮可导入新文件。");
}

function reviewBaseline() {
  const {cases, current, total} = batch.result;
  if (!current) return saveBaseline();
  $("save-title").textContent = "核对 " + current.adjusted + " 项预期调整";
  $("save-note").textContent = "新基线将保存全部 " + total + " 个案例的当前预期和本次检查结果。" +
    "如需保留调整前后的预期，请另选“导出对比”。";
  const changes = $("save-changes");
  changes.replaceChildren();
  for (const entry of cases) {
    if (entry.adjustment) changes.append(el("section", "change",
      el("h3", "", entry.case_id), comparisonLine(entry), expectationPanels(entry)));
  }
  openDialog("save-dialog");
  changes.scrollTop = 0;
}

async function localJSON(file, limit = reader.maxBytes) {
  if (file.size > limit) throw new reader.InvalidCase("文件超过 " + limit / 1048576 + " MiB，请按会话拆分。");
  const bytes = await file.arrayBuffer();
  return reader.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes));
}

async function importBatch(files, current, mapping = null) {
  const dialog = $(mapping ? "map-dialog" : "import-dialog");
  if (files.length > 100 || files.reduce((total, f) => total + f.size, 0) > 20 * 1048576) {
    throw new reader.InvalidCase("每批最多 100 个文件，总大小不超过 20 MiB。");
  }
  const items = [];
  for (const file of files) {
    if (current !== generation || !dialog.open) return;
    const key = await compareEngine.fileKey(file.name);
    let doc;
    try {
      doc = await localJSON(file);
      if (mapping) doc = {...doc, mapping};
      const review = reader.inspect(doc).report;
      items.push({case_id: doc.case_id ?? key, doc, review});
    } catch (e) {
      const id = typeof doc?.case_id === "string" && /^CS-[0-9]{3,8}$/.test(doc.case_id) ? doc.case_id : key;
      items.push({case_id: id, error: e instanceof reader.InvalidCase ? e.message : "请检查 UTF-8 文件和格式。"});
    }
  }
  if (current !== generation || !dialog.open) return;
  replaceBatch(items);
  dialog.close();
  workspace("batch");
}

$("view-single").onclick = () => workspace("single");
$("view-batch").onclick = $("return-batch").onclick = () => workspace("batch");
$("filter").onchange = $("find-id").oninput = drawTable;
$("demo").onclick = demoBatch;
$("clear-batch").onclick = () => {
  batch.baseline = null;
  replaceBatch([]);
};
$("clear-base").onclick = () => {
  batch.baseline = null;
  batch.overrides.clear();
  $("filter").value = "all";
  renderBatch();
  notice("已移除基线并清除手动调整。每个案例的默认预期为通过。");
};
$("export-diff").onclick = () => download("opencs-comparison.json", batch.result);
$("save-base").onclick = reviewBaseline;
$("confirm-save").onclick = () => {
  $("save-dialog").close();
  saveBaseline();
};
$("load-base").onclick = () => $("base-file").click();
$("base-file").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  try {
    const base = await localJSON(file, 32 * 1048576);
    compareEngine.validate(base);
    if (batch.demo) replaceBatch([]);
    batch.baseline = base;
    batch.overrides.clear();
    $("filter").value = "all";
    renderBatch();
    notice(batch.items.length ? "已按案例编号重新对比。" : "基线已加载，请导入本次要对比的案例。");
  } catch {
    notice("基线导入失败。请使用有效的 opencs.baseline.v1 文件，原有结果已保留。", true);
  }
};
