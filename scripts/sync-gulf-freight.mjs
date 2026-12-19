import { readFile, writeFile } from "node:fs/promises";
import { load } from "cheerio";
const output = new URL("../public/data/gulf-freight-releases.json", import.meta.url);
const old=JSON.parse(await readFile(output,"utf8"));
const yyyyMmDd=()=>new Date().toISOString().slice(0,10);
const checked=new Date().toISOString();
async function html(url) {
  const response=await fetch(url,{signal:AbortSignal.timeout(18000)});
  if(!response.ok)throw Error(`HTTP ${response.status}`);
  return load(await response.text());
}
// This job stores publisher links and release metadata only, never licensed rates or report text.
async function sse() {
  const $=await html("https://www.sse.net.cn/index/singleIndex?indexType=scfi");
  const reported=$("th,td").map((_,el)=>$(el).text().trim().match(/^本期\s*(\d{4}-\d{2}-\d{2})$/)?.[1]).get()
    .filter(d=>d<=yyyyMmDd()).sort().at(-1);
  if(!reported||!/SHANGHAI CONTAINERIZED FREIGHT INDEX|上海出口集装箱运价指数/i.test($("body").text()))throw Error("Official release date missing");
  return {period:reported,url:"https://www.sse.net.cn/index/singleIndex?indexType=scfi"};
}
async function baltic() {
  const index="https://www.balticexchange.com/en/data-services/WeeklyRoundup.html";
  const $=await html(index),found=[];
  $("a[href]").each((_,el)=>{
    try {
      const link=new URL($(el).attr("href"),index);
      const m=link.pathname.match(/^\/en\/data-services\/WeeklyRoundup\/tanker\/news\/(20\d{2})\/tanker-report-week-(\d{1,2})\.html$/i);
      if(!m||link.origin!=="https://www.balticexchange.com"||Number(m[1])>new Date().getUTCFullYear()||Number(m[2])<1||Number(m[2])>53)return;
      found.push({period:m[1]+"-W"+m[2].padStart(2,"0"),url:link.origin+link.pathname});
    }catch{/* ignore malformed links */}
  });
  if(!found.length) throw Error("Weekly report links not found");
  return found.sort((a,b)=>b.period.localeCompare(a.period))[0];
}
const reports=await Promise.allSettled([sse(),baltic()]);
const sources=old.sources.map((prev,i)=>{
  const next=reports[i];
  if(next.status!=="fulfilled"||next.value.period<prev.period){
    console.warn(prev.id, next.status==="rejected"?next.reason.message:"older publication");
    return {...prev,status:"unavailable"};
  }
  console.log(prev.id,next.value.period);
  return {...prev,...next.value,status:"verified"};
});
const data={schema:1,snapshotAt:checked,sources};
await writeFile(output,JSON.stringify(data,null,2)+"\n");

