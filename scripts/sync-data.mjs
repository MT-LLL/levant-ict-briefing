import fs from "node:fs/promises";
import { execFileSync } from "node:child_process";
import * as cheerio from "cheerio";

const peopleHtml = await fs.readFile("config/personnel-monitoring.html", "utf8");
const match = peopleHtml.match(/const people=(\[.*?\]);let country=/s);
if (!match) throw new Error("Unable to extract personnel data");
const people = JSON.parse(match[1]);
const peopleAudit = JSON.parse(await fs.readFile("config/people-role-audit.json", "utf8"));
const peopleSocialOverrides = JSON.parse(await fs.readFile("config/people-social-overrides.json", "utf8"));
for (const override of peopleSocialOverrides) {
  const person = people.find((candidate) => candidate.country === override.country && candidate.name === override.name);
  if (person) Object.assign(person, override);
}

for (const record of peopleAudit.records) {
  const person = people.find(candidate => candidate.id === record.id && candidate.country === record.country);
  if (!person) throw new Error("No role matching audit ID " + record.id);
  Object.assign(person, record);
}
for (const addition of peopleAudit.additions) {
  if (people.some(person => person.id === addition.id && person.country === addition.country)) throw new Error("Duplicate government role ID " + addition.id);
  people.push(addition);
}
const countryRank = { "伊拉克": 0, "约旦": 1, "黎巴嫩": 2 };
people.sort((a, b) => countryRank[a.country] - countryRank[b.country] || a.id - b.id);

const reportFiles = (await fs.readdir("legacy"))
  .filter((name) => /^w\d+-\d+\.html$/i.test(name))
  .sort((a, b) => {
    const aw = a.match(/\d+/g).map(Number);
    const bw = b.match(/\d+/g).map(Number);
    return bw[0] - aw[0] || bw[1] - aw[1];
  });
if (!reportFiles.length) throw new Error("No briefing found in legacy/");
const latestReport = reportFiles[0];

// 站点重建只更新日更状态；简报发布日期独立于构建或采集日期。
const pinned = JSON.parse(await fs.readFile("config/briefing-publication-dates.json", "utf8"));
const reportHtml = await fs.readFile(`legacy/${latestReport}`, "utf8");
function editionDate(file, html) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(pinned[file] || "")) return pinned[file];
  const page=cheerio.load(html);
  const dateMatch=page(".top-meta").first().text().match(/(\d{4})年(\d{1,2})月(\d{1,2})日/);
  if (dateMatch) return `${dateMatch[1]}-${dateMatch[2].padStart(2,"0")}-${dateMatch[3].padStart(2,"0")}`;
  try {
    const s=execFileSync("git", ["log","--reverse","--diff-filter=A","--format=%aI","--",`legacy/${file}`],{encoding:"utf8",timeout:5000,stdio:["ignore","pipe","ignore"]}).trim().split("\n")[0];
    if (s && Number.isFinite(Date.parse(s))) return new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Baghdad",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(s));
  } catch { /* No checked-in publication evidence; do not guess. */ }
  return null;
}
const generated=editionDate(latestReport,reportHtml) || "未记录";
await fs.mkdir("public/archive",{recursive:true});
for (const file of reportFiles) {
  const target=`public/archive/${file}`;
  if (file===latestReport) {
    await fs.writeFile(target, reportHtml);
  } else {
    try { await fs.access(target); }
    catch { await fs.copyFile(`legacy/${file}`,target); }
  }
}
const $ = cheerio.load(reportHtml);
const summary = $(".ov-list li").map((_, el) => $(el).text().replace(/\s+/g, " ").trim()).get();
const issue = latestReport.replace(/\.html$/i, "").toUpperCase();
const period = $(".retro-date").first().text().replace(/\s+/g, " ").trim() || "最近完整14天";
let report = { issue, period, generated, sourceFile: latestReport, summary, countries: {}, stats: {} };
for (const [code, name] of [["iq","伊拉克"],["jo","约旦"],["lb","黎巴嫩"]]) {
  const root = $(`#tab-${code}`);
  const sections = [];
  root.find(".channels > .ch-card").each((_, card) => {
    const category = $(card).find(":scope > .ch-head .ch-lbl").first().text().trim();
    const items = [];
    $(card).find(":scope > .ch-body > .ni").each((_, item) => {
      const title = $(item).find(".ni-title").first().text().replace(/\s+/g, " ").trim();
      if (!title) return;
      items.push({
        title,
        date: $(item).find(".ni-date").first().text().trim(),
        badge: $(item).find(".vbadge,.sbadge,.unverified").first().text().trim(),
        text: $(item).find(".ni-text").first().text().replace(/\s+/g, " ").trim(),
        detail: $(item).find(".ni-detail .ni-detail-body").first().text().replace(/\s+/g, " ").trim(),
        opportunity: $(item).find(".opp-box").first().text().replace(/\s+/g, " ").trim(),
        links: $(item).find(".ni-src a").map((_, a) => ({ label: $(a).text().replace(/^→\s*/, "").trim(), url: $(a).attr("href") })).get()
      });
    });
    if (items.length) sections.push({ category, items });
  });
  report.countries[code] = { name, sections };
}
const kpis = Object.fromEntries($(".kpi").map((_, card) => [[$(card).find(".kpi-lbl").text().trim(), Number($(card).find(".kpi-val").text().trim())]]).get());
const countryCounts = Object.fromEntries(Object.keys(report.countries).map((code) => {
  const stated = $(`#tab-${code} .flag-badge`).first().text().match(/(\d+)\s*条新闻/);
  return [code, stated ? Number(stated[1]) : 0];
}));
const allItems = Object.values(report.countries).flatMap((country) => country.sections.flatMap((section) => section.items));
report.stats = {
  news: kpis["本期新闻"] || allItems.length,
  opportunities: kpis["商机信号"] || allItems.filter((item) => item.opportunity).length,
  telegram: allItems.filter((item) => item.badge.includes("Telegram") || item.links.some((link) => link.url?.includes("t.me/"))).length,
  countryCounts
};

// Weekly editions use ISO year+week IDs; old biweekly paths remain unchanged.
const weekly = [];
try {
  for (const name of (await fs.readdir("legacy/weekly")).filter(n=>/^\d{4}-W\d{2}\.json$/.test(n)).sort().reverse()) {
    const wk = JSON.parse(await fs.readFile(`legacy/weekly/${name}`, "utf8"));
    if (wk.days?.length !== 7 || wk.sourceFile !== name.replace(".json", ".html")) throw new Error("Invalid weekly edition "+name);
    await fs.copyFile(`legacy/weekly/${wk.sourceFile}`,`public/archive/${wk.sourceFile}`);
    await fs.copyFile(`legacy/weekly/${name}`,`public/archive/${name}`);
    weekly.push(wk);
  }
} catch(error) { if(error.code!=="ENOENT") throw error; }
if (weekly.length) report = weekly[0];
await fs.writeFile("data/weekly-current.json", JSON.stringify(weekly[0] || {issue:null,days:[],summary:[],highlights:[]},null,2));
await fs.writeFile("data/weekly-history.json", JSON.stringify(weekly.slice(0,5).reverse().map(w=>({period:w.issue,news:w.stats.news,opportunities:w.stats.opportunities})),null,2));

const sources = JSON.parse(await fs.readFile("config/sources.json", "utf8"));
const sourceAudit = JSON.parse(await fs.readFile("config/social-audit.json", "utf8"));
for (const source of sources) {
  const current = sourceAudit.rows[source.id] ?? {};
  source.collectionMode = source.platform === "Telegram" ? "auto" : "link";
  source.identityStatus = current.identity ?? "unreviewed";
  source.identityEvidence = current.officialEvidence ?? null;
  source.identityNote = current.verificationNote ?? null;
  source.lastIdentityProofAt = current.lastEvidenceAt ?? (current.identity === "confirmed" ? sourceAudit.checkedAt : null);
  source.identityCheckedAt = sourceAudit.checkedAt;
  source.collectionCheckedAt = source.collectionMode === "auto" ? sourceAudit.checkedAt : null;
  source.collectionStatus = source.collectionMode === "auto" ? current.collection ?? "pending" : "link";
  source.collectionNote = current.checkNote ?? null;
  source.collectionDate = source.collectionCheckedAt?.slice(0,10) ?? null;
  source.posts14d = source.collectionStatus === "ok" && Number.isInteger(current.count) ? current.count : null;
  source.status = source.collectionMode === "link" ? (source.identityStatus === "confirmed" ? "已复核" : "待复核")
    : source.collectionStatus === "ok" ? "正常" : source.collectionStatus === "error" ? "采集异常" : "未能核验";
}
try {
  const healthFiles = (await fs.readdir("data/raw")).filter(n => /^health-\d{4}-\d{2}-\d{2}\.json$/.test(n)).sort();
  if (healthFiles.length) {
    const healthFile = healthFiles[healthFiles.length - 1];
    const health = JSON.parse(await fs.readFile(`data/raw/${healthFile}`, "utf8"));
    const bySource = new Map(health.map(item => [item.source, item]));
    const date = healthFile.match(/\d{4}-\d{2}-\d{2}/)[0];
    for (const source of sources.filter(item => item.collectionMode === "auto")) {
      const result = bySource.get(`telegram:@${source.handle}`);
      if (!result) continue;
      const testedAt = result.checkedAt || (date + "T00:00:00Z");
      if (Date.parse(testedAt) <= Date.parse(source.collectionCheckedAt ?? "")) continue;
      source.collectionCheckedAt = testedAt;
      source.collectionDate = date;
      source.posts14d = result.status === "ok" && Number.isInteger(result.count) ? result.count : null;
      source.collectionStatus = result.status === "ok" ? "ok" : "error";
      source.collectionNote = result.status === "ok" ? "公开预览采集正常" : "本轮公开预览未能采集；不代表没有发帖";
      source.status = result.status === "ok" ? "正常" : "采集异常";
    }
  }
} catch (e) {
  console.warn("信源健康度同步跳过：", e.message);
}
// 社媒快讯只展示中文译文；未翻译的原帖保留在 data/raw 中。
const isChineseCopy = (value) => typeof value === "string"
  && /\p{Script=Han}/u.test(value) && !/\p{Script=Arabic}/u.test(value);
const socialConfig = JSON.parse(await fs.readFile("config/social-signals.json", "utf8"));
const signalsByUrl = new Map(socialConfig
  .filter((s) => s.url && isChineseCopy(s.title) && isChineseCopy(s.summary))
  .map((s) => [s.url, s]));
try {
  const rawFiles = (await fs.readdir("data/raw")).filter((n) => /^\d{4}-\d{2}-\d{2}\.json$/.test(n)).sort();
  if (rawFiles.length) {
    const raw = JSON.parse(await fs.readFile(`data/raw/${rawFiles[rawFiles.length - 1]}`, "utf8"));
    const ccMap = { iq: "伊拉克", jo: "约旦", lb: "黎巴嫩" };
    let pending = 0;
    for (const it of raw.items || []) {
      if (it.platform !== "Telegram" || !it.url || !it.date || signalsByUrl.has(it.url)) continue;
      const title = (it.title_zh ?? it.title ?? "").trim();
      const summary = (it.summary_zh ?? it.text ?? "").replace(/\s+/g, " ").trim();
      if (!isChineseCopy(title) || !isChineseCopy(summary)) { pending++; continue; }
      signalsByUrl.set(it.url, {
        id: "auto-" + Buffer.from(it.url).toString("base64url"),
        date: it.date.slice(0, 10),
        country: ccMap[it.country] || it.country || "",
        platform: "Telegram",
        account: it.source || "",
        priority: "中",
        title,
        summary,
        impact: "",
        url: it.url
      });
    }
    console.log(`社媒快讯：${signalsByUrl.size} 条中文候选，${pending} 条未有中文译文，暂不展示`);
  }
} catch (e) {
  console.warn("社媒快讯自动合并跳过：", e.message);
}
const socialSignals = [...signalsByUrl.values()]
  .sort((a, b) => (b.date || "").localeCompare(a.date || ""))
  .slice(0, 15);
const complianceAnalysis = JSON.parse(await fs.readFile("config/compliance-analysis.json", "utf8"));

await fs.mkdir("data", { recursive: true });
await fs.writeFile("data/people.json", JSON.stringify(people, null, 2));
await fs.writeFile("data/report.json", JSON.stringify(report, null, 2));
await fs.writeFile("data/sources.json", JSON.stringify(sources, null, 2));
await fs.writeFile("data/social-signals.json", JSON.stringify(socialSignals, null, 2));
await fs.writeFile("data/compliance-analysis.json", JSON.stringify(complianceAnalysis, null, 2));

const archiveFiles = (await fs.readdir("public/archive"))
  .filter((name) => /^w\d+-\d+(?:-v\d+)?\.html$/i.test(name) && !/-v\d+\.html$/i.test(name))
  .sort((a, b) => {
    const aw = a.match(/\d+/g).map(Number);
    const bw = b.match(/\d+/g).map(Number);
    return bw[0] - aw[0] || bw[1] - aw[1];
  });
const archive = weekly.map(w=>({week:w.issue,date:w.generated,file:w.sourceFile,current:w.issue===report.issue,kind:"周报"}));
for (const file of archiveFiles) {
  const html = await fs.readFile(`public/archive/${file}`, "utf8");
  const page = cheerio.load(html);
  archive.push({
    week: file.replace(/\.html$/i, "").toUpperCase().replace("-", "—"),
    // 最新一期显示发布日期（与顶栏一致），历史期保留各自起草日期
    date: file === latestReport ? generated : (editionDate(file, html) || page(".retro-date").first().text().trim() || "历史期"),
    file,
    current: !weekly.length && file === latestReport,
    kind: "历史双周简报"
  });
}
await fs.writeFile("data/archive.json", JSON.stringify(archive, null, 2));
console.log(`Synced ${people.length} people, ${report.stats.news} news items, ${socialSignals.length} social signals, ${complianceAnalysis.countries.length} compliance profiles, ${archive.length} archives and ${sources.length} multi-platform sources from ${latestReport}.`);
