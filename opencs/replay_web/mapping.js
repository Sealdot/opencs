// Preview only field aliases and enum-like event labels. Never copy values from
// an imported case into a mapping file, error string or table cell.
const mapTargets = {
  columns: [...new Set([...config.rules.base, "status", ...Object.values(config.rules.columns).flat()])],
  kinds: Object.keys(config.rules.columns)
};
const mapNames = {
  tenant_id: "租户编号", conversation_id: "会话编号", customer_id: "客户编号", event_id: "轮次或回执编号",
  ref: "记录引用", kind: "事件类型", occurred_at: "发生时间", action_id: "操作编号", status: "HTTP 状态码",
  intent: "意图", name: "工具名", arguments: "查询参数", authorized: "已授权", value: "查询结果",
  private: "私有", facts: "备注证据", delivery: "送达结果", target: "目标会话", team_id: "团队编号",
  reason: "交接原因", resolution: "处理状态", state: "目标状态", handoff_id: "交接编号", source: "回执来源",
  attempt: "尝试次数", version: "版本", expected_version: "预期版本", template_id: "回复模板", draft_replaced: "草稿被替换"
};
let draft = null, columnMap = new Map(), kindMap = new Map(), mappingTab = "columns";
let explicitMap = false;

function mapMessage(message, invalid = false) {
  $("map-status").textContent = message;
  $("map-status").className = invalid ? "callout error" : "callout";
}
function mappingConfig() {
  return {columns: Object.fromEntries(columnMap), kinds: Object.fromEntries(kindMap)};
}
function mapKey(value) {
  return typeof value === "string" && /^[\p{L}_][\p{L}\p{N}_ .-]{0,63}$/u.test(value);
}
function checkMap(mapping) {
  const tables = reader.mappingTables(mapping);
  if ([...tables.cols.keys(), ...tables.names.keys()].some(key => !mapKey(key))) {
    throw new reader.InvalidCase("映射名称应为简短的字段或类型代号。请勿使用原始消息和个人信息。");
  }
  return tables;
}
function setMapping(mapping) {
  const {cols, names} = checkMap(mapping);
  columnMap = cols;
  kindMap = names;
}
function mapFailure(error) {
  $("map-apply").disabled = $("map-many").disabled = $("save-map").disabled = true;
  mapMessage(error instanceof reader.InvalidCase ? error.message : "无法读取文件，请检查 UTF-8 JSON 格式。", true);
}
function resetMap() {
  draft = null;
  explicitMap = false;
  mappingTab = "columns";
  setMapping({});
  $("map-all").checked = false;
  $("map-grid").replaceChildren();
  $("preview-steps").replaceChildren();
  $("map-preview").hidden = true;
  $("map-apply").disabled = $("save-map").disabled = $("map-many").disabled = true;
  mapMessage("选择或拖入一份脱敏案例，先检查列名和事件类型，再应用映射。");
}

function inspectMap() {
  $("map-apply").disabled = $("save-map").disabled = $("map-many").disabled = true;
  $("preview-steps").replaceChildren();
  const mapping = mappingConfig();
  try {
    checkMap(mapping);
    if (!draft) {
      mapMessage("已载入映射。请选择案例预览，或批量应用到同一来源的文件。");
      $("map-many").disabled = false;
      return;
    }
    const result = reader.inspect({...draft, mapping});
    const size = result.rows.length;
    const summaries = result.rows.slice(0, 4).map(row => el("span", "", number(row.index) + " " + titles[row.kind]));
    if (size > 4) summaries.push(el("span", "", "… 共 " + size + " 条"));
    $("preview-steps").append(...summaries);
    $("map-apply").disabled = $("map-many").disabled = false;
    $("save-map").disabled = !(columnMap.size || kindMap.size);
    mapMessage("结构预检通过 · " + size + " 条事件 · " + columnMap.size + " 项字段映射 · " + kindMap.size +
      " 项类型映射。业务检查" + (result.report.offline_passed ? "通过。" : "发现 " + result.report.issues.length + " 类问题。"));
  } catch (error) {
    mapFailure(error);
  }
}

function sourceKeys(tab) {
  const keys = new Map();
  draft.events.forEach((row, index) => {
    if (!row || typeof row !== "object" || Array.isArray(row)) return;
    for (const key of Object.keys(row)) {
      if (tab === "kinds" && (columnMap.get(key) ?? key) !== "kind") continue;
      const token = tab === "columns" ? key : row[key];
      if (!keys.has(token)) keys.set(token, index);
    }
  });
  return keys;
}

function drawMapping() {
  const tab = mappingTab;
  const aliases = tab === "columns" ? columnMap : kindMap;
  const choices = mapTargets[tab];
  pressed("map-columns", tab === "columns");
  pressed("map-kinds", tab === "kinds");
  const grid = $("map-grid");
  grid.replaceChildren();
  $("map-preview").hidden = !draft;
  if (!draft) return inspectMap();
  const raw = sourceKeys(tab);
  const keys = [...raw].filter(([key]) => $("map-all").checked || !choices.includes(key));
  keys.sort(([a], [b]) => Number(choices.includes(a)) - Number(choices.includes(b)));
  const tooMany = keys.length > 100;
  for (const [key, index] of keys.slice(0, 100)) {
    const canonical = choices.includes(key);
    const safe = mapKey(key);
    const label = safe ? key : "非标准名称（已隐藏）";
    const select = el("select");
    select.setAttribute("aria-label", "映射 " + label);
    select.add(new Option("请选择目标字段", ""));
    for (const target of choices) {
      select.add(new Option((tab === "columns" ? mapNames[target] : titles[target]) + " · " + target, target));
    }
    select.value = canonical ? key : aliases.get(key) || "";
    select.disabled = canonical || !safe;
    const sensitive = tab === "columns" && !canonical && /token|secret|phone|email|mobile|姓名|电话|原文|password|message_text/i.test(key);
    const source = el("span", "source-key", el("b", "", label),
      el("small", "", "第 " + (index + 1) + " 条起" + (sensitive ? " · 疑似敏感，请先脱敏" : "")));
    const line = el("div", "map-line", source, icon("arrow"), select);
    line.classList.toggle("unmapped", !select.value || sensitive);
    select.onchange = () => {
      if (select.value) aliases.set(key, select.value);
      else aliases.delete(key);
      line.classList.toggle("unmapped", !select.value || sensitive);
      inspectMap();
    };
    grid.append(line);
  }
  if (!keys.length) grid.append(el("p", "empty", raw.size ? "均为标准名称，无需额外映射。" : "请先把事件类型列映射到 kind。"));
  inspectMap();
  if (tooMany) {
    $("map-apply").disabled = $("save-map").disabled = $("map-many").disabled = true;
    mapMessage("字段或事件类型过多，请先按模板精简。", true);
  }
}

function setPreview(doc) {
  if (doc?.format !== config.rules.format || !Array.isArray(doc.events) || !doc.events.length || doc.events.length > 2000) {
    throw new reader.InvalidCase("请选择包含 1 至 2,000 条事件的 opencs.billing.v1 文件。");
  }
  if (!explicitMap) setMapping(Object.hasOwn(doc, "mapping") ? doc.mapping : {});
  draft = doc;
  mappingTab = "columns";
  drawMapping();
}

async function readMapCase(files) {
  const task = ++generation;
  if (files.length !== 1) return mapFailure(new reader.InvalidCase("预检时请选择一个文件。"));
  draft = null;
  drawMapping();
  try {
    const doc = await localJSON(files[0]);
    if (task === generation && $("map-dialog").open) setPreview(doc);
  } catch (error) {
    if (task === generation) mapFailure(error);
  }
}

$("map-open").onclick = () => {
  $("import-dialog").close();
  generation++;
  resetMap();
  openDialog("map-dialog");
};
$("map-dialog").onclose = () => { if (!$("map-dialog").open) resetMap(); };
$("map-choose").onclick = () => $("map-file").click();
$("map-file").onchange = e => {
  const files = [...e.target.files];
  e.target.value = "";
  if (files.length) readMapCase(files);
};
$("map-example").onclick = () => {
  generation++;
  explicitMap = false;
  setPreview(config.examples.mapped);
};
for (const tab of ["columns", "kinds"]) {
  $("map-" + tab).onclick = () => { mappingTab = tab; drawMapping(); };
}
$("map-all").onchange = drawMapping;
$("map-apply").onclick = () => {
  loadCase({...draft, mapping: mappingConfig()});
  $("map-dialog").close();
  workspace("single");
};
$("load-map").onclick = () => $("map-config").click();
$("map-config").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const task = ++generation;
  try {
    const mapping = await localJSON(file);
    if (task !== generation || !$("map-dialog").open) return;
    setMapping(mapping);
    explicitMap = true;
    drawMapping();
  } catch (error) {
    if (task === generation) mapFailure(error);
  }
};
$("save-map").onclick = () => download("opencs-mapping.json", mappingConfig());
$("map-many").onclick = () => $("map-batch").click();
$("map-batch").onchange = async e => {
  const files = [...e.target.files];
  e.target.value = "";
  if (!files.length) return;
  try { await importBatch(files, ++generation, mappingConfig()); }
  catch (error) { mapFailure(error); }
};
