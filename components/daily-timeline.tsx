"use client";
import { useMemo, useState } from "react";
import { ExternalLink } from "lucide-react";
export type Analysis={sector:string;facts:string;impact:string;outlook:string;watch:string;basis:string;origin:string;confidence?:string};
export type DayItem={date:string;country:string;source:string;url:string;title:string;kind:string;summaryZh?:string;analysis?:Analysis;supportingSources?:{source:string;url:string}[]};
export type Metric={label:string;date:string;value:number|string;unit:string;url:string;status:string};
export type Day={date:string;checkedAt?:string|null;items:DayItem[];observations?:Metric[];metrics?:Metric[];checks?:{label:string;status:string;note:string}[];pending?:number;quarantinedCount?:number};
const countryNames:Record<string,string>={IQ:"伊拉克",JO:"约旦",LB:"黎巴嫩",GLOBAL:"全球/友商"};
const weekdays=["周一","周二","周三","周四","周五","周六","周日"];
function offset(day:string,n:number){const d=new Date(day+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);}
function monday(day:string){const d=new Date(day+"T12:00:00Z");return offset(day,-((d.getUTCDay()+6)%7));}
const translated=(s:string)=>/[\u3400-\u9fff]/.test(s)&&!/[\u0600-\u06ff\ufffd]/.test(s);
const safe=(u:string)=>/^https?:\/\//i.test(u);
function MetricList({rows}:{rows:Metric[]}){return <div className="grid country-grid">{rows.map(m=><div className="card card-pad" key={m.label}><div className="kpi-label">{m.label}</div><div style={{fontSize:20,fontWeight:700}}>{m.value} <small style={{fontSize:11,fontWeight:400}}>{m.unit}</small></div><small>观测 {m.date} · {m.status}</small>{safe(m.url)&&<div><a className="feed-link" href={m.url} target="_blank" rel="noopener noreferrer">来源 ↗</a></div>}</div>)}</div>}
const fields = [["新闻事实","facts"],["对我们的启示","impact"],["趋势预判","outlook"],["跟踪建议","watch"]] as const;
function AnalysisCard({row}:{row:DayItem}){
 const a=row.analysis!;
 return <article style={{border:"1px solid #cfe3ef",borderRadius:12,padding:"16px 18px",marginBottom:14,background:"#fff"}}>
   <div className="feed-meta" style={{display:"flex",flexWrap:"wrap",gap:8}}><span className="chip">{countryNames[row.country]||row.country}</span><span className="chip">{a.sector}</span><span>{a.origin} · 依据：{a.basis}</span></div>
   <h4 style={{fontSize:17,lineHeight:1.5,margin:"10px 0"}}>{row.title}</h4>
   {fields.map(([label,key])=><div key={key} style={{padding:"9px 12px",marginBlock:8,background:key==="facts"?"#f7f9fb":"#edf6f9",borderRadius:8,borderLeft:key==="facts"?"3px solid #94a3b8":"3px solid #238098"}}>
      <div style={{fontWeight:700,fontSize:13,color:"#205a73",marginBottom:4}}>{label}</div><div style={{lineHeight:1.75,fontSize:14}}>{a[key]}</div></div>)}
   <div className="feed-meta" style={{marginTop:10}}>{row.date} · {row.source} · {row.kind} · <a className="feed-link" href={row.url} target="_blank" rel="noopener noreferrer">原始信源 <ExternalLink size={12}/></a></div>
 </article>
}
function Detail({day,previous}:{day:Day;previous?:Day}){
 const rows=day.items.filter(r=>translated(r.title)&&safe(r.url));const analysed=rows.filter(r=>r.analysis); const prior=previous?.items.filter(r=>r.analysis&&translated(r.title)&&safe(r.url))??[];
 return <div className="card card-pad" style={{marginTop:12}}>
 <div className="section-head"><div><h3 className="section-title">{day.date} · 行业洞察与预判</h3><p className="section-sub">新闻事实与研判分开；趋势预判是条件判断，不代表合同、招标或确定结果。</p></div><span className="chip">{analysed.length} 条深度洞察</span></div>
 {analysed.length?analysed.map(r=><AnalysisCard key={r.url} row={r}/>):<p className="section-sub">本日暂无已完成的行业研判，保留原始动态，不用推测填补缺失。</p>}
 {prior.length>0&&<><h3 className="section-title" style={{marginTop:20}}>昨日重点 · {previous?.date}</h3><p className="section-sub">近两日连续观察，以下保持原始发布日期。</p>{prior.slice(0,6).map(r=><AnalysisCard key={r.url} row={r}/>)}</>}
 <div className="section-head" style={{marginTop:16}}><h3 className="section-title">新闻与信息 · 原始素材</h3><span className="chip">{rows.length} 条中文动态</span></div>
 {rows.length?rows.map(r=><article className="feed-item" key={r.url}><div className="feed-meta">{countryNames[r.country]||r.country} · {r.source} · {r.kind}</div><a className="feed-title" href={r.url} target="_blank" rel="noopener noreferrer">{r.title} <ExternalLink size={12}/></a></article>):<p className="section-sub">暂无已核验中文新闻；不代表无新闻。</p>}
 {(day.pending??day.items.length-rows.length)>0&&<p className="section-sub">部分标题等待中文翻译，暂不展示。</p>}</div>
}
function DataDetail({day}:{day:Day}){return <div className="card card-pad" style={{marginTop:12}}><h3 className="section-title">{day.date}</h3><p className="section-sub">{day.checkedAt?("巡检 "+new Intl.DateTimeFormat("zh-CN",{year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false,timeZone:"Asia/Baghdad"}).format(new Date(day.checkedAt))+"（巴格达）"):"暂无本日巡检快照；不代表没有事件。"}</p>
{day.observations?.length?<><h4>当天官方观测值</h4><MetricList rows={day.observations}/></>:<p className="section-sub">暂无该日官方观测值。</p>}
{day.metrics?.length?<details style={{marginBlock:"12px"}}><summary>展开当日采集快照（可能含此前观测日）</summary><MetricList rows={day.metrics}/></details>:null}
{day.checks?.length?<details style={{marginBlock:12}}><summary>信源巡检状态</summary>{day.checks.map(c=><p key={c.label} className="section-sub">{c.label} · {c.status} · {c.note}</p>)}</details>:null}</div>}
export function DailyTimeline({days,anchor,live=false,dataOnly=false,latestDate}:{days:Day[];anchor:string;live?:boolean;dataOnly?:boolean;latestDate?:string}){
 const map=useMemo(()=>new Map(days.map(d=>[d.date,d])),[days]);const [week,setWeek]=useState(monday(anchor));const [chosen,setChosen]=useState(live?anchor:monday(anchor));const dates=Array.from({length:7},(_,i)=>offset(week,i));const day=map.get(chosen)||{date:chosen,items:[]};
 function change(n:number){const w=offset(week,n*7);setWeek(w);setChosen(w);}
 return <section className="card card-pad" style={{marginBlock:14}}><div className="section-head"><div><h2 className="section-title">{dataOnly?(live?"每日数据 · 日历":"本期七天数据"):live?"今日简报 · 每日行业洞察":"本期七天明细"}</h2><p className="section-sub">{dataOnly?"按实际观测日及采集快照展示；未确认数据不当作零。":"新闻按当地发布日期归类；每日分析随信源刷新，原文可回溯。"}</p></div>{live&&<div className="top-actions"><button className="button secondary" onClick={()=>change(-1)}>上一周</button><button className="button secondary" disabled={week>=monday(anchor)} onClick={()=>change(1)}>下一周</button></div>}</div>
 <div className="tabs" style={{flexWrap:"wrap"}}>{dates.map((d,i)=><button key={d} className={"tab "+(chosen===d?"active":"")} onClick={()=>setChosen(d)} aria-pressed={chosen===d}>{weekdays[i]} {d.slice(5)}<br/>{((latestDate&&d>latestDate)||(d>anchor&&live))?"待刷新中":dataOnly?(map.get(d)?.observations?.length||map.get(d)?.metrics?.length?"有数据":"暂无数据"):(map.get(d)?.items.filter(r=>translated(r.title)).length??0)+"条"}</button>)}</div>
 {((latestDate&&chosen>latestDate)||(live&&chosen>anchor))?<p className="section-sub">此日期尚未到来，待刷新中。</p>:dataOnly?<DataDetail day={day}/>:<Detail day={day} previous={live&&chosen===anchor?map.get(offset(chosen,-1)):undefined}/>}</section>
}
