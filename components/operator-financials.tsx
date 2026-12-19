"use client";

import { useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";
import initial from "@/public/data/operator-financials.json";

type Metric = "revenue" | "ebitda" | "netIncome" | "customers" | "capex" | "segmentProfit";
type Values = Partial<Record<Metric, number>>;
type Row = { year:number;period:string;currency:string;url:string;values:Values };
type Operator = {id:string;op:string;country:string;provider:string;scope:string;rows:Row[];extras:{label:string;url:string}[]};
type Source = {label:string;url:string};
type Check = {status:string;checkedAt:string;latest?:{label:string;url:string} | null};
type Payload = {schema:number;reviewedAt:string;snapshotAt:string;sources:Record<string,Source>;checks:Record<string,Check>;operators:Operator[]};
const fallback:Payload=initial;
const countries={IRQ:"伊拉克",JOR:"约旦",LBN:"黎巴嫩"} as const;
const periods:Record<string,string>={Q1:"Q1 单季",Q2:"Q2 单季",Q3:"Q3 单季",Q4:"Q4 单季",H1:"H1 上半年累计","9M":"9M 前三季度累计",FY:"全年实际"};
const metrics:Record<Metric,string>={revenue:"收入",ebitda:"EBITDA",netIncome:"净利润",customers:"期末客户数",capex:"资本开支",segmentProfit:"地理分部利润"};
const money=(n:number)=>n.toLocaleString("zh-CN",{maximumFractionDigits:3});
const linkOK=(url:string)=>/^https:\/\//.test(url);
function FileLink({url,label}:{url:string;label:string}){
  return linkOK(url)?<a href={url} target="_blank" rel="noopener noreferrer">{label} <ExternalLink size={12} style={{display:"inline"}}/></a>:null;
}
function Bars({metric,years,map,currency}:{metric:Metric;years:number[];map:Map<number,Row>;currency:string}){
  const values=years.map(y=>map.get(y)?.values[metric]);
  const vals=values.filter((v):v is number=>typeof v==="number"&&Number.isFinite(v));
  if(!vals.length)return null;
  const lo=Math.min(0,...vals),hi=Math.max(0,...vals),range=hi-lo||1;
  const unit=metric==="customers"?"百万户":`百万 ${currency}`;
  const zero=94-68*(0-lo)/range;
  return <figure className="operator-figure" aria-label={`${metrics[metric]}，单位 ${unit}`}>
    <figcaption><b>{metrics[metric]}</b><small>{unit}</small></figcaption>
    <svg role="img" aria-label={years.map((y,i)=>`${y}：${values[i]??"无可比数据"}`).join("；")} viewBox="0 0 270 120">
      <line x1="10" x2="260" y1={zero} y2={zero} stroke="#a5b5bf"/>
      {values.map((v,i)=>{
        const x=49+i*86;
        if(v===undefined)return <g key={years[i]}><text x={x} y={zero-8} textAnchor="middle" fill="#64748b" fontSize="11">—</text><text x={x} y="111" textAnchor="middle" fontSize="11" fill="#475569">{years[i]}</text></g>;
        const point=94-68*(v-lo)/range;
        return <g key={years[i]}><rect x={x-23} y={Math.min(point,zero)} width="46" height={v===0?1:Math.max(1,Math.abs(zero-point))} rx="3" fill={i===2?"#1964a2":"#75a8cb"}><title>{years[i]}: {money(v)} {unit}</title></rect><text x={x} y={Math.max(13,Math.min(point,zero)-5)} textAnchor="middle" fontSize="10" fill="#172b3a">{money(v)}</text><text x={x} y="111" textAnchor="middle" fontSize="11" fill="#475569">{years[i]}</text></g>;
      })}
    </svg>
  </figure>;
}
function Detail({item,source,check}:{item:Operator;source:Source;check?:Check}){
  const latest=[...item.rows].sort((a,b)=>b.year-a.year||({FY:4,"9M":3,H1:2}[b.period as "FY"|"9M"|"H1"]??0)-({FY:4,"9M":3,H1:2}[a.period as "FY"|"9M"|"H1"]??0))[0];
  const groups=[...new Set(item.rows.map(r=>r.period+":"+r.currency))];
  const [chosen,setChosen]=useState(latest?latest.period+":"+latest.currency:"");
  const [period,currency]=(groups.includes(chosen)?chosen:groups[0]||"9M:").split(":");
  const chartRows=item.rows.filter(r=>r.period===period&&r.currency===currency);
  const end=Math.max(latest?.year??new Date().getUTCFullYear(),...chartRows.map(r=>r.year));
  const years=[end-2,end-1,end];
  const byYear=new Map(chartRows.map(r=>[r.year,r]));
  return <div className="operator-detail">
    <p>{item.scope}</p>
    {check?.status==="unavailable"&&<p className="operator-missing">官方目录暂未连通；以下保留上次可核验的原始文件。</p>}
    {check?.latest&&<p className="operator-source"><b>官网找到的文件：</b><FileLink {...check.latest}/> <small>{check.status==="new"?"新文件待核验，未改动下表数值。":"财务数字按下表已核验的报告期展示。"}</small></p>}
    {item.rows.length?<>
      <label className="operator-period">对比口径 <select value={period+":"+currency} onChange={e=>setChosen(e.currentTarget.value)}>{groups.map(g=>{const [p,c]=g.split(":");return <option key={g} value={g}>{periods[p]??p} · {c}</option>})}</select></label>
      <div className="operator-charts">{(Object.keys(metrics) as Metric[]).map(key=><Bars key={key} metric={key} years={years} map={byYear} currency={currency}/>)}</div>
      <div className="macro-table-wrap"><table className="macro-table"><thead><tr><th>期间</th><th>收入</th><th>EBITDA</th><th>净利润</th><th>原始披露</th></tr></thead><tbody>{[...item.rows].sort((a,b)=>b.year-a.year||b.period.localeCompare(a.period)).map(r=><tr key={r.year+r.period+r.currency}><td>{r.year} {periods[r.period]??r.period}</td>{(["revenue","ebitda","netIncome"] as const).map(m=><td key={m}>{r.values[m]===undefined?"—":`${money(r.values[m])} 百万 ${r.currency}`}</td>)}<td><FileLink url={r.url} label="查看原始报告"/></td></tr>)}</tbody></table></div>
    </>:<p className="operator-missing">暂无可比公开财务，不画零值柱；下方是官方入口，不是财报。</p>}
    <div className="operator-source">{item.extras.map(e=><FileLink key={e.url} {...e}/>)}<FileLink url={source.url} label={source.label+" · 官方入口"}/></div>
  </div>;
}
export function OperatorFinancials({country="ALL"}:{country?:string}){
  const [data,setData]=useState(fallback);
  const [open,setOpen]=useState<string|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  async function refresh(){
    if(busy)return;
    setBusy(true);setMessage("");
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),12000);
    try {
      const url=new URL("../data/operator-financials.json",window.location.href);
      url.searchParams.set("t",String(Date.now()));
      const resp=await fetch(url,{cache:"no-store",signal:controller.signal});
      if(!resp.ok)throw Error("snapshot");
      const result:Payload=await resp.json();
      if(result.schema!==1 || !Array.isArray(result.operators) || result.operators.length!==fallback.operators.length ||
         !result.sources || !result.checks || !Number.isFinite(Date.parse(result.snapshotAt)) || result.snapshotAt<data.snapshotAt)throw Error("invalid snapshot");
      setData(result);
      setMessage(result.snapshotAt===data.snapshotAt?"已读取最新发布版本，暂无更新。":"已载入最新公开披露与核验数据。");
    }catch{setMessage("刷新暂不可用，保留当前已核验的报告。");}
    finally{clearTimeout(timer);setBusy(false);}
  }
  return <section className="operator-finance">
    <div className="operator-toolbar"><div><h3>运营商财报与三年对比</h3><p>财报快照：{data.snapshotAt.slice(0,16).replace("T"," ")} UTC。点击运营商查看。</p></div><button type="button" className="button" disabled={busy} onClick={()=>void refresh()}><RefreshCw size={15}/>{busy?"刷新中…":"刷新财报数据"}</button></div>
    <p className="operator-method">后台定期查官方披露；刷新按钮读取网站最新已发布版本。新文件可先显示原文，数字未通过口径校验前不入图。不同计量币种、单季和累计期不混算；空白不是零。</p>
    <p role="status" className="operator-status">{message}</p>
    {Object.entries(countries).filter(([code])=>country==="ALL"||country===code).map(([code,name])=><section className="operator-group" key={code}>
      <h4>{name}</h4>
      {data.operators.filter(o=>o.country===code).map(item=>{
        const source=data.sources[item.provider];
        const status=data.checks[item.provider];
        const isOpen=open===item.id;
        return <article className="operator-record" key={item.id}>
          <button type="button" className="operator-row" aria-expanded={isOpen} onClick={()=>setOpen(isOpen?null:item.id)}><b>{item.op}</b><span>{item.rows.length?"查看财报和图表":"暂无可比公开财报"} {isOpen?"▾":"›"}</span></button>
          {isOpen&&source&&<Detail item={item} source={source} check={status}/>}
        </article>;
      })}
    </section>)}
  </section>;
}

