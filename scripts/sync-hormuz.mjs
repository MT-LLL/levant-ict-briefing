import { readFile, writeFile, rename } from "node:fs/promises";
import { load } from "cheerio";

const IMF = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query";
const MARAD = "https://www.maritime.dot.gov/msci-advisories";
const output = new URL("../data/hormuz-monitor.json", import.meta.url);
const baselineStart = "2025-02-28";
const day = 86400000;
const iso = (ms) => new Date(ms).toISOString().slice(0, 10);
function dateOnly(value) {
  const s = typeof value === "number" ? iso(value) : value;
  if (typeof s !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(s) || !Number.isFinite(Date.parse(s)) || iso(Date.parse(s)) !== s) throw new Error("Invalid date");
  return s;
}
const get = async (url) => {
  const response = await fetch(url, { signal: AbortSignal.timeout(25000) });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response;
};
function normalize(body) {
  if (body.error || body.exceededTransferLimit || !Array.isArray(body.features) || !body.features.length) throw new Error("Invalid/incomplete PortWatch response");
  const rows = new Map();
  for (const { attributes: a } of body.features) {
    if (!a || a.portid !== "chokepoint6") throw new Error("Unexpected chokepoint");
    if (a.n_total === null || a.n_tanker === null) continue;
    if (!Number.isSafeInteger(a.n_total) || !Number.isSafeInteger(a.n_tanker) || a.n_total < 0 || a.n_tanker < 0 || a.n_tanker > a.n_total) throw new Error("Invalid transit counts");
    const date = dateOnly(a.date);
    if (date > iso(Date.now()) || rows.has(date)) throw new Error("Future or duplicate date");
    rows.set(date,{date,total:a.n_total,tanker:a.n_tanker});
  }
  if (!rows.size) throw new Error("No usable PortWatch rows");
  return [...rows.values()].sort((a,b)=>a.date.localeCompare(b.date));
}
async function portwatch(prior) {
  const last = prior?.meta?.portwatchAsOf;
  const start = last ? iso(Math.max(Date.parse(baselineStart),Date.parse(last)-42*day)) : baselineStart;
  const q = new URLSearchParams({ f:"json", where:`portid='chokepoint6' AND date >= DATE '${start}'`, outFields:"date,portid,n_total,n_tanker", orderByFields:"date ASC", resultRecordCount:"1000", returnGeometry:"false" });
  const fresh = normalize(await (await get(`${IMF}?${q}`)).json());
  const latest = fresh.at(-1).date;
  if (last && latest < last) throw new Error("Older PortWatch result");
  // Replace the queried interval, so upstream missing days cannot be mistaken for zero or retained as current observations.
  const daily = [...(prior?.daily || []).filter(r=>r.date<start),...fresh];
  return { meta:{ snapshotAt:new Date().toISOString(),portwatchAsOf:latest,publisher:"International Monetary Fund, PortWatch" }, daily };
}
async function advisories() {
  const $ = load(await (await get(MARAD)).text());
  const table = $("table").filter((_,t)=>/Effective Date/i.test($(t).find("thead").text()) && $(t).find("tbody tr").toArray().some(row=>$(row).find("td").eq(1).text().trim()==="Active")).first();
  if (!table.length) throw new Error("MARAD active table missing");
  const toDate = (s) => {
    const m=s.trim().match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (!m) throw new Error("Invalid advisory date");
    return dateOnly(`${m[3]}-${m[1]}-${m[2]}`);
  };
  const notices=[];
  table.find("tbody tr").each((_, row) => {
    const cells=$(row).find("td"), a=cells.eq(0).find("a").first();
    if (cells.eq(1).text().trim()!=="Active" || !/Strait of Hormuz/i.test(a.text())) return;
    const id=a.text().trim().match(/^\d{4}-\d{3}[A-Z]?/)?.[0];
    const url=new URL(a.attr("href"),MARAD);
    if(!id || url.origin!=="https://www.maritime.dot.gov" || !url.pathname.startsWith("/msci/")) throw new Error("Unknown advisory record");
    notices.push({id,effective:toDate(cells.eq(2).text()),expires:toDate(cells.eq(3).text())});
  });
  return {checkedAt:new Date().toISOString(),notices:notices.sort((a,b)=>b.effective.localeCompare(a.effective))};
}
const previous = JSON.parse(await readFile(output,"utf8"));
const supported = previous.meta?.publisher === "International Monetary Fund, PortWatch";
const [pw, ma]=await Promise.allSettled([portwatch(supported ? previous : null),advisories()]);
if(pw.status==="rejected") console.warn("PortWatch:",pw.reason.message);
if(ma.status==="rejected") console.warn("MARAD:",ma.reason.message);
if(pw.status==="rejected" && (!supported || ma.status==="rejected")) throw new Error("No verified update; keeping prior snapshot");
const next=pw.status==="fulfilled"?pw.value:{meta:previous.meta,daily:previous.daily};
next.advisories=ma.status==="fulfilled"?ma.value:(previous.advisories ?? null);
const tmp=new URL("./hormuz-monitor.json.tmp",output);
await writeFile(tmp,JSON.stringify(next,null,2)+"\n");
await rename(tmp,output);
console.log(`PortWatch data through ${next.meta.portwatchAsOf}; ${next.daily.length} daily observations. MARAD: ${next.advisories?.notices.length ?? "unavailable"} applicable notices.`);

