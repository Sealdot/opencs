// The viewer only renders fixed descriptions, timestamps, team numbers,
// event positions and receipt codes. Free text and payloads stay out of the DOM.
const stages = [
  ["event_received", "客户消息", "message"],
  ["tool", "信息核验", "search"],
  ["reply", "AI 回复", "bot"],
  ["handoff_requested", "发起交接", "handoff"],
  ["context", "内部备注", "note"],
  ["assignment", "团队分配", "users"],
  ["open", "开放会话", "inbox"],
  ["lifecycle", "人工服务", "person"]
];

const descriptions = {
  handoff_event_conflict: ["回执编号冲突", "同一事件编号对应多条不同记录。", "核对原始事件，保持重投内容一致。"],
  handoff_id_mismatch: ["交接编号不匹配", "回执没有对应到本次交接请求。", "核对 handoff_id 与请求的 action_id。"],
  handoff_source_mismatch: ["人工证据来源不符", "回执来源与所声明的动作不符。分配回执无法证明接单。", "核对明确的人工接单和首次人工回复记录。"],
  handoff_attempt_mismatch: ["交接次数不匹配", "回执不属于当前有效请求，状态保持不变。", "核对重试编号，忽略旧请求的迟到回执。"],
  handoff_version_mismatch: ["回执版本冲突", "预期版本或新版本与当前交接进度不符。", "逐条核对版本。每次有效变更只增加一个版本。"],
  handoff_transition_invalid: ["交接顺序不合法", "该动作不能从当前交接状态生效。", "检查是否已明确接单。首次人工回复需在接单记录之后。"],
  handoff_failed: ["人工交接失败", "最近一次交接失败，尚未记录有效重试。", "核对失败原因和责任归属，保持 AI 暂停。"],
  handoff_cancelled: ["人工交接已取消", "交接已取消，无法据此确认业务完成。", "核对取消记录和后续责任归属，保持 AI 暂停。"],
  team_mismatch: ["团队分配不一致", "交接记录中的团队与预期配置不一致。",
    "核对账单争议的团队映射和分配参数，确认工单归属后再继续处理。"],
  context_failed: ["内部备注写入失败", "渠道拒绝了内部备注，后续分配应停止。",
    "核对备注内容、权限和失败回执，排查期间保持 AI 暂停。"],
  context_unknown: ["内部备注送达未知", "缺少有效的备注写入回执，无法确认是否已写入。",
    "先在目标会话核实备注是否已存在，避免重复写入。"],
  assignment_failed: ["团队分配失败", "已收到团队分配失败记录，无法确认有效归属。",
    "检查目标团队、成员权限与渠道回执，保留已有备注。"],
  assignment_unknown: ["团队分配结果未知", "缺少有效的团队分配回执，无法确认工单归属。",
    "核对目标会话当前所属团队，再决定是否重试。请勿重复写入备注。"],
  open_failed: ["会话开放失败", "渠道记录显示会话开放失败，人工队列可能无法看到此会话。",
    "核对会话状态和开放权限，检查失败回执。"],
  open_unknown: ["会话状态未知", "缺少有效的开放回执，无法确认会话已开放。",
    "先核实渠道中的会话状态，再决定是否重试。"],
  forbidden_tool: ["查询工具未获允许", "账单争议只允许查询客户和账单，记录包含其他工具。",
    "检查工具授权范围，退款应交由人工审批。"],
  tool_authorization_conflict: ["查询授权链不完整", "查询请求、授权和结果的顺序、轮次或操作标识不匹配，或交接后仍在调用工具。",
    "逐项核对同一轮的请求、授权与查询结果，并检查交接后的暂停逻辑。"],
  reply_after_handoff: ["交接后仍有 AI 回复", "发起人工交接后出现了新的 AI 公开回复。",
    "检查交接时的暂停逻辑，并在发送排队消息前再次检查权限。"],
  reply_receipt_conflict: ["回复状态与回执冲突", "记录标记为已发送，但缺少有效的 HTTP 2xx 回执。",
    "核对回复的操作标识和对应的渠道回执。"],
  reply_unconfirmed: ["AI 回复未确认", "没有足够的送达证据确认客户回复已发送。",
    "查找原始发送记录和渠道回执，避免重复回复。"],
  channel_target_mismatch: ["目标会话不一致", "实际发送目标与预期的外部会话标识不一致。",
    "检查内部会话与外部收件箱的绑定关系。"],
  channel_sequence_inconsistent: ["交接操作顺序异常", "出现重复操作标识、顺序错误或停止后继续执行的记录。",
    "依次核对交接请求、备注、分配及开放记录。失败或结果未知时应停止。"],
  delivery_inconsistent: ["交接回执不一致", "操作标识、开放状态或 HTTP 回执与交接要求不符。",
    "核对主请求、子操作标识及实际回执。"],
  draft_replaced: ["回复草稿被替换", "记录显示原始回复草稿经过了替换。",
    "在授权环境中将原草稿与批准的账单回复比对。"],
  unexpected_public_text: ["回复模板不一致", "使用的模板标识与预期配置不符。",
    "核对所用模板和审批记录。模板标识无法验证实际文案。"],
  facts_missing_or_inconsistent: ["备注证据缺失或不一致", "客户方案或账单核验结果缺失、失效，或备注与查询记录不一致。",
    "检查最近两轮查询的授权、有效期、必需字段和引用编号。"],
  note_missing_or_inconsistent: ["内部备注可见性异常", "交接备注未标为私有，不能作为有效的内部交接材料。",
    "核对备注的私有标记并检查可见范围。"],
  replay_changed: ["重复执行结果发生变化", "独立复测记录显示结果改变或出现了重复操作。",
    "核对重复事件的操作标识、去重记录和交接结果。"],
  replay_unverified: ["缺少重复执行验证", "文件没有提供独立复测的结果。",
    "取得实际复测记录后填写 replay_unchanged，不要推测结果。"],
  turn_without_handoff: ["未发起人工交接", "账单争议需要人工审批，当前记录缺少交接请求。",
    "检查最后一轮的转人工决策和请求记录。"],
  request_missing_or_inconsistent: ["交接请求或处理状态异常", "交接请求、退款审批原因或待人工处理状态缺失或不一致。",
    "核对唯一的交接请求和待人工处理记录，退款审批应由人工完成。"],
  request_event_mismatch: ["会话轮次不匹配", "操作没有对应当前客户轮次、意图不符，或交接后又收到客户消息。",
    "检查事件所属轮次、客户意图及交接边界。"]
};

const stateNames = {
  requested: "待接单", accepted: "已接单", in_progress: "服务中",
  failed: "交接失败", cancelled: "已取消", completed: "交接完成", missing: "无请求"
};
const titles = {
  handoff_accepted: "人工明确接单", handoff_in_progress: "人工首次回复",
  handoff_failed: "本次交接失败", handoff_retried: "重新发起交接",
  handoff_completed: "人工服务结束", handoff_cancelled: "交接取消",
  event_received: "收到客户消息", reply: "发送 AI 回复", handoff_requested: "发起人工交接",
  resolution_recorded: "记录处理状态", context: "写入内部备注", assignment: "分配处理团队",
  open: "开放会话", tool_attempt: "发起查询", tool_prepared: "核对查询授权",
  tool_succeeded: "查询成功", tool_failed: "查询失败", tool_unknown: "查询结果未知", tool_denied: "拒绝查询"
};

function stageOf(row) {
  if (Object.hasOwn(config.rules.callbacks, row.kind)) return "lifecycle";
  if (row.kind.startsWith("tool_")) return "tool";
  if (row.kind === "resolution_recorded") return "handoff_requested";
  return row.kind;
}

function toolName(row) {
  if (row.name === "get_customer") return "客户信息";
  if (row.name === "get_invoice") return "账单信息";
  return "未允许的工具";
}

function formatTime(raw) {
  const date = new Date(raw.replace(",", ".").replace(" ", "T"));
  return date.toISOString().slice(0, 19).replace("T", " ") + " UTC";
}

function summaryText(row) {
  if (stageOf(row) === "lifecycle") {
    const status = {rejected: "未采纳", duplicate: "重复回执", applied: "已记录"}[row.lifecycle.outcome];
    return "第 " + row.attempt + " 次 · " + status + (row.occurred_at ? " · " +
      formatTime(row.occurred_at).split(" ")[1] + " UTC" : "");
  }
  switch (row.kind) {
    case "event_received":
      return "第 " + row.turn + " 轮 · " + formatTime(row.occurred_at).split(" ")[1] + " UTC";
    case "tool_prepared":
      return toolName(row) + (row.authorized ? " · 已授权" : " · 未授权");
    case "reply":
      return row.draft_replaced ? "草稿已替换" : "公开回复";
    case "handoff_requested":
      return "请求团队 #" + row.team_id;
    case "resolution_recorded":
      return row.resolution === "pending_human" ? "待人工处理" : "状态异常";
    case "context":
      return row.private ? "私有 · " + Object.keys(row.facts).length + " 组事实" : "非私有";
    case "assignment":
      return "目标团队 #" + row.team_id;
    case "open":
      return row.state === "open" ? "目标状态为开放" : "目标状态异常";
    default:
      return toolName(row);
  }
}

function receiptText(row, reader) {
  if (!row.delivery) return "";
  if (reader.sent(row)) return "已送达";
  if (row.delivery === "failed") return "失败";
  if (row.delivery === "sent") return "回执冲突";
  return "结果未知";
}
