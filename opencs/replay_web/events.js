// Browser counterpart of billing_import, billing_checks and billing_events.
// Keep the report byte-independent of row aliases and free of source identifiers.
function createReader(rules) {
  const owns = Object.hasOwn;
  const isObject = value => value !== null && typeof value === "object" &&
    !Array.isArray(value) && !(value instanceof Number);
  const text = value => typeof value === "string" && Boolean(value.trim());
  const subset = (value, keys) => isObject(value) && Object.keys(value).every(k => keys.includes(k));
  const shape = (value, keys, extra = []) =>
    subset(value, keys.concat(extra)) && keys.every(k => owns(value, k));
  const team = n => Number.isSafeInteger(n) && n > 0;
  const tools = rules.tools;
  const limit = 2000;
  const maxBytes = 2 * 1024 * 1024;

  class InvalidCase extends Error {}
  function check(valid, reason, index) {
    if (!valid) {
      const prefix = index === undefined ? "" : "第 " + (index + 1) + " 条事件 · ";
      throw new InvalidCase(prefix + reason);
    }
  }

  function parse(source) {
    // The native parser checks syntax. Keep a separate key set per object because
    // JSON.parse silently replaces duplicate keys, including escaped equivalents.
    let doc;
    try {
      doc = JSON.parse(source, (_, value, context) => {
        if (typeof value !== "number") return value;
        check(Number.isFinite(value), "数值必须是有限数字。");
        // Python compares the JSON forms of evidence (e.g. 1.0 and 1 differ).
        if (context && /[eE.]/.test(context.source)) return new Number(value);
        check(!Number.isInteger(value) || Number.isSafeInteger(value), "整数超过浏览器的精度范围。");
        return value;
      });
    } catch (e) {
      if (e instanceof InvalidCase) throw e;
      throw new InvalidCase("无法读取 JSON。请检查文件编码、括号和逗号。");
    }
    const stack = [];
    const tokens = /"(?:[^"\\]|\\.)*"\s*:?|[{}\[\]]/g;
    for (const [token] of source.matchAll(tokens)) {
      if (token === "{" || token === "[") {
        check(stack.length < 32, "JSON 嵌套过深。");
        stack.push(new Set());
      } else if (token === "}" || token === "]") {
        stack.pop();
      } else if (token.endsWith(":")) {
        const key = JSON.parse(token.slice(0, -1));
        check(!stack.at(-1).has(key), "JSON 中存在重复字段，请保留唯一的字段名。");
        stack.at(-1).add(key);
      }
    }
    return doc;
  }

  // A portable ISO subset. Reject local time and impossible dates. Preserve
  // microseconds when comparing turn order and expiring previous evidence.
  function instant(raw) {
    const m = /^(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d)(?:[.,](\d+))?)?(Z|[+-]\d\d:?\d\d)$/.exec(raw);
    if (!m) return null;
    const [, y, mo, d, h, min, s = "00", fraction = "", zone] = m;
    const day = y + "-" + mo + "-" + d;
    const date = new Date(day + "T00:00:00Z");
    if (+y === 0 || !Number.isFinite(+date) || date.toISOString().slice(0, 10) !== day ||
        +h > 23 || +min > 59 || +s > 59) return null;
    const ms = Date.parse(day + "T" + h + ":" + min + ":" + s + zone);
    if (!Number.isFinite(ms)) return null;
    return BigInt(ms) * 1000n + BigInt((fraction + "000000").slice(0, 6));
  }

  function aliases(value, choices) {
    check(isObject(value), "字段映射必须是对象。");
    const map = new Map(Object.entries(value));
    check(new Set(map.values()).size === map.size && [...map].every(([k, v]) =>
      text(k) && choices.includes(v) && (!choices.includes(k) || k === v)), "字段映射无效或有歧义。");
    return map;
  }

  function validate(row, i) {
    const keys = rules.columns[row.kind];
    const receipt = keys.includes("delivery");
    const valid = (ok, msg) => check(ok, msg, i);
    const callback = owns(rules.callbacks, row.kind);
    const required = rules.base.concat(keys);
    const missing = required.filter(k => !owns(row, k));
    valid(!missing.length, "缺少字段 " + missing.join("、") + "。");
    valid(shape(row, required, receipt ? ["status"] : callback ? ["occurred_at"] : []), "含有该类型不允许的额外字段。");
    for (const k of keys) {
      if (["arguments", "value", "facts"].includes(k)) continue;
      if (["attempt", "version", "expected_version"].includes(k)) {
        valid(team(row[k]), k + " 需要正整数。");
        continue;
      }
      if (["private", "authorized", "draft_replaced"].includes(k)) {
        valid(typeof row[k] === "boolean", k + " 需要布尔值。");
      } else if (k === "team_id") {
        valid(team(row[k]), "team_id 需要正整数。");
      } else valid(text(row[k]), k + " 需要非空文本。");
    }
    if (callback && owns(row, "occurred_at")) {
      valid(text(row.occurred_at) && instant(row.occurred_at) !== null, "回执时间需要包含时区。");
    }
    if (receipt) {
      valid(["sent", "failed", "unknown"].includes(row.delivery), "送达状态无效。");
      valid(!owns(row, "status") || (Number.isInteger(row.status) &&
        row.status >= 100 && row.status <= 599), "HTTP 状态码无效。");
    }
    if (row.kind === "tool_attempt" || row.kind === "tool_succeeded") {
      const value = row.arguments ?? row.value;
      const ids = ["customer_id", "invoice_id"];
      const allowed = row.kind === "tool_attempt" ? ids :
        ids.concat(rules.fields, "expired", "stale", "expires_at");
      valid(subset(value, allowed), "查询参数或结果包含不支持的字段。");
      for (const [key, v] of Object.entries(value)) {
        if (["stale", "expired", "duplicate_charge"].includes(key)) {
          valid(typeof v === "boolean", key + " 需要布尔值。");
        } else if (key === "amount") {
          valid(Number.isFinite(v) || v instanceof Number, "金额需要有限数字。");
        } else valid(text(v), key + " 需要非空文本。");
      }
    }
    if (row.kind === "context") {
      valid(subset(row.facts, tools) && Object.values(row.facts).every(f =>
        shape(f, ["ref", "fields"]) && text(f.ref) && subset(f.fields, rules.fields)),
        "内部备注的事实引用或字段无效。");
    }
  }

  function mappingTables(mapping) {
    check(subset(mapping, ["columns", "kinds"]), "字段映射格式无效。");
    const {columns = {}, kinds = {}} = mapping;
    return {
      cols: aliases(columns, rules.base.concat("status", ...Object.values(rules.columns))),
      names: aliases(kinds, Object.keys(rules.columns))
    };
  }

  function normalize(doc) {
    check(shape(doc, ["format", "scope", "expect", "events"], ["mapping", "replay_unchanged", "case_id"]) &&
      doc.format === rules.format, "仅支持 opencs.billing.v1 脱敏案例，请使用模板核对格式。");
    check(!owns(doc, "replay_unchanged") || typeof doc.replay_unchanged === "boolean",
      "重复执行结果需要布尔值。");
    check(!owns(doc, "case_id") || (text(doc.case_id) && /^CS-[0-9]{3,8}$/.test(doc.case_id)),
      "案例编号应使用 CS-001 格式，数字部分为 3 到 8 位。");
    const {scope, expect, events, mapping = {}} = doc;
    check(shape(scope, ["tenant_id", "conversation_id", "customer_id"]) &&
      Object.values(scope).every(text), "请检查租户、会话和客户的脱敏标识。");
    check(shape(expect, ["mode", "external_conversation_id", "team_id", "reply_template", "required_fields"]) &&
      ["assignment", "agent_bot"].includes(expect.mode) && team(expect.team_id) &&
      text(expect.external_conversation_id) && text(expect.reply_template), "请检查预期交接配置。");
    const fields = expect.required_fields;
    check(Array.isArray(fields) && fields.length === new Set(fields).size &&
      rules.required.every(k => fields.includes(k)) && fields.every(k => rules.fields.includes(k)),
      "请检查内部备注的必需字段。");
    const {cols, names} = mappingTables(mapping);
    check(Array.isArray(events) && events.length > 0 && events.length <= limit,
      "每个文件需要 1 至 2,000 条有序事件。");
    const refs = new Set(), turns = new Set();
    let lastTime = null;
    return events.map((event, i) => {
      check(isObject(event), "事件应为对象。", i);
      const row = Object.create(null);
      for (const [key, value] of Object.entries(event)) {
        const k = cols.get(key) ?? key;
        check(!owns(row, k), "映射后的字段名重复。", i);
        row[k] = value;
      }
      const missing = rules.base.filter(k => !text(row[k]));
      check(!missing.length, "事件标识缺失或无效 " + missing.join("、") + "。", i);
      check(row.tenant_id === scope.tenant_id, "tenant_id 与案例租户不一致，请拆分案例。", i);
      check(row.conversation_id === scope.conversation_id, "conversation_id 与案例会话不一致，请拆分案例。", i);
      row.kind = names.get(row.kind) ?? row.kind;
      check(owns(rules.columns, row.kind), "不支持此事件类型。", i);
      check(!refs.has(row.ref), "事件引用重复。", i);
      refs.add(row.ref);
      validate(row, i);
      if (owns(rules.callbacks, row.kind)) check(row.customer_id === scope.customer_id, "客户标识不一致。", i);
      if (row.kind === "event_received") {
        check(row.customer_id === scope.customer_id && !turns.has(row.event_id),
          "客户不一致或会话轮次重复。", i);
        const time = instant(row.occurred_at);
        check(time !== null && (lastTime === null || time >= lastTime),
          "请按时间排序并使用带时区的时间，如 2026-09-07T08:00:00Z。", i);
        turns.add(row.event_id);
        lastTime = time;
      }
      row.index = i;
      row.turn = turns.size;
      return row;
    });
  }

  function checkTools(rows, issue) {
    const actions = new Map();
    let turn, requested = false;
    for (const row of rows) {
      const {kind, event_id: id, action_id: key, name} = row;
      if (kind === "event_received") turn = id;
      if (kind === "handoff_requested") requested = true;
      if (!kind.startsWith("tool_")) continue;
      if (!tools.includes(name)) issue("forbidden_tool", row);
      if (!actions.has(key)) actions.set(key, []);
      const chain = actions.get(key);
      chain.push(row);
      let valid;
      if (kind === "tool_attempt") valid = chain.length === 1;
      else if (["tool_prepared", "tool_denied"].includes(kind)) {
        valid = chain.length === 2 && chain[0].kind === "tool_attempt" && row.authorized !== false;
      } else valid = chain.length === 3 && chain[1].kind === "tool_prepared";
      if (!valid || requested || !turn || id !== turn ||
          chain[0].event_id !== turn || chain[0].name !== name) {
        issue("tool_authorization_conflict", ...chain.slice(0, 3));
      }
    }
    for (const chain of actions.values()) {
      if (["tool_attempt", "tool_prepared"].includes(chain.at(-1).kind)) {
        issue("tool_authorization_conflict", ...chain.slice(0, 3));
      }
    }
  }

  // Only the current and previous turns can contribute facts. A fresh
  // attempt supersedes the old result even if that attempt fails.
  function project(prior, request, customer, superseded) {
    const turns = prior.filter(r => r.kind === "event_received");
    if (turns.at(-1)?.event_id !== request.event_id) return {};
    const at = instant(turns.at(-1).occurred_at);
    const selected = {}, pending = new Map(), latest = new Map();
    let invoice;
    for (const row of prior.slice(turns.slice(-2)[0].index)) {
      const {kind, action_id: key, name, value} = row;
      if (kind === "event_received") { pending.clear(); latest.clear(); }
      if (kind === "tool_attempt") {
        delete selected[name];
        latest.set(name, key);
        pending.set(key, row);
      } else if (kind.startsWith("tool_") && kind !== "tool_prepared") {
        const attempt = pending.get(key);
        pending.delete(key);
        if (kind !== "tool_succeeded" || !tools.includes(name) || attempt?.name !== name) continue;
        if (latest.get(name) !== key) {
          superseded.add(row);
          continue;
        }
        for (const data of [attempt.arguments, value]) {
          if (data.customer_id && data.customer_id !== customer) return {};
          if (data.invoice_id) {
            if (invoice && invoice !== data.invoice_id) return {};
            invoice = data.invoice_id;
          }
        }
        if (value.stale || value.expired) continue;
        if (value.expires_at) {
          const expiry = instant(value.expires_at);
          if (expiry === null || expiry <= at) continue;
        }
        const keys = name === "get_customer" ? ["plan"] : ["duplicate_charge", "invoice_id", "amount"];
        if (owns(value, keys[0])) {
          selected[name] = {ref: row.ref, fields: Object.fromEntries(
            keys.filter(k => owns(value, k)).map(k => [k, value[k]]))};
        }
      }
    }
    return selected;
  }

  function verifyFacts(prior, note, request, doc, issue, superseded) {
    const source = project(prior, request, doc.scope.customer_id, superseded);
    let count = 0;
    for (const name of tools) {
      const keys = name === "get_customer" ? ["plan"] : doc.expect.required_fields.filter(k => k !== "plan");
      const expected = source[name], fact = note.facts[name];
      if (expected && fact && expected.ref === fact.ref && keys.every(k => owns(fact.fields, k)) &&
          Object.entries(fact.fields).every(([key, value]) => {
            const original = expected.fields[key];
            if (original instanceof Number) return value instanceof Number && Object.is(+value, +original);
            return original === value;
          })) {
        count++;
      } else {
        const last = prior.filter(r => r.kind.startsWith("tool_") && r.name === name && !superseded.has(r)).slice(-1);
        const cited = [...superseded].filter(r => r.name === name && r.ref === fact?.ref);
        issue("facts_missing_or_inconsistent", ...last, ...cited, note);
      }
    }
    return count;
  }

  function sent(row) {
    return row.delivery === "sent" && row.status >= 200 && row.status < 300;
  }

  function lifecycle(rows, issue, locator) {
    if (!rows.some(r => owns(rules.callbacks, r.kind))) return {};
    const turns = new Set(rows.filter(r => !owns(rules.callbacks, r.kind)).map(r => r.event_id));
    const seen = new Map(), history = [];
    let state = "missing", attempt = 0, version = 0, accepted = false, replied = false;
    let request, lastChange;
    for (const row of rows) {
      if (row.kind === "handoff_requested" && !request) {
        request = row;
        state = "requested";
        attempt = version = 1;
      }
      if (!owns(rules.callbacks, row.kind)) continue;
      const [target, source, trigger] = rules.callbacks[row.kind];
      const prior = seen.get(row.event_id);
      let outcome = "applied", problem;
      if (turns.has(row.event_id)) problem = "handoff_event_conflict";
      else if (prior) {
        const same = ["kind", "occurred_at", ...rules.columns[row.kind]].every(k => prior[k] === row[k]);
        if (!same) problem = "handoff_event_conflict";
        else outcome = "duplicate";
      } else if (!request || row.handoff_id !== request.action_id) problem = "handoff_id_mismatch";
      else if (row.source !== source) problem = "handoff_source_mismatch";
      else if (row.attempt !== attempt + Number(trigger === "retry")) problem = "handoff_attempt_mismatch";
      else if (row.expected_version !== version || row.version !== version + 1) problem = "handoff_version_mismatch";
      else if (!rules.edges.some(([a, b, t]) => a === state && b === target && t === trigger)) {
        problem = "handoff_transition_invalid";
      }
      if (!prior) seen.set(row.event_id, row);
      if (problem) {
        outcome = "rejected";
        issue(problem, ...[prior || lastChange || request, row].filter(Boolean));
      } else if (outcome === "applied") {
        state = target;
        version = row.version;
        attempt = row.attempt;
        lastChange = row;
        if (trigger === "retry") accepted = replied = false;
        else if (target === "accepted") accepted = true;
        else if (target === "in_progress") replied = true;
      }
      history.push({event_ref: locator(row.index), outcome, state, attempt, version});
    }
    if (state === "failed" || state === "cancelled") issue("handoff_" + state, lastChange);
    return {
      human_acceptance: accepted ? "recorded" : "not_verified",
      first_reply: replied ? "recorded" : "not_verified",
      lifecycle: {state, attempt, version, history}
    };
  }

  function inspect(doc) {
    const rows = normalize(doc);
    const {expect} = doc;
    const found = new Map(), occurrences = new Map(), superseded = new Set(), receipts = [];
    const locator = i => "events[" + i + "]";
    function record(code, refs, missing = null, expected = "match") {
      const indexes = [...new Set(refs.map(row => row.index))];
      if (!found.has(code)) {
        found.set(code, indexes);
        occurrences.set(code, []);
      }
      const row = missing ? null : refs.at(-1);
      const point = {
        event_ref: row ? locator(row.index) : null,
        stage: missing || row?.kind || "replay",
        observed: missing ? "missing" : row ? row.delivery || "recorded" : "changed",
        expected: missing ? "recorded" : expected,
        evidence_refs: indexes.map(locator)
      };
      const points = occurrences.get(code);
      if (JSON.stringify(points.at(-1)) !== JSON.stringify(point)) points.push(point);
    }
    function issue(code, ...refs) { record(code, refs); }
    checkTools(rows, issue);
    const human = lifecycle(rows, issue, locator);
    const names = expect.mode === "agent_bot" ? ["context", "assignment", "open"] : ["context", "assignment"];
    const steps = Object.fromEntries(names.map(k => [k, "not_run"]));
    const actions = new Set();
    let request, turn, resolution;
    let replies = 0, replaced = false, facts = 0, stopped = false, cursor = 0;
    for (const row of rows) {
      const {kind, event_id: id, action_id: key} = row;
      if (kind === "event_received") {
        turn = id;
        if (request || row.intent !== rules.intent) issue("request_event_mismatch", row);
        continue;
      }
      if (owns(rules.callbacks, kind)) continue;
      if (id !== turn) issue("request_event_mismatch", row);
      if (kind === "tool_attempt" || kind === "handoff_requested" || row.delivery) {
        if (actions.has(key)) issue("channel_sequence_inconsistent", row);
        actions.add(key);
      }
      if (kind.startsWith("tool_")) continue;
      if (kind === "handoff_requested") {
        if (request || row.reason !== rules.reason) issue("request_missing_or_inconsistent", row);
        if (row.team_id !== expect.team_id) issue("team_mismatch", row);
        request = row;
        continue;
      }
      if (kind === "resolution_recorded") {
        if (!request || resolution || row.resolution !== rules.resolution) {
          issue("request_missing_or_inconsistent", row);
        }
        resolution = row.resolution;
        continue;
      }
      receipts.push({stage: kind, event_ref: locator(row.index), delivery: row.delivery,
        status: row.status ?? null, confirmed: sent(row)});
      if (row.target !== expect.external_conversation_id) issue("channel_target_mismatch", row);
      if (kind === "reply") {
        replies++;
        if (request) issue("reply_after_handoff", request, row);
        if (row.draft_replaced) {
          issue("draft_replaced", row);
          replaced = true;
        }
        if (row.template_id !== expect.reply_template) issue("unexpected_public_text", row);
        if (!sent(row)) issue(row.delivery === "sent" ? "reply_receipt_conflict" : "reply_unconfirmed", row);
        continue;
      }
      if (!request || stopped || kind !== names[cursor]) {
        if (steps[kind] === "not_run") steps[kind] = stopped ? "after_stop" : "out_of_order";
        record("channel_sequence_inconsistent", [row], null, stopped ? "stop" : "sequence");
        continue;
      }
      if (key !== request.action_id + ":" + kind) issue("delivery_inconsistent", request, row);
      if (kind === "context") {
        if (!row.private) issue("note_missing_or_inconsistent", row);
        else facts = verifyFacts(rows.slice(0, request.index), row, request, doc, issue, superseded);
      }
      if (kind === "assignment" && row.team_id !== expect.team_id) issue("team_mismatch", request, row);
      if (kind === "open" && row.state !== "open") issue("delivery_inconsistent", row);
      cursor++;
      if (sent(row)) steps[kind] = "sent";
      else {
        stopped = true;
        steps[kind] = row.delivery === "failed" ? "failed" : "unknown";
        if (row.delivery === "sent") issue("delivery_inconsistent", row);
        issue(kind + "_" + steps[kind], row);
      }
    }
    if (!replies) record("reply_unconfirmed", request ? [request] : [], "reply");
    if (!request) record("turn_without_handoff", [], "handoff_requested");
    else if (!stopped && cursor < names.length) {
      steps[names[cursor]] = "unknown";
      record(names[cursor] + "_unknown", [request], names[cursor]);
    }
    if (!resolution) record("request_missing_or_inconsistent", request ? [request] : [], "resolution_recorded");
    if (doc.replay_unchanged !== true) {
      if (owns(doc, "replay_unchanged")) issue("replay_changed");
      else record("replay_unverified", [], "replay");
    }
    const position = indexes => indexes.length ? Math.max(...indexes) : rows.length;
    const issues = [...found].sort((a, b) => position(a[1]) - position(b[1])).map(([code, refs]) => ({
      code, occurrences: occurrences.get(code), evidence_refs: refs.map(locator), next_action: rules.advice[code]
    }));
    const report = {
      offline_passed: issues.length === 0, reasons: issues.map(i => i.code), issues,
      receipts, superseded_results: [...superseded].map(row => locator(row.index)),
      scenario_passed: null, request: request ? "requested" : "missing", steps,
      facts_in_note: facts, facts_required: 2, reply_replaced: replaced,
      human_acceptance: "not_verified", ...human, resolution: resolution === "pending_human" ? resolution : null
    };
    return {rows, report, superseded, mode: expect.mode, team: expect.team_id};
  }

  return {inspect, parse, sent, mappingTables, maxBytes, InvalidCase};
}

if (typeof module !== "undefined") module.exports = createReader;
