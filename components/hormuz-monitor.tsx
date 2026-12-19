"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, ExternalLink, RefreshCw, Waves } from "lucide-react";
import fallback from "@/data/hormuz-monitor.json";
import { GulfYearChart } from "@/components/gulf-year-chart";

type Daily = { date: string; total: number; tanker: number };
type Week = { key: string; label: string; total: number; tanker: number; days: number; complete: boolean };
type Snapshot = {
  meta: { snapshotAt: string; portwatchAsOf: string };
  daily: Daily[];
  advisories?: { checkedAt: string; notices: {id:string;effective:string;expires:string}[] } | null;
};
type Row = { attributes?: { date?: unknown; portid?: unknown; n_total?: unknown; n_tanker?: unknown } };
const initial: Snapshot = fallback;
const IMF = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query";
const day = 86400000;
const dateLabel = (value: number) => new Date(value).toISOString().slice(0, 10);
const timeLabel = (value: string | null) => value ? new Date(value).toISOString().slice(0,16).replace("T"," ")+" UTC" : "—";
const nf = (value: number | null, digits = 0) => value === null || value === undefined ? "—" : value.toLocaleString("zh-CN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

function weeklyRows(daily: Daily[]) {
  const weeks = new Map<string, Daily[]>();
  daily.filter(row => row.date >= "2026-01-05").forEach(row => {
    const date = new Date(`${row.date}T00:00:00Z`);
    date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
    const key = date.toISOString().slice(0, 10);
    weeks.set(key, [...(weeks.get(key) || []), row]);
  });
  return [...weeks.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([key, rows]): Week => ({
    key, label: key.slice(5).replace("-", "/"), days: rows.length, complete: rows.length === 7,
    total: rows.reduce((sum, row) => sum + row.total, 0) / rows.length,
    tanker: rows.reduce((sum, row) => sum + row.tanker, 0) / rows.length
  }));
}

function TrendChart({ weeks, baseline }: { weeks: Week[]; baseline: number | null }) {
  const width = 960, height = 330, left = 58, right = 25, top = 30, bottom = 52;
  const plotW = width - left - right, plotH = height - top - bottom;
  const peak = Math.max(baseline ?? 0, ...weeks.flatMap(week => [week.total, week.tanker]));
  const max = Math.max(30, Math.ceil(peak * 1.12 / 30) * 30);
  const x = (index: number) => left + (weeks.length === 1 ? plotW / 2 : index * plotW / (weeks.length - 1));
  const y = (value: number) => top + (max - value) * plotH / max;
  const ticks = Array.from({ length: 5 }, (_, index) => max - index * max / 4);
  const skip = Math.max(1, Math.ceil(weeks.length / 10));
  const lines = [
    { key: "total" as const, name: "过境船舶总数", color: "#172b3a" },
    { key: "tanker" as const, name: "其中油轮", color: "#c42b50" }
  ];
  if (!weeks.length) return <div className="macro-empty">暂无周度通行数据</div>;
  return <div className="hormuz-trend-chart">
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="2026 年霍尔木兹海峡周度通行趋势，包含船舶总数与油轮">
      <text x={left} y={16} className="hormuz-chart-unit">次／日</text>
      {ticks.map(tick => <g key={tick}><line x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} className="hormuz-grid"/><text x={left - 10} y={y(tick) + 4} textAnchor="end" className="hormuz-axis">{nf(tick)}</text></g>)}
      {baseline !== null && <><line x1={left} x2={width - right} y1={y(baseline)} y2={y(baseline)} className="hormuz-baseline"/><text x={width - right - 4} y={y(baseline) - 7} textAnchor="end" className="hormuz-baseline-label">基准日均 {nf(baseline, 1)}</text></>}
      {weeks.map((week, index) => {
        const show = index % skip === 0 || index === weeks.length - 1;
        return show ? <text key={week.key} x={x(index)} y={height - 19} textAnchor="middle" className="hormuz-axis">{week.label}</text> : null;
      })}
      {lines.map(line => <g key={line.key}>
        {weeks.slice(0, -1).map((week, index) => {
          const next = weeks[index + 1], partial = !week.complete || !next.complete;
          if (Date.parse(next.key) - Date.parse(week.key) !== 7 * 86400000) return null;
          return <line key={week.key} x1={x(index)} x2={x(index + 1)} y1={y(week[line.key])} y2={y(next[line.key])} stroke={line.color} strokeWidth="2.7" strokeDasharray={partial ? "7 5" : undefined}/>;
        })}
        {weeks.map((week, index) => <circle key={week.key} cx={x(index)} cy={y(week[line.key])} r="4" fill={week.complete ? line.color : "#fff"} stroke={line.color} strokeWidth="2"/>)}
      </g>)}
    </svg>
    <div className="hormuz-trend-legend">{lines.map(line => <span key={line.key}><i style={{ background: line.color }}/>{line.name}</span>)}</div>
  </div>;
}


export function HormuzMonitor({expandedYear=false}:{expandedYear?:boolean}={}) {
  const [daily,setDaily]=useState(initial.daily);
  const [busy,setBusy]=useState(false);
  const [failed,setFailed]=useState(false);
  const [checked,setChecked]=useState<string|null>(null);
  const request=useRef<AbortController|null>(null);
  const refresh=useCallback(async()=>{
    if(request.current) return;
    const controller=new AbortController();
    request.current=controller;
    const timeout=setTimeout(()=>controller.abort(),15000);
    setBusy(true);
    try {
      const start=dateLabel(Date.now()-91*day);
      const params=new URLSearchParams({f:"json",where:`portid='chokepoint6' AND date >= DATE '${start}'`,
        outFields:"date,portid,n_total,n_tanker",orderByFields:"date ASC",resultRecordCount:"110",returnGeometry:"false"});
      const response=await fetch(`${IMF}?${params}`,{signal:controller.signal,cache:"no-store"});
      const body=await response.json();
      if(!response.ok || body.error || body.exceededTransferLimit || !Array.isArray(body.features)) throw Error("IMF source");
      const byDate=new Map<string,Daily>();
      for(const entry of body.features as Row[]){
        const a=entry.attributes;
        if(!a || a.portid!=="chokepoint6") throw Error("Unexpected station");
        if(a.n_total===null || a.n_tanker===null) continue;
        const date=typeof a.date==="number" && Number.isFinite(a.date)?dateLabel(a.date):a.date;
        const total=a.n_total, tanker=a.n_tanker;
        if(typeof date!=="string" || !/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(Date.parse(date)) || dateLabel(Date.parse(date))!==date || date<start || date>dateLabel(Date.now()) || byDate.has(date) ||
           typeof total!=="number" || typeof tanker!=="number" || !Number.isSafeInteger(total) || !Number.isSafeInteger(tanker) || total<0 || tanker<0 || tanker>total) throw Error("Invalid IMF row");
        byDate.set(date,{date,total,tanker});
      }
      const incoming=[...byDate.values()].sort((a,b)=>a.date.localeCompare(b.date));
      const latest=incoming.at(-1)?.date;
      if(!latest || latest<initial.meta.portwatchAsOf) throw Error("Missing or older IMF data");
      setDaily(old=>latest<(old.at(-1)?.date??"")?old:[...old.filter(r=>r.date<start),...incoming]);
      setChecked(new Date().toISOString());
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      clearTimeout(timeout);
      request.current=null;
      setBusy(false);
    }
  },[]);
  useEffect(()=>{
    void refresh();
    const timer=window.setInterval(()=>{if(document.visibilityState==="visible") void refresh();},30*60*1000);
    return ()=>{window.clearInterval(timer);request.current?.abort();};
  },[refresh]);
  const weeks=useMemo(()=>weeklyRows(daily),[daily]);
  const latest=daily.at(-1);
  const seven=daily.slice(-7);
  const complete=seven.length===7 && Date.parse(seven[6].date)-Date.parse(seven[0].date)===6*day;
  const avg=complete?seven.reduce((n,v)=>n+v.total,0)/7:null;
  const ref=daily.filter(v=>v.date>="2025-02-28"&&v.date<="2026-02-27");
  const baseline=ref.length===365?ref.reduce((n,v)=>n+v.total,0)/365:null;
  const age=latest?Math.floor((Date.now()-Date.parse(latest.date))/day):null;
  const advisory=initial.advisories;
  const effective=(advisory?.notices ?? []).filter(n=>n.expires>=dateLabel(Date.now()));
  const advisoryStale=advisory && Date.now()-Date.parse(advisory.checkedAt)>2*day;
  return <div className="hormuz-monitor">
    <div className="hormuz-live-banner">
      <div className="hormuz-live-icon"><Waves size={24}/></div>
      <div className="hormuz-live-copy"><span>IMF PORTWATCH · 日度统计</span><div><strong>{latest?.date??"暂无读数"}</strong><em>{failed?"使用最近有效数据":checked?"已查询官方接口":"站点快照"}</em></div>
        <p>最近 7 个连续数据日，日均 <b>{nf(avg,1)}</b> 次过境；这是 AIS 观测，不代表海峡开闭或通航许可。</p>
        <small>站点快照 {timeLabel(initial.meta.snapshotAt)}{checked?` · 本次查询 ${timeLabel(checked)}`:""}</small>
      </div>
      <button onClick={()=>void refresh()} disabled={busy}><RefreshCw size={15} className={busy?"spinning":""}/>{busy?"查询中…":"刷新通行数据"}</button>
    </div>
    {(failed || (age!==null && age>10)) && <div className="hormuz-warning"><AlertTriangle size={15}/>{failed?"官方接口暂不可用，显示最近有效读数；缺测不记为零。":"最新数据日已超过 10 天，请留意发布延迟。"} </div>}
    {expandedYear?<GulfYearChart daily={daily}/>:<section className="hormuz-panel">
      <div className="hormuz-panel-heading"><div><span>IMF PORTWATCH · WEEKLY TREND</span><h3>霍尔木兹海峡周度通行趋势</h3></div><strong>数据日 {latest?.date??"—"}</strong></div>
      <p className="hormuz-method">一周按周一至周日统计，图中是该周已发布日的平均过境次数。虚线与空心点表示不满 7 天。AIS 信号可能因覆盖、干扰或关闭而漏计；数据会滞后，也可能修订。</p>
      <TrendChart weeks={weeks} baseline={baseline}/>
      <div className="hormuz-baseline-note"><span/>对比基准：2025-02-28 至 2026-02-27 日均 {nf(baseline,1)} 次</div>
      <details className="hormuz-weekly-details"><summary>查看最近 8 周数值</summary><div className="macro-table-wrap"><table className="macro-table"><thead><tr><th>周起始日</th><th>覆盖天数</th><th>船舶总过境（次／日）</th><th>油轮（次／日）</th></tr></thead><tbody>{weeks.slice(-8).reverse().map(week=><tr key={week.key}><td>{week.key}</td><td>{week.days}／7{week.complete?"":"（不完整）"}</td><td>{nf(week.total,1)}</td><td>{nf(week.tanker,1)}</td></tr>)}</tbody></table></div></details>
    </section>}
    <section className="hormuz-panel hormuz-current">
      <div className="hormuz-panel-heading"><div><span>MARITIME ADVISORIES</span><h3>官方航运公告</h3></div><strong>MARAD 核查 {timeLabel(advisory?.checkedAt??null)}</strong></div>
      {advisoryStale&&<p className="hormuz-warning">公告快照超过 48 小时，请以发布方原页为准。</p>}
      {effective.length>0?<div className="hormuz-status-table">{effective.map(n=><div className="hormuz-status-row" key={n.id}><span>MARAD {n.id}<small>发布方列表标为有效；{n.effective} 生效，{n.expires} 到期</small></span></div>)}</div>:<p>未显示已核实的有效公告快照。请查阅发布方原页，不代表无风险。</p>}
      <p className="hormuz-method">公告和通行统计是两种数据。不要用船舶计数推断航行安全或官方管制状态。</p>
    </section>
    <div className="hormuz-sources"><a href="https://portwatch.imf.org/pages/chokepoint6" target="_blank" rel="noreferrer">IMF PortWatch 原始数据<ExternalLink size={11}/></a><a href="https://www.maritime.dot.gov/msci-advisories" target="_blank" rel="noreferrer">美国 MARAD 有效公告<ExternalLink size={11}/></a><a href="https://www.ukmto.org/partner-products/jmic-products" target="_blank" rel="noreferrer">UKMTO／JMIC 周报<ExternalLink size={11}/></a><a href="https://www.eia.gov/international/content/analysis/special_topics/World_Oil_Transit_Chokepoints/" target="_blank" rel="noreferrer">EIA 能源流量基准<ExternalLink size={11}/></a><small>打开页面后每 30 分钟检查 PortWatch。来源：International Monetary Fund, PortWatch；站点按周计算均值。</small></div>
  </div>;
}


