import { readFile, writeFile, mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execFileSync } from "node:child_process";
import { load } from "cheerio";

const path=new URL("../public/data/operator-financials.json",import.meta.url);
const data=JSON.parse(await readFile(path,"utf8"));
const now=new Date().toISOString();
const providers={
  zain:{urls:["https://www.zain.com/en/investor-relations/","https://zain.com/en/disclosures-archive"],hosts:["d30ezutk4plts9.cloudfront.net"],kind:"zain"},
  ooredoo:{urls:[data.sources.ooredoo.url],hosts:["www.ooredoo.com","ooredoo.com"],kind:"ooredoo"},
  orange:{urls:[data.sources.orange.url],hosts:["orange.jo","www.orange.jo"],kind:"orange"},
  beyon:{urls:["https://beyon.com/financial-results/",data.sources.beyon.url],hosts:["beyon.com","www.beyon.com","bahrainbourse.com","www.bahrainbourse.com"],kind:"beyon"},
  asiacell:{urls:[data.sources.asiacell.url],hosts:["www.asiacell.com","asiacell.com"],kind:"asiacell"}
};
const periods={march:1,june:2,september:3,december:4};
function candidate(kind, url) {
  const filename=decodeURIComponent(url.pathname.split("/").at(-1)||"");
  if(!/\.pdf$/i.test(filename))return null;
  let match;
  if(kind==="orange"){
    if(!/Jordan Telecom/i.test(filename)||!/\/financial-statements-reports\//.test(url.pathname))return null;
    match=filename.match(/(?:\bQ([1-4])\b|\b(March|June|September|December)\b)[^\d]*(20\d{2})/i);
    if(match)return {q:Number(match[1])||periods[match[2].toLowerCase()],year:Number(match[3])};
  } else if(kind==="zain"){
    if(!/IR.?deck/i.test(filename))return null;
  } else if(kind==="ooredoo"){
    if(!/presentat|quarterly.*result/i.test(filename))return null;
    match=filename.match(/(?:^|[^a-z0-9])(9M|H1|FY)[-_ ]*(20\d{2})(?:\D|$)/i);
    if(match)return {q:{'9M':3,H1:2,FY:4}[match[1].toUpperCase()],year:Number(match[2])};
  } else if(kind==="asiacell"){
    if(!/\/resources\/pdf\//.test(url.pathname))return null;
  } else if(kind==="beyon"){
    if(!/beyon.*(?:fs|financial)|(?:fs|financial).*beyon/i.test(filename))return null;
  }
  match=filename.match(/(?:^|[^a-z])Q([1-4])[-_ '.]*(20\d{2})/i);
  return match?{q:Number(match[1]),year:Number(match[2])}:null;
}
const reportKey=(year,q)=>year*10+q;
async function network(url,timeout=20000) {
  const response=await fetch(url,{signal:AbortSignal.timeout(timeout)});
  if(!response.ok)throw Error(`HTTP ${response.status}`);
  return response;
}
function findFiles(html,base,p){
  const $=load(html);
  if(/access denied|attention required|just a moment/i.test($("title").text()))throw Error("Official source blocked this request");
  const found=new Map();
  $("a[href]").each((_,a)=>{
    try {
      const url=new URL($(a).attr("href"),base);
      if(url.protocol!=="https:"||!p.hosts.includes(url.hostname))return;
      const c=candidate(p.kind,url);
      if(c&&c.year>=2024&&c.year<=new Date().getUTCFullYear()&&c.q)found.set(url.href,{...c,url:url.href});
    }catch{/* ignore malformed links */}
  });
  return [...found.values()];
}
function filedKey(id){
  const operators=data.operators.filter(a=>a.provider===id||(id==="asiacell"&&a.id==="asiacell"));
  // The locally disclosed Asiacell report and its parent's same-period segment both remain linked separately.
  const q={Q1:1,Q2:2,Q3:3,Q4:4,H1:2,"9M":3,FY:4};
  return Math.max(0,...operators.flatMap(o=>o.rows.map(r=>reportKey(r.year,q[r.period]||0))));
}
// New Orange reports are imported only when the text contains all exact values
// and the period and income-statement headings agree. Image-only or changed
// layouts stay visible as linked documents awaiting review, not estimates.
async function orangeData(newest) {
  if(![1,2,3].includes(newest.q))return [];
  const response=await network(newest.url,30000);
  if(!providers.orange.hosts.includes(new URL(response.url).hostname))throw Error("Unexpected PDF host");
  const raw=new Uint8Array(await response.arrayBuffer());
  if(raw.length>12_000_000 || String.fromCharCode(...raw.slice(0,5))!=="%PDF-")throw Error("Unverified PDF");
  const dir=await mkdtemp(join(tmpdir(),"operator-orange-"));
  try{
    const f=join(dir,"official.pdf"); await writeFile(f,raw);
    const txt=execFileSync("pdftotext",["-layout",f,"-"],{encoding:"utf8",timeout:25000,maxBuffer:3500000});
    const months={1:"March",2:"June",3:"September"};
    const pages=txt.split("\f");
    const matched=pages.filter(x=>/JORDAN TELECOMMUNICATIONS COMPANY/i.test(x)&&/STATEMENT OF PROFIT OR LOSS/i.test(x)&&new RegExp(months[newest.q],"i").test(x)&&/Jordanian Dinars|\bJD\b/.test(x)&&/^\s*Net revenue\s+/im.test(x));
    if(matched.length!==1 || !new RegExp(String(newest.year)).test(matched[0]))return [];
    const page=matched[0], count=newest.q===1?2:4;
    function values(re){
      const all=[...page.matchAll(re)];
      if(all.length!==1)return [];
      return [...all[0][1].matchAll(/\(?\d{1,3}(?:,\d{3})+\)?/g)].map(m=>Number(m[0].replace(/[(),]/g,""))*(m[0].startsWith("(")?-1:1));
    }
    const revenue=values(/^\s*Net revenue\s+([^\r\n]+)$/gim);
    const netIncome=values(/^\s*Profit for the Period\s+([^\r\n]+)$/gim);
    const direct=values(/^\s*Direct operating cost\s+([^\r\n]+)$/gim);
    const gross=values(/^\s*Gross Margin\s+([^\r\n]+)$/gim);
    if([revenue,netIncome,direct,gross].some(v=>v.length!==count)||revenue.some((v,i)=>v<=0||direct[i]>=0||v+direct[i]!==gross[i]||Math.abs(netIncome[i])>=v))return [];
    return Array.from({length:count},(_,i)=>({year:newest.year-(i%2),period:i<2?`Q${newest.q}`:newest.q===2?"H1":"9M",currency:"JOD",url:newest.url,values:{revenue:revenue[i]/1e6,netIncome:netIncome[i]/1e6}}));
  } finally { await rm(dir,{recursive:true,force:true}); }
}
for (const [id,p] of Object.entries(providers)) {
  let list=[];
  for(const url of p.urls){
    try {const r=await network(url);list=findFiles(await r.text(),r.url,p);if(list.length)break;}
    catch(e){console.warn(id,e.message);}
  }
  list.sort((a,b)=>reportKey(b.year,b.q)-reportKey(a.year,a.q));
  const current=data.checks[id]??{};
  let newest=list[0];
  if(newest && reportKey(newest.year,newest.q)<filedKey(id))newest=null;
  // Never replace a reviewed period with a different file at the same period.
  if(newest && reportKey(newest.year,newest.q)>filedKey(id)){
    const next={label:`${newest.year} Q${newest.q} 官方披露`,url:newest.url,year:newest.year,q:newest.q};
    const seen=current.latest;
    if(!seen?.year||reportKey(newest.year,newest.q)>=reportKey(seen.year,seen.q)){
      data.checks[id]={status:"new",checkedAt:now,latest:next};
      if(id==="orange"){
        try {
          const rows=await orangeData(newest);
          if(rows.length){
            const o=data.operators.find(x=>x.id==="orange-jo");
            const ids=new Set(rows.map(r=>r.year+":"+r.period+":"+r.currency));
            o.rows=[...o.rows.filter(r=>!ids.has(r.year+":"+r.period+":"+r.currency)),...rows];
            data.checks[id].status="reviewed";
          }
        }catch(e){console.warn("Orange numeric review required:",e.message);}
      }
    }
  } else {
    data.checks[id]={...current,status:list.length?(current.status==="new"?"new":"reviewed"):"unavailable",checkedAt:now};
  }
  console.log(id,data.checks[id].status,list.length,`latest parsed: ${list[0]?.year??"—"} / Q${list[0]?.q??"—"}`);
}
data.snapshotAt=now;
await writeFile(path,JSON.stringify(data,null,2)+"\n");
