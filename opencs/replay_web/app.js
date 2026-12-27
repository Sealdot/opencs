const paths = {
  message: "M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2Zm3 6h8m-8 4h5",
  search: "M17.5 10.5a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 5.5 5.5M8 10.5l1.8 1.8 3.5-3.6",
  bot: "M6 7h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Zm6 0V3h-2m-1.5 9v2m7-2v2M2 12v3m20-3v3",
  handoff: "M3 7h17l-4-4m4 4-4 4M21 17H4l4 4m-4-4 4-4",
  note: "M5 3h10l4 4v14H5zM14 3v5h5M9 12h6m-6 4h5",
  inbox: "M3 13l3-9h12l3 9v7H3zM3 13h5l1.8 3h4.4l1.8-3h5",
  users: "M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM2.5 20v-1a4 4 0 0 1 4-4H13a4 4 0 0 1 4 4v1m0-16a4 4 0 0 1 0 8m1.5 3.2a4 4 0 0 1 3 4V20",
  person: "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM5 21v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2",
  bill: "M5 3l3 1.5L12 3l4 1.5L19 3v18l-3-1.5L12 21l-4-1.5L5 21Zm4 6h6m-6 5h4",
  shield: "M12 2 3.8 5.5v6C4.2 16 7.7 20 12 22c4.3-2 7.8-6 8.2-10.5v-6ZM8.5 11.7l2.3 2.3 4.7-5",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0Zm-13-3a3 3 0 1 1 4.3 2.7c-1 .5-1.3 1-1.3 2.3m0 3h.01",
  upload: "M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 15V3m-5 5 5-5 5 5",
  download: "M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 3v12m-5-5 5 5 5-5",
  layers: "M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0Zm-10-6v6l4 2",
  alert: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 7v6m0 4h.01",
  check: "M5 12l4.4 4.5L19 7", close: "M6 6l12 12M6 18 18 6",
  left: "M14.5 5 8 12l6.5 7", right: "M9.5 5l6.5 7-6.5 7", down: "M6 9l6 6 6-6",
  arrow: "M3 12h18m-6-6 6 6-6 6", previous: "M5 5v14m13-14L8 12l10 7Z",
  next: "M19 5v14M6 5l10 7-10 7Z", play: "M7 4.5v15L19 12Z", pause: "M6 5h3v14H6zm9 0h3v14h-3z",
  bulb: "M9 17h6a6 6 0 0 1 2-4 7 7 0 1 0-10 0 6 6 0 0 1 2 4Zm1 4h4",
  link: "M10 14l4-4m-6 1-2 2a4 4 0 0 0 5.7 5.7L14 16m-4-8 2.3-2.7A4 4 0 0 1 18 11l-2 2",
  list: "M9 5h12M9 12h12M9 19h12M3 5h.5M3 12h.5M3 19h.5"
};

const $ = id => document.getElementById(id);
function el(tag, cls = "", ...children) {
  const node = document.createElement(tag);
  node.className = cls;
  node.append(...children);
  return node;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon " + name);
  path.setAttribute("d", paths[name]);
  svg.append(path);
  return svg;
}
function button(cls, label, callback, ...children) {
  const btn = el("button", cls, ...children);
  btn.setAttribute("aria-label", label);
  btn.onclick = callback;
  return btn;
}
function pressed(id, active) {
  $(id).setAttribute("aria-pressed", String(active));
}
function number(index) {
  return "#" + String(index + 1).padStart(2, "0");
}

const reader = createReader(config.rules);
const mobile = () => matchMedia("(max-width: 840px)").matches;
const stageIcon = Object.fromEntries(stages.map(([key, , name]) => [key, name]));
let model, groups, selected, activeIssue, analyzing, compact = true;
let timer = null, speed = 1, fromStart;

function focusPanel(panel) {
  // Keep navigation inside this document, including small-screen evidence jumps.
  const target = $(panel);
  if (mobile() || target.getBoundingClientRect().top < 0 ||
      target.getBoundingClientRect().top > innerHeight - 150) {
    target.scrollIntoView({block: "start"});
  }
}

function loadCase(doc, sample, caseId) {
  model = reader.inspect(doc);
  model.problems = new Map();
  model.report.issues.forEach((issue, i) => {
    for (const point of issue.occurrences) {
      if (!point.event_ref) continue;
      const n = indexOfRef(point.event_ref);
      if (!model.problems.has(n)) model.problems.set(n, i);
    }
  });
  fromStart = true;
  $("return-batch").hidden = !caseId;
  $("return-batch").replaceChildren(icon("left"), "返回批量验收 · " + (caseId || ""));
  pause();
  const life = model.report.lifecycle;
  $("service").replaceChildren();
  if (life) {
    for (const item of life.history) model.rows[indexOfRef(item.event_ref)].lifecycle = item;
    $("service").append(pair("交接进度", "第 " + life.attempt + " 次 · " + stateNames[life.state]),
      pair("人工首回", model.report.first_reply === "recorded" ? "有记录" : "未验证"),
      el("p", "subtle", "仅根据导入记录核对，未验证人员身份或实际退款。"));
  }
  $("samples").querySelector("[value=local]")?.remove();
  if (!sample) $("samples").add(new Option(caseId || "已导入 · 本地案例", "local"));
  $("samples").value = sample || "local";
  const turns = model.rows.filter(r => r.kind === "event_received");
  const ok = model.report.offline_passed;
  const issues = model.report.issues.length;
  $("verdict").className = ok ? "ok" : "bad";
  $("verdict").replaceChildren(icon(ok ? "check" : "alert"), ok ? "检查通过" : "检查未通过");
  $("verdict").title = ok ? "查看检查结果" : "查看失败分析";
  $("meta").replaceChildren(
    el("span", "", icon("clock"), turns.length ? formatTime(turns[0].occurred_at) : "未记录时间"),
    el("span", "", turns.length + " 轮会话"), el("span", "", model.rows.length + " 条事件"),
    el("span", "", model.mode === "agent_bot" ? "AgentBot" : "仅分配团队"));
  $("diagnosis").replaceChildren(ok ? "检查结果" : "失败分析");
  if (issues) $("diagnosis").append(el("span", "count", String(issues)));
  $("summary").replaceChildren(
    pair("人工接单", model.report.human_acceptance === "recorded" ? "有记录" : "未验证", "muted"),
    pair("处理状态", model.report.resolution ? "待人工处理" : "无有效记录", "pending"));
  const skipped = stages.filter(([key]) =>
    model.report.steps[key] === "not_run" && !model.rows.some(row => row.kind === key));
  $("skipped").hidden = !skipped.length;
  $("skipped").textContent = skipped.map(([, name]) => name).join("、") + "未执行";
  $("seek").max = model.rows.length;
  activeIssue = 0;
  analyzing = true;
  selected = focusIssue(0) ?? 0;
  renderFlow();
  renderList();
  refresh();
}

function indexOfRef(ref) {
  return Number(ref.slice(7, -1));
}

function focusIssue(i) {
  const item = model.report.issues[i]?.occurrences[0];
  const ref = item?.event_ref ?? item?.evidence_refs.at(-1);
  return ref ? indexOfRef(ref) : null;
}

function missingStage(code) {
  const item = model.report.issues.find(issue => issue.code === code)?.occurrences.find(
    point => !point.event_ref && point.observed === "missing");
  if (!item || item.stage === "replay") return null;
  return item.stage === "resolution_recorded" ? "handoff_requested" : item.stage;
}
function issueAt(i) {
  return model.problems.get(i) ?? -1;
}

function renderFlow() {
  const nodes = [];
  for (const [key, label, glyph] of stages) {
    if (key === "lifecycle" && !model.report.lifecycle) continue;
    if (key === "open" && model.mode === "assignment" && !model.rows.some(r => r.kind === "open")) continue;
    const rows = model.rows.filter(row => stageOf(row) === key);
    const failed = rows.find(r => issueAt(r.index) >= 0);
    const absent = model.report.reasons.findIndex(code => missingStage(code) === key);
    const missing = absent >= 0;
    const state = failed || missing ? "bad" : !rows.length ? "off" : "done";
    const target = failed || rows[0];
    const node = button("node " + state, label, () => {
      if (target && !missing) go(target.index, Boolean(failed));
      else showIssue(absent);
      focusPanel(target ? "timeline" : "inspector");
    }, el("span", "disc", icon(glyph), el("b", "", state === "bad" ? "!" : icon("check"))),
       el("span", "node-label", label));
    node.dataset.key = key;
    node.disabled = !target && !missing;
    node.title = label + " · " + (state === "bad" ? "存在异常" : state === "off" ? "无记录" : "已记录");
    node.setAttribute("aria-label", node.title);
    nodes.push(node);
  }
  $("flow").replaceChildren(...nodes);
}

// Group only consecutive, same-turn operations. Playback always visits each raw event.
function groupEvents() {
  const result = [];
  for (const row of model.rows) {
    const last = result.at(-1);
    const start = last?.[0];
    const chained = start && start.event_id === row.event_id &&
      ((start.kind === "tool_attempt" && row.kind.startsWith("tool_") &&
        row.kind !== "tool_attempt" && start.action_id === row.action_id && start.name === row.name) ||
       (start.kind === "handoff_requested" && row.kind === "resolution_recorded" && last.length === 1));
    if (compact && chained) last.push(row);
    else result.push([row]);
  }
  return result;
}

function renderList() {
  pressed("compact", compact);
  pressed("all", !compact);
  groups = groupEvents().map(rows => {
    const first = rows[0], last = rows.at(-1);
    const failure = rows.find(r => issueAt(r.index) >= 0);
    const action = failure || first;
    const range = number(first.index) + (rows.length > 1 ? "–" + String(last.index + 1).padStart(2, "0") : "");
    const tool = rows.length > 1 && first.kind === "tool_attempt";
    const glyph = tool ? first.name === "get_customer" ? "person" : "bill" : stageIcon[stageOf(first)];
    const title = tool ? "查询" + toolName(first) : titles[first.kind];
    const note = model.superseded.has(last) ? "迟到的旧结果 · 已失效" : tool ? rows.length + " 条记录 · " + titles[last.kind] : summaryText(first);
    const state = failure ? "异常" : first.delivery ? receiptText(first, reader) : "";
    const btn = button("event" + (failure ? " bad" : ""), range + " " + title + " " + note + " " + state, () => {
      go(action.index, Boolean(failure));
      if (mobile()) focusPanel("inspector");
    }, el("span", "index", range), el("span", "marker", icon(glyph)),
       el("span", "row-title", title), el("span", "note", note));
    if (failure || (first.delivery && !reader.sent(first))) btn.append(el("span", "flag", icon("alert"), "异常"));
    else if (first.delivery) btn.append(el("span", "http", first.status ? "HTTP " + first.status : state));
    btn.append(icon("right"));
    return {btn, rows, item: el("li", "", btn)};
  });
  $("list").replaceChildren(...groups.map(g => g.item));
}

function pair(name, value, cls = "") {
  return el("div", "pair", el("span", "", name), el("strong", cls, value));
}

function evidence(i, stay = true) {
  const title = titles[model.rows[i].kind];
  const label = number(i) + " " + title;
  return button("evidence", "定位 " + label, () => {
    go(i, stay, true);
    const active = $("list").querySelector('[aria-current="step"]');
    if (mobile()) focusPanel("timeline");
    else active.scrollIntoView({block: "nearest"});
  }, el("b", "", number(i)), title, icon("right"));
}

function showIssue(i) {
  activeIssue = Math.max(0, i);
  go(focusIssue(activeIssue) ?? selected, true, true);
}

function analysis(content) {
  const report = model.report;
  if (report.offline_passed) {
    content.append(el("h3", "ok", icon("check"), "离线检查通过"),
      el("p", "", "提供的记录符合账单交接要求。人工接单和退款结果仍需独立核实。"),
      pair("内部备注证据", report.facts_in_note + " / " + report.facts_required),
      pair("团队分配", "团队 #" + model.team), pair("重复执行", "结果一致"),
      el("h4", "", "关键证据"), el("div", "refs", ...model.rows
        .filter(r => ["handoff_requested", "context", "assignment"].includes(r.kind) ||
          (r.lifecycle?.outcome === "applied" && ["handoff_accepted", "handoff_in_progress"].includes(r.kind)))
        .map(row => evidence(row.index))));
    return;
  }
  const code = report.reasons[activeIssue];
  const points = report.issues[activeIssue].occurrences;
  const refs = [...new Set(points.flatMap(p => p.evidence_refs).map(indexOfRef))];
  const row = model.rows[focusIssue(activeIssue)];
  let [title, explanation, suggestion] = descriptions[code];
  const missing = points.find(p => p.observed === "missing");
  if (missing?.stage === "resolution_recorded") {
    title = "缺少处理状态记录";
    explanation = "未找到待人工处理的记录。下方证据定位到交接请求，缺失的状态没有事件编号。";
  }
  if (points.some(p => p.expected === "stop")) {
    title = "停止后仍执行后续操作";
    explanation = "先前步骤失败或结果未知。以下操作仍有记录，成功回执也不能证明执行顺序正确。";
  }
  const count = report.issues.length;
  const line = el("div", "issue-heading", el("h3", "", icon("alert"), title));
  if (count > 1) {
    const step = delta => showIssue((activeIssue + delta + count) % count);
    line.append(el("div", "pager",
      button("icon-button", "上一个问题", () => step(-1), icon("left")),
      (activeIssue + 1) + " / " + count,
      button("icon-button", "下一个问题", () => step(1), icon("right"))));
  }
  content.append(line);
  if (code === "team_mismatch") {
    const requested = row.kind === "handoff_requested";
    const received = !requested && reader.sent(row);
    content.append(el("div", "compare",
      pair("预期团队", "#" + model.team), icon("arrow"),
      pair(requested ? "请求团队" : received ? "实际分配团队" : "分配目标团队", "#" + row.team_id, "bad")));
    if (requested) {
      const actual = model.rows.find(r => r.kind === "assignment");
      if (actual) content.append(pair(reader.sent(actual) ? "实际分配团队" : "分配目标团队",
        "#" + actual.team_id, actual.team_id !== model.team ? "bad" : ""));
    }
    content.append(el("p", "", received ?
      "分配接口返回 HTTP " + row.status + "，请求已送达，但工单被分配到了错误的团队。" : explanation));
  } else {
    const receipt = !missing && row?.delivery && !reader.sent(row) && row.status ? "HTTP " + row.status + " · " : "";
    content.append(el("p", "", receipt + explanation));
    if (code === "facts_missing_or_inconsistent") {
      content.append(pair("已核实的备注证据", report.facts_in_note + " / 2", "bad"));
    }
  }
  if (points.length > 1 || points[0].expected === "stop") {
    for (const point of points) {
      if (!point.event_ref) continue;
      const r = model.rows[indexOfRef(point.event_ref)];
      content.append(pair(number(r.index) + " " + titles[r.kind],
        (r.status ? "HTTP " + r.status + " · " : "") +
        (point.expected === "stop" ? "应停止" : "异常"), "bad"));
    }
  }
  if (refs.some(i => model.superseded.has(model.rows[i]))) {
    content.append(el("p", "bad", "备注引用了迟到的旧结果。请核对最新一次查询，失败或未知时也不能沿用旧结果。"));
  }
  content.append(el("h4", "", icon("bulb"), "处理建议"), el("p", "", suggestion));
  if (refs.length) content.append(el("h4", "", icon("link"), "关联证据"),
    el("div", "refs", ...refs.map(i => evidence(i))));
  else content.append(el("p", "subtle", missing ? "此项记录缺失，没有对应事件编号。" : "此项来自案例级复测记录，没有单独的事件编号。"));
  content.append(el("code", "reason", code));
}

function details(content) {
  const row = model.rows[selected];
  const group = groups.find(g => g.rows.includes(row));
  const report = model.report;
  const data = el("div", "attributes");
  content.append(el("h3", "", icon(stageIcon[stageOf(row)]), number(selected), " " + titles[row.kind]),
    el("p", "", summaryText(row)), data);
  data.append(pair("事件位置", "events[" + row.index + "]"), pair("事件类型", row.kind));
  if (row.lifecycle) {
    const life = row.lifecycle;
    data.append(pair("回执声明版本", "v" + row.expected_version + " → v" + row.version),
      pair("生效状态", stateNames[life.state] + " · 第 " + life.attempt + " 次 · v" + life.version),
      pair("回执处理", {applied: "已采纳", rejected: "已拒绝", duplicate: "重复，未推进"}[life.outcome]));
  }
  if (row.occurred_at) data.append(pair(row.lifecycle ? "回执时间" : "客户消息时间", formatTime(row.occurred_at)));
  else data.append(pair("记录时间", "未提供，按事件顺序展示"));
  if (model.superseded.has(row)) data.append(pair("证据状态", "迟到的旧结果 · 已失效", "bad"));
  if (row.team_id) data.append(pair("预期团队", "#" + model.team));
  if (row.delivery) {
    if (report.steps[row.kind] === "after_stop") data.append(pair("流程要求", "应停止，操作仍被记录", "bad"));
    if (report.steps[row.kind] === "out_of_order") data.append(pair("流程要求", "未按交接顺序执行", "bad"));
    data.append(pair("渠道回执", receiptText(row, reader)), pair("HTTP 状态码", String(row.status ?? "未提供")));
  }
  if (row.kind === "context" && row.private && report.steps.context !== "not_run") {
    data.append(pair("交接中核实的证据", report.facts_in_note + " / 2"));
  }
  if (row.kind === "handoff_requested") content.append(el("p", "", "交接请求发出后，AI 应暂停公开回复，等待明确授权。"));
  const related = group.rows.length > 1 ? group.rows : row.kind === "context" ?
    model.rows.filter(r => r.kind === "tool_succeeded" && row.facts[r.name]?.ref === r.ref) : [];
  if (related.length) {
    content.append(el("h4", "", "相关记录"), el("div", "refs", ...related.map(r => evidence(r.index, false))));
  }
  const i = issueAt(selected);
  if (i >= 0) content.append(button("link problem", "查看此处异常", () => showIssue(i),
    icon("alert"), descriptions[report.reasons[i]][0], icon("right")));
}

function refresh() {
  const row = model.rows[selected];
  for (const node of $("flow").children) {
    const gap = analyzing ? missingStage(model.report.reasons[activeIssue]) : null;
    const active = node.dataset.key === (gap || stageOf(row));
    node.classList.toggle("current", active);
    node.setAttribute("aria-current", active ? "step" : "false");
  }
  for (const g of groups) {
    const active = g.rows.includes(row);
    g.btn.setAttribute("aria-current", active ? "step" : "false");
    if (active) {
      const list = $("list");
      const top = g.item.offsetTop;
      const bottom = top + g.item.offsetHeight;
      if (top < list.scrollTop) list.scrollTop = top;
      if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
    }
  }
  $("previous").disabled = selected === 0;
  $("next").disabled = selected === model.rows.length - 1;
  $("seek").value = selected + 1;
  $("position").textContent = (selected + 1) + " / " + model.rows.length;
  $("play").disabled = model.rows.length === 1;
  updatePlay();
  pressed("detail", !analyzing);
  pressed("diagnosis", analyzing);
  const content = document.createDocumentFragment();
  if (analyzing) analysis(content);
  else details(content);
  $("content").replaceChildren(content);
}

function go(i, diagnose = false, keepIssue = false) {
  pause();
  fromStart = false;
  selected = Math.max(0, Math.min(model.rows.length - 1, i));
  analyzing = diagnose;
  const problem = issueAt(selected);
  if (diagnose && !keepIssue && problem >= 0) activeIssue = problem;
  refresh();
}
function updatePlay() {
  const label = timer ? "暂停" : fromStart ? "从头播放" :
    selected === model.rows.length - 1 ? "重新播放" : "播放";
  $("play").setAttribute("aria-label", label);
  $("play").title = label;
  $("play").replaceChildren(icon(timer ? "pause" : "play"));
}
function pause() {
  clearInterval(timer);
  timer = null;
  updatePlay();
}
function play() {
  if (fromStart || selected === model.rows.length - 1) selected = 0;
  fromStart = false;
  analyzing = false;
  timer = setInterval(() => {
    selected++;
    const i = issueAt(selected);
    analyzing = i >= 0;
    if (analyzing) activeIssue = i;
    if (selected === model.rows.length - 1) {
      pause();
      analyzing = true;
    }
    refresh();
  }, 1600 / speed);
  refresh();
}

function renderExercise() {
  const steps = config.exercises[$("exercise-case").value];
  const messages = {
    handoff_requested: ["发起人工交接", "第 1 次请求已记录，AI 暂停公开回复。"],
    handoff_delivery_result: ["交接内容已送达", "已记录内部备注、团队分配和开放会话的成功回执，仍待人工接单。"],
    handoff_accepted: ["人工明确接单", "接单回执有效，尚未看到人工回复。"],
    handoff_in_progress: ["人工首次回复", "记录到人工服务动作，进入处理中。退款仍需另行审批。"],
    handoff_failed: ["本次交接失败", "收到失败回执，AI 继续暂停。"],
    agent_suppressed: ["客户再次发来消息", "AI 保持暂停，没有产生新的工具调用或公开回复。"]
  };
  const items = steps.map(step => {
    let message = messages[step.kind];
    if (step.trigger === "retry") {
      message = ["重新发起交接", "第 " + step.attempt + " 次请求生效，等待新的接单回执。"];
    }
    if (step.kind === "handoff_rejected") {
      message = step.trigger === "assignment" ?
        ["未确认人工接单", "只有团队分配记录，缺少明确的人工接单动作，状态变更被拒绝。"] :
        ["拒绝迟到的接单回执", "回执来自第 " + step.attempt + " 次请求，不能确认当前重试已接单。"];
    }
    const warn = ["handoff_rejected", "handoff_failed"].includes(step.kind);
    return el("li", warn ? "bad" : "", el("strong", "", message[0]), el("code", "", step.ref),
      el("p", "", message[1]));
  });
  $("exercise-steps").replaceChildren(...items);
}

function openDialog(id) {
  pause();
  $("error").hidden = true;
  if (id === "import-dialog") {
    generation++;
    $("import-tip").textContent = !$("batch-view").hidden ?
      "本次导入将替换当前批次，保留已加载的本地基线。每批最多 100 个文件，共 20 MiB。" :
      "选择单个案例立即回放，多选进入批量验收。仅在本地读取，刷新页面清除数据。";
  }
  $(id).showModal();
}
function download(name, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2) + "\n"], {type: "application/json"}));
  const a = el("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

let generation = 0;
async function importCase(files) {
  const current = ++generation;
  const dialog = $("import-dialog");
  $("error").hidden = true;
  try {
    if (!files.length) return;
    if (files.length > 1 || !$("batch-view").hidden) {
      await importBatch(files, current);
      return;
    }
    const file = files[0];
    if (file.size > reader.maxBytes) throw new reader.InvalidCase("文件超过 2 MiB，请按会话拆分。");
    const bytes = await file.arrayBuffer();
    if (current !== generation || !dialog.open) return;
    const doc = reader.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes));
    loadCase(doc);
    dialog.close();
    if (mobile()) $("verdict").scrollIntoView({block: "center"});
  } catch (e) {
    if (current !== generation || !dialog.open) return;
    const reason = e instanceof reader.InvalidCase ? e.message : "请检查 UTF-8 文件编码和 JSON 格式。";
    $("error").textContent = "导入失败，已保留当前回放。" + reason;
    $("error").hidden = false;
  }
}

document.querySelectorAll("[data-icon]").forEach(node => node.prepend(icon(node.dataset.icon)));
document.querySelectorAll(".close").forEach(btn => btn.onclick = () => btn.closest("dialog").close());
document.querySelectorAll(".template").forEach(btn => btn.onclick = () => {
  const id = btn.dataset.case;
  download(id === "first-service" ? "billing-service.json" : id === "mapped" ? "billing-mapped.json" : "billing-template.json", config.examples[id]);
});
$("samples").onchange = () => {
  const id = $("samples").value;
  if (id !== "local") loadCase(config.examples[id], id);
};
$("verdict").onclick = () => {
  showIssue(0);
  focusPanel("inspector");
};
$("previous").onclick = () => go(selected - 1);
$("next").onclick = () => go(selected + 1);
$("seek").oninput = e => go(+e.target.value - 1);
$("play").onclick = () => timer ? pause() : play();
$("speed").onclick = () => {
  speed = speed === 1 ? 2 : speed === 2 ? 0.5 : 1;
  $("speed").textContent = speed + "×";
  if (timer) {
    pause();
    play();
  }
};
for (const id of ["compact", "all"]) {
  $(id).onclick = () => {
    compact = id === "compact";
    renderList();
    refresh();
  };
}
$("diagnosis").onclick = () => showIssue(activeIssue);
$("detail").onclick = () => go(selected);
$("exercise-case").onchange = renderExercise;
$("exercise").onclick = () => {
  renderExercise();
  openDialog("exercise-dialog");
};
$("help").onclick = () => openDialog("help-dialog");
$("import").onclick = () => openDialog("import-dialog");
$("export").onclick = () => download("opencs-review.json", model.report);
$("choose").onclick = () => $("file").click();
$("file").onchange = e => {
  const files = [...e.target.files];
  e.target.value = "";
  if (files.length) importCase(files);
};
document.addEventListener("dragover", e => {
  e.preventDefault();
  if (!document.querySelector("dialog[open]")) openDialog("import-dialog");
});
document.addEventListener("drop", e => {
  e.preventDefault();
  if ($("import-dialog").open) importCase([...e.dataTransfer.files]);
  else if ($("map-dialog").open) readMapCase([...e.dataTransfer.files]);
});
document.addEventListener("keydown", e => {
  if (document.querySelector("dialog[open]") || e.altKey || e.ctrlKey || e.metaKey ||
      ["INPUT", "SELECT"].includes(e.target.tagName)) return;
  if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    e.preventDefault();
    go(selected + (e.key === "ArrowRight" ? 1 : -1));
  }
});
document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
loadCase(config.examples["wrong-team"], "wrong-team");
