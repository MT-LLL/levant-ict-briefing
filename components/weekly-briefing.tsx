"use client";
import { useEffect, useMemo, useState } from "react";
import { Archive, ExternalLink, CalendarDays, Newspaper } from "lucide-react";
import { DailyTimeline, type Day, type DayItem } from "./daily-timeline";

export type Focus = {issue:string;start:string;end:string;asOf:string;highlights:(DayItem & {focusCategory?:string})[]};
type FrozenEdition=Focus & {days:Day[];generated:string;sourceFile:string};
export type ArchiveEntry={week:string;date:string;file:string;kind:string};
const countries={IQ:"伊拉克",JO:"约旦",LB:"黎巴嫩",GLOBAL:"全球友商"} as const;
type Country=keyof typeof countries;
const markets:Country[]=["IQ","JO","LB"];
const weekdays=["星期一","星期二","星期三","星期四","星期五","星期六","星期日"];
const categories=["运营商","政治","经济","友商","ICT与行业"];
const dateInBaghdad=()=>new Intl.DateTimeFormat("en-CA",{year:"numeric",month:"2-digit",day:"2-digit",timeZone:"Asia/Baghdad"}).format(new Date());
function offset(day:string,n:number){const d=new Date(day+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);}
function monday(day:string){return offset(day,-((new Date(day+"T12:00:00Z").getUTCDay()+6)%7));}
function issue(start:string){const thursday=new Date(offset(start,3)+"T12:00:00Z");const year=thursday.getUTCFullYear();const week=Math.ceil(((thursday.getTime()-Date.UTC(year,0,1,12))/86400000+1)/7);return year+"-W"+String(week).padStart(2,"0");}
const chinese=(s?:string)=>!!s&&/[\u3400-\u9fff]/.test(s)&&!/[\u0600-\u06ff\ufffd]/.test(s);
const safe=(s:string)=>/^https?:\/\//i.test(s);
const visible=(day:Day|undefined)=>day?.items.filter(r=>r.date===day.date&&chinese(r.title)&&safe(r.url))??[];
const sourceName=(r:DayItem)=>r.source||"来源";
const facts=(r:DayItem)=>r.analysis?.basis==="来源正文"&&chinese(r.analysis.facts)?r.analysis.facts:chinese(r.summaryZh)?r.summaryZh:"";
const countryLabel=(c:string)=>countries[c as Country]||c;

function Source({r}:{r:DayItem}){
 return <><a className="wb-link" href={r.url} target="_blank" rel="noopener noreferrer">{sourceName(r)} · 原文 <ExternalLink size={12}/></a>{r.supportingSources?.filter(s=>safe(s.url)).map(s=><a key={s.url} className="wb-link" href={s.url} target="_blank" rel="noopener noreferrer"> · {s.source} <ExternalLink size={12}/></a>)}</>
}
function Highlight({r,rank}:{r:Focus["highlights"][number];rank:number}){
 const a=r.analysis;const summary=facts(r);
 return <article className="wb-focus-card">
 <div className="wb-rank">{String(rank).padStart(2,"0")}</div>
 <div className="wb-focus-body">
 <div className="wb-meta"><span className="wb-tag">{r.focusCategory||a?.sector||"重点"}</span><span>{countryLabel(r.country)}</span><span>{r.date}</span><span>{r.kind}</span></div>
 <h3>{r.title}</h3>
 {summary?<p className="wb-facts"><b>新闻要点</b> {summary}</p>:<p className="wb-empty-inline">目前仅有已译标题，来源正文待补充，不扩写未核实细节。</p>}
 {a&&<div className="wb-analysis"><div><b>行业影响</b><p>{a.impact}</p></div><div><b>趋势预判</b><p>{a.outlook}</p></div><details><summary>后续跟踪与研判依据</summary><p>{a.watch}</p><small>{a.origin} · 依据：{a.basis}</small></details></div>}
 <div className="wb-meta wb-source-line"><Source r={r}/></div>
 </div></article>
}
function Original({r}:{r:DayItem}){
 const summary=facts(r);
 return <article className="wb-original"><div className="wb-meta"><span>{r.kind}</span><span>{r.date}</span><span>{countryLabel(r.country)}</span></div>
 <h3>{r.title}</h3>{summary?<p>{summary}</p>:<p className="wb-empty-inline">来源正文尚未完成中文整理，点击原文查看。</p>}<Source r={r}/></article>
}
export function WeeklyBriefing({days,updatedAt,focus,archive}:{days:Day[];updatedAt:string;focus?:Focus;archive:ArchiveEntry[]}){
 const serverDay=updatedAt.slice(0,10);
 const [today,setToday]=useState(serverDay);
 const [selected,setSelected]=useState(serverDay);
 const [country,setCountry]=useState<Country>("IQ");
 const [historyOpen,setHistoryOpen]=useState(false);
 const [edition,setEdition]=useState<FrozenEdition|null>(null);
 const [archiveError,setArchiveError]=useState("");
 const [loading,setLoading]=useState(false);
 const activeDays=edition?.days||days;
 const map=useMemo(()=>new Map(activeDays.map(d=>[d.date,d])),[activeDays]);
 useEffect(()=>{
   const now=dateInBaghdad();setToday(now);
   if(edition){setSelected(edition.start);setCountry("IQ");return;}
   const start=monday(now);
   const latest=days.filter(d=>d.date>=start&&d.date<=now&&visible(d).length).map(d=>d.date).sort().at(-1);
   setSelected(latest||now);
   const rows=visible(map.get(latest||now));setCountry(markets.find(c=>rows.some(r=>r.country===c))||"IQ");
   const timer=setInterval(()=>setToday(dateInBaghdad()),60000);return ()=>clearInterval(timer);
 },[days,map,edition]);
 const cutoff=edition?.end||today;
 const start=edition?.start||monday(today),end=edition?.end||offset(start,6);
 const dates=Array.from({length:7},(_,i)=>offset(start,i));
 const chosen=selected>=start&&selected<=end?selected:cutoff;
 const weekDays=activeDays.filter(d=>d.date>=start&&d.date<=cutoff);
 const weekRows=weekDays.flatMap(visible);
 const allowed=new Set(weekRows.map(r=>r.url+"\n"+r.date));
 const activeFocus=edition||focus;
 const highlights=activeFocus?.start===start?activeFocus.highlights.filter(r=>allowed.has(r.url+"\n"+r.date)).slice(0,15):[];
 const day=map.get(chosen);const future=chosen>cutoff;const rows=future?[]:visible(day);
 const shown=rows.filter(r=>r.country===country);
 const sources=Array.from(new Map(weekRows.map(r=>[r.url,r])).values()).reduce<Record<string,DayItem[]>>((acc,r)=>{const name=sourceName(r);(acc[name]??=[]).push(r);return acc;},Object.create(null));
 function pick(d:string){
   setSelected(d);
   if(d<=cutoff){const materials=visible(map.get(d));setCountry(markets.find(c=>materials.some(r=>r.country===c))||(materials.some(r=>r.country==="GLOBAL")?"GLOBAL":"IQ"));}else setCountry("IQ");
 }
 async function openEdition(a:ArchiveEntry){
   if(loading)return;
   setLoading(true);setArchiveError("");
   try {
     if(!/^\d{4}-W\d{2}$/.test(a.week))throw new Error("invalid");
     const res=await fetch("../archive/"+a.week+".json",{cache:"force-cache"});
     if(!res.ok)throw new Error("missing");
     const record:FrozenEdition=await res.json();
     if(record.issue!==a.week||record.days.length!==7||record.days.some((d,i)=>d.date!==offset(record.start,i))||record.end!==offset(record.start,6))throw new Error("edition mismatch");
     setEdition(record);setSelected(record.start);setHistoryOpen(false);
   } catch {setArchiveError("历史期快照未能读取，可直接打开原版周报。");}
   finally {setLoading(false);}
 }
 return <div className="weekly-briefing">
 <div className="hero wb-hero"><div><div className="eyebrow">WEEKLY INTELLIGENCE · {edition?.issue||issue(start)} · {edition?"历史定稿":"本周滚动"}</div><h1>ICT 周报与每日动态</h1><p>{start} 至 {end}（巴格达时间） · {edition?"已发布的历史快照，内容固定":"每日更新，周一 09:00 定稿发送"}</p></div>
 <div className="wb-history">{edition&&<button className="button" onClick={()=>{setEdition(null);setArchiveError("");}}>返回本周</button>} <button className="button secondary" aria-expanded={historyOpen} onClick={()=>setHistoryOpen(!historyOpen)}><Archive size={16}/> 历史期周报 <span aria-hidden="true">{historyOpen?"▴":"▾"}</span></button>
 {historyOpen&&<div className="wb-history-menu"><strong>选择已发布期次</strong>{archive.map(a=>/^\d{4}-W\d{2}$/.test(a.week)?<div className="wb-history-row" key={a.file}><button disabled={loading} onClick={()=>openEdition(a)}>{a.week} · {a.kind}<small>{a.date}</small></button><a href={"../archive/"+a.file} aria-label={"打开"+a.week+"原版"}><ExternalLink size={13}/></a></div>:<a key={a.file} href={"../archive/"+a.file}><span>{a.week} · {a.kind}</span><small>{a.date} <ExternalLink size={11}/></small></a>)}
 {loading&&<small>正在读取历史期…</small>}{archiveError&&<small role="alert">{archiveError}</small>}</div>}</div></div>
 <section className="card card-pad wb-section">
 <div className="wb-section-head"><div><span className="wb-kicker">01 / WEEKLY FOCUS</span><h2>{edition?"本期核心情报":"本周核心情报"}</h2><p>{edition?"历史周报定稿时保存的精选内容，和本周数据完全隔离。":"综合本周新闻及重要社媒，按行业影响、政策与经济重要性、信源证据择优排列。目标 10–15 条，不为凑数填充。"}</p></div><span className="chip">{edition?"发布日期 "+edition.generated:"数据刷新 "+updatedAt.slice(0,10)+" "+updatedAt.slice(11,16)+"（巴格达）"}</span></div>
 <div className="wb-stats"><div><small>{edition?"本期中文素材":"本周中文素材"}</small><strong>{weekRows.length}</strong></div><div><small>精选核心动态</small><strong>{highlights.length}</strong></div>{!edition&&categories.slice(0,4).map(c=><div key={c}><small>{c}</small><strong>{highlights.filter(r=>r.focusCategory===c).length}</strong></div>)}</div>
 {highlights.length?<div className="wb-focus-list">{highlights.map((r,i)=><Highlight key={r.url} r={r} rank={i+1}/>)}</div>:<div className="wb-empty">本周核心情报待刷新，尚未生成本周精选。</div>}
 <p className="wb-note">新闻事实和条件性研判独立呈现；市场趋势不是已确认的采购、授标或收益承诺。</p>
 </section>
 <section className="card card-pad wb-section" id="weekly-daily">
 <div className="wb-section-head"><div><span className="wb-kicker">02 / DAILY EVIDENCE</span><h2>每日新闻原始素材</h2><p>点击日期，再按国家阅读已核验日期、已中文化且去重的素材；不将RSS发现日期视为原文日期。全球友商单独列示。</p></div><CalendarDays size={25}/></div>
 <div className="wb-calendar" aria-label="本周七天">
 {dates.map((d,i)=><button key={d} className={chosen===d?"active":""} onClick={()=>pick(d)} aria-pressed={chosen===d}><small>{weekdays[i]}{!edition&&d===today?" · 今天":""}</small><strong>{d.slice(5)}</strong><span>{d>cutoff?"待刷新中":visible(map.get(d)).length?visible(map.get(d)).length+" 条":map.get(d)?.checkedAt?"暂无素材":"待刷新中"}</span></button>)}
 </div>
 {future?<div className="wb-empty"><CalendarDays size={28}/><strong>{chosen} · 待刷新中</strong><p>日期尚未到来，暂不展示新闻。</p></div>:<>
 <div className="wb-country" aria-label="国家筛选">
 {[...markets,...(rows.some(r=>r.country==="GLOBAL")?["GLOBAL" as const]:[])].map(c=><button key={c} onClick={()=>setCountry(c)} className={country===c?"active":""} aria-pressed={country===c}>{countries[c]} <span>{rows.filter(r=>r.country===c).length}</span></button>)}
 </div>
 <div className="wb-daily-head"><h3>{chosen} · {countries[country]}</h3><span>{shown.length} 条</span></div>
 {shown.length?shown.map(r=><Original key={r.url} r={r}/>):<div className="wb-empty"><Newspaper size={25}/><strong>{rows.length||day?.checkedAt?"暂无已中文化素材":"待刷新中"}</strong><p>未采集到完整素材不代表当天没有新闻。</p></div>}
 {!marketComplete(day)&&<p className="wb-note">部分原文待翻译；中文化完成后随刷新自动补充。</p>}
 {!!day?.quarantinedCount&&<p className="wb-note">{day.quarantinedCount} 条候选素材暂不收录（原始日期、归属或事件状态未核验等）；不代表当天没有新闻。</p>}
 </>}
 </section>
 <details className="card card-pad wb-section"><summary className="wb-appendix">日度数据附录 · 官方汇率、油气价格与巡检（点击展开）</summary><DailyTimeline key={start} days={weekDays} anchor={start} latestDate={cutoff} dataOnly/></details>
 <section className="card card-pad wb-section"><div className="wb-section-head"><div><span className="wb-kicker">03 / SOURCES</span><h2>{edition?"本期情报出处":"本周情报出处"}</h2><p>仅列当前期已展示素材的原始发布入口，按来源汇总。每条新闻也可单独打开原文。</p></div><span className="chip">{Object.keys(sources).length} 个信源</span></div>
 <div className="wb-sources">{Object.entries(sources).map(([name,list])=><details key={name}><summary>{name} <span>{list.length} 条</span></summary>{list.map(r=><a key={r.url} href={r.url} target="_blank" rel="noopener noreferrer">{r.date.slice(5)} · {r.title} <ExternalLink size={12}/></a>)}</details>)}</div>
 </section>
 </div>
}
function marketComplete(day:Day|undefined){return !day||!(day.pending||day.items.some(r=>!chinese(r.title)))}
