// Optional end-to-end checks. Playwright and a local Chromium installation
// are developer tools only. Run against the generated file outside the checkout.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

async function test(browser, file) {
  const context = await browser.newContext({
    offline: true, acceptDownloads: true, viewport: {width: 1366, height: 768}
  });
  const requests = [], errors = [], checks = [];
  const page = await context.newPage();
  page.setDefaultTimeout(10000);
  page.on("request", req => requests.push(req.url()));
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  const click = id => page.locator(id).click();
  const read = id => page.locator(id).innerText();
  const sample = value => page.selectOption("#samples", value);
  const row = () => read(".event[aria-current=step]");
  async function download(selector) {
    const [file] = await Promise.all([page.waitForEvent("download"), click(selector)]);
    return JSON.parse(fs.readFileSync(await file.path(), "utf8"));
  }
  const inputFile = source => ({
    name: "private-name.json", mimeType: "application/json",
    buffer: Buffer.from(typeof source === "string" ? source : JSON.stringify(source))
  });
  async function upload(source, valid = true) {
    if (!(await page.isVisible("#import-dialog"))) await click("#import");
    await page.setInputFiles("#file", inputFile(source));
    if (valid) await page.waitForSelector("#import-dialog", {state: "hidden"});
    else await page.waitForSelector("#error", {state: "visible"});
  }
  const url = pathToFileURL(file).href;
  await page.goto(url);
  assert.deepEqual(errors, []);
  assert.match(await read("#content"), /团队分配不一致/);
  assert.match(await read(".compare"), /#17[\s\S]*#9/);
  assert.match(await row(), /#12/);
  assert.ok(await page.locator(".event[aria-current=step]").evaluate(el =>
    el.getBoundingClientRect().bottom <= innerHeight));
  assert.match(await read("#summary"), /未验证[\s\S]*待人工处理/);
  checks.push("wrong-team and unverified acceptance visible on desktop");
  await click("#play");
  assert.equal(await read("#position"), "1 / 13");
  await click("#play");
  await click("#next");
  assert.equal(await read("#position"), "2 / 13");
  await click("#previous");
  await page.keyboard.press("ArrowRight");
  assert.match(await read("#content"), /tool_attempt/);
  await click("#all");
  assert.equal(await page.locator(".event").count(), 13);
  await click("#seek");
  await page.keyboard.press("End");
  assert.equal(await read("#position"), "13 / 13");
  await click("#speed");
  assert.equal(await read("#speed"), "2×");
  await click("#previous");
  await click("#play");
  await page.waitForFunction(() => document.querySelector("#play").title === "重新播放");
  await click("#diagnosis");
  await click(".evidence:first-child");
  assert.match(await row(), /#09/);
  await click(".evidence:last-child");
  assert.match(await row(), /#12/);
  await click("#detail");
  assert.match(await read("#content"), /HTTP 状态码[\s\S]*200/);
  await click("#compact");
  await click("[data-key=context]");
  assert.match(await read("#content"), /2 \/ 2/);
  checks.push("play, pause, step, speed, seek, end, evidence links and flow navigation");

  for (const [key, text] of [["note-503", "context_failed"], ["team-timeout", "assignment_unknown"]]) {
    await sample(key);
    assert.match(await read("#content"), new RegExp(text));
    assert.match(await read("#skipped"), /开放会话未执行/);
    assert.equal(await page.locator("[data-key=open]").isDisabled(), true);
  }
  await sample("missing-facts");
  assert.match(await read("#content"), /facts_missing_or_inconsistent/);
  await click("[aria-label=下一个问题]");
  assert.match(await read("#content"), /replay_changed/);
  await click("[aria-label=上一个问题]");
  await sample("two-turns");
  assert.match(await read("#meta"), /2 轮会话/);
  await sample("mapped");
  assert.match(await read("#content"), /离线检查通过/);
  checks.push("billing examples, skipped steps and multiple issues");

  await click("#exercise");
  for (const [key, text] of [["first-reply", "人工首次回复"], ["human-accepted", "尚未看到人工回复"],
      ["unanswered", "未确认人工接单"], ["late-callback", "拒绝迟到的接单回执"]]) {
    await page.selectOption("#exercise-case", key);
    assert.ok((await read("#exercise-steps")).includes(text));
    assert.match(await read("#exercise-steps"), /AI 保持暂停/);
  }
  await page.keyboard.press("Escape");
  assert.equal(await page.inputValue("#samples"), "mapped");
  assert.match(await read("#summary"), /未验证/);
  checks.push("four isolated synthetic pickup simulations preserve current review");

  await click("#help");
  const template = await download("#help-dialog [data-case=two-turns]");
  const mapped = await download("#help-dialog [data-case=mapped]");
  await page.keyboard.press("Escape");
  await upload(template);
  assert.match(await read("#meta"), /14 条事件/);
  const dirty = structuredClone(mapped);
  dirty.events.at(-2).desk = 9;
  const marker = '<img src="private.invalid" onerror="alert(1)">';
  dirty.events[3].value.plan = marker;
  dirty.events.at(-3).facts.get_customer.fields.plan = marker;
  await upload(dirty);
  assert.match(await read("#content"), /团队分配不一致/);
  assert.doesNotMatch(await read("body"), /private\.invalid|private-name/);
  const review = await download("#export");
  assert.deepEqual(review.reasons, ["team_mismatch"]);
  assert.deepEqual(review.issues[0].evidence_refs, ["events[8]", "events[11]"]);
  assert.doesNotMatch(JSON.stringify(review), /private|thread6|chat2|business/);
  checks.push("template downloads, standard and mapped imports, safe DOM and compact export");

  const mixed = structuredClone(template);
  mixed.events[1].tenant_id = "private-tenant";
  for (const bad of [mixed, review, "{", '{"x":1,"x":2}', " ".repeat(2097153)]) {
    await upload(bad, false);
    assert.doesNotMatch(await read("#error"), /private/);
    assert.match(await read("#error"), /保留当前回放/);
    assert.match(await read("#content"), /团队分配不一致/);
  }
  await page.keyboard.press("Escape");
  await page.evaluate(source => {
    const transfer = new DataTransfer();
    transfer.items.add(new File([JSON.stringify(source)], "import.json", {type: "application/json"}));
    for (const type of ["dragover", "drop"]) {
      document.dispatchEvent(new DragEvent(type, {dataTransfer: transfer, bubbles: true}));
    }
  }, template);
  await page.waitForSelector("#import-dialog", {state: "hidden"});
  assert.match(await read("#meta"), /14 条事件/);
  checks.push("invalid, mixed-scope, duplicate and oversize rejection, state preservation, drag and drop");

  const partial = structuredClone(template);
  partial.events.pop();
  await upload(partial);
  assert.match(await read("#content"), /open_unknown/);
  assert.equal(await page.locator("[data-key=open].bad").count(), 1);
  assert.equal(await page.locator("[data-key=assignment].bad").count(), 0);
  partial.expect.mode = "assignment";
  await upload(partial);
  assert.match(await read("#content"), /离线检查通过/);
  assert.equal(await page.locator("[data-key=open]").count(), 0);
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
  await page.reload();
  assert.equal(await page.inputValue("#samples"), "wrong-team");
  assert.equal(await page.locator("[value=local]").count(), 0);
  checks.push("missing receipt vs. assignment-only mode, no stored case after reload");

  const gap = structuredClone(template);
  gap.events.splice(10, 1);
  await upload(gap);
  assert.match(await read("#content"), /缺少处理状态/);
  assert.equal(await page.locator("[data-key=open].bad").count(), 0);
  assert.doesNotMatch(await read("#content"), /#13/);
  const twoTeams = structuredClone(template);
  twoTeams.events[9].team_id = 17;
  twoTeams.events[12].team_id = 88;
  await upload(twoTeams);
  assert.match(await read("#content"), /#9[\s\S]*#17[\s\S]*#88/);
  assert.equal(await page.locator("#list .event.bad").count(), 2);
  const afterStop = structuredClone(template);
  Object.assign(afterStop.events[11], {delivery: "failed", status: 503});
  await upload(afterStop);
  assert.equal(await page.locator("#list .event.bad").count(), 3);
  await click("[aria-label=下一个问题]");
  assert.match(await read("#content"), /HTTP 200 · 应停止/);
  checks.push("absence, repeated team mismatch and post-stop actions preserve all affected steps");

  const late = structuredClone(template);
  const chain = structuredClone(late.events.slice(4, 7));
  chain.forEach((r,i)=>Object.assign(r, {action_id: "new", ref: "retry-" + i}));
  chain[2].kind = "tool_failed";
  delete chain[2].value;
  late.events.splice(6, 0, ...chain);
  await upload(late);
  assert.match(await read("#content"), /迟到的旧结果/);
  assert.match(await read("#list"), /已失效/);
  assert.equal((await download("#export")).facts_in_note, 1);
  checks.push("late lookup cannot restore superseded evidence");

  await click("#import");
  const service = await download("#import-dialog [data-case=first-service]");
  await page.keyboard.press("Escape");
  await upload(service);
  assert.match(await read("#service"), /服务中[\s\S]*人工首回[\s\S]*有记录/);
  assert.match(await read("#summary"), /有记录[\s\S]*待人工处理/);
  await sample("retry-success");
  assert.match(await read("#service"), /第 2 次 · 服务中/);
  await sample("stale-callback");
  assert.match(await read("#content"), /交接次数不匹配/);
  assert.match(await read("#service"), /第 2 次 · 待接单/);
  await click("#detail");
  assert.match(await read("#content"), /已拒绝/);
  checks.push("actual imported lifecycle, first reply, retry and late rejection without implied resolution");

  await click("#import");
  await click("#map-open");
  const raw = structuredClone(template);
  for (const item of raw.events) {
    item.orgkey = item.tenant_id;
    delete item.tenant_id;
    if (item.kind === "assignment") item.kind = "dispatch";
  }
  await page.setInputFiles("#map-file", inputFile(raw));
  const selectOrg = '[aria-label="映射 orgkey"]';
  await page.waitForSelector(selectOrg);
  assert.match(await read("#map-status"), /第 1 条事件.*tenant_id/);
  await page.selectOption(selectOrg, "tenant_id");
  await click("#map-kinds");
  await page.selectOption('[aria-label="映射 dispatch"]', "assignment");
  assert.match(await read("#map-status"), /结构预检通过/);
  const mapping = await download("#save-map");
  assert.deepEqual(mapping, {columns: {orgkey: "tenant_id"}, kinds: {dispatch:"assignment"}});
  await click("#map-apply");
  assert.match(await read("#content"), /离线检查通过/);
  await click("#import");
  await click("#map-open");
  await page.setInputFiles("#map-file", inputFile(mixed));
  await page.waitForFunction(() => document.getElementById("map-status").textContent.includes("第 2 条"));
  assert.equal(await page.isDisabled("#map-apply"), true);
  await page.setInputFiles("#map-file", inputFile(raw));
  await page.waitForSelector(selectOrg);
  await page.setInputFiles("#map-config", inputFile(mapping));
  await page.waitForFunction(() => !document.getElementById("map-apply").disabled);
  await page.setInputFiles("#map-batch", [
    inputFile({...raw,case_id:"CS-201"}), inputFile({...raw,case_id:"CS-202"})
  ]);
  await page.waitForSelector("#batch-view");
  assert.equal(await page.locator("tr[data-status=passed]").count(), 2);
  checks.push("visual mapping, row diagnostics, aliases-only download, mapping reuse and batch application");

  const batchUpload = async docs => {
    await click("#import");
    await page.setInputFiles("#file", docs.map(doc => inputFile(doc)));
    await page.waitForSelector("#import-dialog", {state:"hidden"});
  };
  const ok = {...template,case_id:"CS-401"}, wrong = {...dirty,case_id:"CS-402"};
  await batchUpload([ok, wrong]);
  await click("[aria-label='核对 CS-402']");
  await click("#expect-exact");
  const firstRun = await download("#export-diff");
  assert.equal(firstRun.cases[1].status, "failure");
  assert.equal(firstRun.passed, false);
  assert.deepEqual(firstRun.current, {adjusted:1, matched:2, passed:true});
  assert.doesNotMatch(JSON.stringify(firstRun), /private|thread6|chat2|business/);
  await click("#save-base");
  assert.doesNotMatch(await read("#save-changes"), /private|thread6|chat2|business/);
  const base = await download("#confirm-save");
  assert.equal(base.cases.length,2);
  assert.doesNotMatch(JSON.stringify(base),/private|thread6|chat2|business/);
  await batchUpload([wrong, ok]);
  await page.setInputFiles("#base-file", inputFile(base));
  await page.waitForSelector("tr[data-status=expected_failure]");
  assert.equal((await download("#export-diff")).passed, true);
  await batchUpload([{...wrong,case_id:"CS-401"}, {...ok,case_id:"CS-402"}]);
  assert.equal(await page.locator("tr[data-status=new_failure]").count(), 1);
  assert.equal(await page.locator("tr[data-status=unexpected_pass]").count(), 1);
  await click("[data-filter=new_failure]");
  assert.equal(await page.locator("#batch-rows tr").count(),1);
  await click("[aria-label='回放 CS-401']");
  assert.match(await read("#content"), /团队分配不一致/);
  await click("#return-batch");
  assert.equal(await page.inputValue("#filter"), "new_failure");
  const previous = await download("#save-base");
  await page.setInputFiles("#base-file", inputFile(previous));
  await page.waitForSelector("tr[data-status=persistent]");
  await batchUpload([ok,wrong]);
  assert.equal(await page.locator("tr[data-status=fixed]").count(),2);
  await batchUpload([ok]);
  assert.equal(await page.locator("tr[data-status=missing]").count(),1);
  assert.equal(await page.isDisabled("#save-base"),true);
  await batchUpload([ok,ok,"{"]);
  assert.equal(await page.locator("tr[data-status=invalid]").count(),3);
  await page.setInputFiles("#base-file",inputFile({format:"invalid"}));
  await page.waitForSelector("#batch-notice.error");
  assert.equal(await page.locator("tr[data-status=invalid]").count(),3);
  await click("#clear-batch");
  await click("#demo");
  checks.push("portable expectations, reordered files, new/fixed/persistent, unexpected passes, missing and duplicate cases");

  const original = await download("#export-diff");
  const originalMetrics = await read("#metrics");
  const checkFirst = () => click("[aria-label='核对 CS-001']");
  assert.equal(original.matched, 6);
  assert.equal(original.total, 9);
  assert.equal(original.counts.fixed, 1);
  assert.equal(original.counts.new_failure, 1);
  await checkFirst();
  assert.ok(await page.isDisabled("#expect-pass"));
  assert.ok(await page.isDisabled("#expect-reset"));
  await click("#expect-exact");
  const adjusted = await download("#export-diff");
  const expected = structuredClone(original);
  expected.current = {adjusted:1, matched:7, passed:false};
  expected.cases[0].adjustment = {expected:original.cases[0].actual, matches:true};
  assert.deepEqual(adjusted, expected);
  assert.equal(await read("#metrics"), originalMetrics);
  assert.match(await read("#current-summary"), /手动调整\s*1[\s\S]*符合当前预期\s*7 \/ 9/);
  assert.match(await read("tr[data-status=new_failure]"),
    /CS-001[\s\S]*手动调整[\s\S]*通过[\s\S]*团队分配不一致[\s\S]*新增失败[\s\S]*符合当前预期/);
  for (const [key, count, includesFirst] of [
    ["fixed",1,false], ["new_failure",1,true], ["match",6,false], ["mismatch",3,true],
    ["current_match",7,true], ["current_mismatch",2,false], ["adjusted",1,true]
  ]) {
    await page.selectOption("#filter",key);
    assert.equal(await read("#rows-count"), count + " / 9");
    assert.equal(await page.isVisible("[aria-label='核对 CS-001']"),includesFirst);
    assert.match(await read("#filter option:checked"),new RegExp(count + "$"));
  }
  await click("[aria-label='回放 CS-001']");
  assert.match(await read(".compare"), /#17[\s\S]*#9/);
  assert.deepEqual((await download("#export")).reasons, ["team_mismatch"]);
  await click("#return-batch");
  assert.equal(await page.inputValue("#filter"),"adjusted");
  await checkFirst();
  assert.ok(await page.isDisabled("#expect-exact"));
  assert.match(await read("#compare-body"), /原基线 · 新增失败[\s\S]*原预期 · 通过[\s\S]*当前预期 · 团队分配不一致/);
  assert.match(await read("#compare-body"), /本次检查 · 团队分配不一致[\s\S]*#09、#12/);
  await page.keyboard.press("Escape");
  checks.push("CS-001 stays a new failure, original 6/9 and one fix, manual 7/9 and separate filters");

  await click("[data-filter=adjusted]");
  await click("[aria-label='核对 CS-003']");
  await click("#expect-pass");
  await click("[data-filter=current_mismatch]");
  assert.match(await read("tr[data-status=expected_failure]"), /CS-003[\s\S]*不符合当前预期/);
  assert.equal(await read("#metrics"), originalMetrics);
  const downloads = [];
  page.on("download", file => downloads.push(file.suggestedFilename()));
  await click("#save-base");
  assert.equal(await page.locator("#save-changes .change").count(), 2);
  assert.match(await read("#save-changes"),
    /CS-001[\s\S]*原预期 · 通过[\s\S]*当前预期 · 团队分配不一致[\s\S]*#09、#12[\s\S]*CS-003[\s\S]*不符合当前预期/);
  await click("#cancel-save");
  assert.deepEqual(downloads, []);
  assert.equal(await page.locator(".edit-tag").count(), 1);
  await click("[aria-label='核对 CS-003']");
  await click("#expect-exact");
  assert.match(await read("#batch-notice"), /已还原 CS-003/);
  assert.deepEqual(await download("#export-diff"), adjusted);
  await click("#save-base");
  const revised = await download("#confirm-save");
  assert.equal(revised.cases.length, 9);
  assert.deepEqual(revised.cases[0], {case_id:"CS-001",
    expected:original.cases[0].actual, observed:original.cases[0].actual});
  assert.deepEqual(await download("#export-diff"), adjusted);
  await page.selectOption("#filter","all");
  for (const width of [1440,1024,768,390,320]) {
    await page.setViewportSize({width,height:820});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Batch overflow at " + width);
  }
  await click("[data-filter=adjusted]");
  await checkFirst();
  await click("#expect-reset");
  assert.match(await read("#batch-notice"), /已还原 CS-001/);
  assert.ok(await page.isHidden("#current-summary"));
  assert.equal(await page.inputValue("#filter"), "all");
  assert.equal(await read("#rows-count"), "9 / 9");
  assert.equal(await read("#metrics"), originalMetrics);
  assert.deepEqual(await download("#export-diff"),original);
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
  checks.push("mismatching edit, review all changes before saving, cancel, v1 snapshot, exact restoration and no storage");
  await click("#view-single");
  await page.reload();

  for (const width of [1440, 1024, 880, 768, 390, 320]) {
    await page.setViewportSize({width, height: 820});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      "Page overflow at width " + width);
  }
  await click("#verdict");
  await click(".evidence:first-child");
  assert.match(await row(), /#09/);
  await click("#all");
  await click("#list li:first-child button");
  assert.match(await read("#content"), /events\[0\]/);
  await upload(template);
  assert.match(await read("#content"), /离线检查通过/);
  checks.push("responsive widths from 320 to 1440, phone evidence and import");
  assert.deepEqual(errors, []);
  assert.ok(requests.length > 0 && requests.every(r => r === url));
  checks.push("only the local HTML requested, no console or script errors");
  await context.close();
  return {browser: browser.version(), passed: true, checks};
}

(async () => {
  const browser = await chromium.launch({
    headless: true, channel: process.env.CHROME_CHANNEL || undefined,
    args: ["--disable-background-networking", "--disable-extensions"]
  });
  try {
    process.stdout.write(JSON.stringify(await test(browser, process.argv[2]), null, 2) + "\n");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
