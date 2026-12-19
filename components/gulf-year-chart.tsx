"use client";

import { useMemo, useState } from "react";
import { ArrowLeft, ArrowRight, Minus, Plus } from "lucide-react";

export type TransitDay = {date:string;total:number;tanker:number};
type Week = {start:string;end:string;days:number;expected:number;total:number|null;tanker:number|null};
const d=86400000;
const date=(ms:number)=>new Date(ms).toISOString().slice(0,10);
const fmt=(v:number|null)=>v===null?"—":v.toLocaleString("zh-CN");
const utc=(s:string)=>Date.parse(s+"T00:00:00Z");
function weeksFor(daily:TransitDay[],year:number){
  const a=utc(`${year}-01-01`),b=utc(`${year}-12-31`);
  const first=a-((new Date(a).getUTCDay()+6)%7)*d;
  const lookup=new Map(daily.map(r=>[r.date,r]));
  const weeks:Week[]=[];
  for(let x=first;x<=b;x+=7*d){
    const start=Math.max(a,x),end=Math.min(b,x+6*d);
    let days=0,total=0,tanker=0;
    for(let n=start;n<=end;n+=d){const r=lookup.get(date(n));if(r){days++;total+=r.total;tanker+=r.tanker;}}
    weeks.push({start:date(start),end:date(end),days,expected:(end-start)/d+1,total:days?total:null,tanker:days?tanker:null});
  }
  return weeks;
}
export function GulfYearChart({daily}:{daily:TransitDay[]}){
  const latest=daily.at(-1)?.date||"";
  const lastYear=Number(latest.slice(0,4))||new Date().getUTCFullYear();
  const [chosenYear,setChosenYear]=useState<number|null>(null);
  const year=chosenYear??lastYear;
  const years=[...new Set(daily.map(r=>Number(r.date.slice(0,4))))].sort((a,b)=>b-a);
  const weeks=useMemo(()=>weeksFor(daily,year),[daily,year]);
  const [zoom,setZoom]=useState(0);
  const [offset,setOffset]=useState(0);
  const [picked,setPicked]=useState<number|null>(null);
  const [hover,setHover]=useState<number|null>(null);
  const [metric,setMetric]=useState<"sum"|"avg">("sum");
  const ranges=[0,26,13,8,4,1];
  const count=zoom?ranges[zoom]:weeks.length;
  const start=Math.max(0,Math.min(offset,weeks.length-count));
  const visible=weeks.slice(start,start+count);
  const lastObserved=weeks.reduce((last,w,i)=>w.days?i:last,0);
  const selected=Math.max(0,Math.min(weeks.length-1,hover??picked??lastObserved));
  const selectedWeek=weeks[selected];
  const changeZoom=(next:number,focus=selected)=>{
    const z=Math.max(0,Math.min(ranges.length-1,next));
    const size=ranges[z]||weeks.length;
    setZoom(z);setPicked(focus);setHover(null);setOffset(Math.min(weeks.length-size,Math.max(0,focus-Math.floor(size/2))));
  };
  const focusWeek=(i:number,zoomWeek=false)=>{
    const n=Math.max(0,Math.min(weeks.length-1,i));
    setHover(null);setPicked(n);
    if(zoomWeek){changeZoom(5,n);return;}
    if(n<start||n>=start+count)setOffset(Math.min(weeks.length-count,Math.max(0,n-Math.floor(count/2))));
  };
  const value=(w:Week,key:"total"|"tanker")=>w[key]===null?null:metric==="avg"?(w[key] as number)/w.days:w[key];
  const highest=Math.max(1,...visible.map(w=>value(w,"total")??0));
  const step=10**Math.floor(Math.log10(highest/3));
  const top=Math.max(4,Math.ceil(highest/(4*step))*4*step);
  const left=62,right=955,yo=224,yp=26;
  const x=(i:number)=>visible.length===1?(left+right)/2:left+(right-left)*i/(visible.length-1);
  const y=(v:number)=>yo-(yo-yp)*v/top;
  const rowMap=new Map(daily.map(r=>[r.date,r]));
  const series=[{key:"total" as const,color:"#1d5b84",name:"商船总过境"},{key:"tanker" as const,color:"#be3652",name:"其中油轮"}];
  if(!latest)return <div className="macro-empty">暂无已发布的通行数据。</div>;
  return <section className="hormuz-panel gulf-year">
    <div className="hormuz-panel-heading"><div><span>IMF PORTWATCH · ANNUAL TRAFFIC</span><h3>霍尔木兹海峡全年通行</h3></div><strong>最新数据日 {latest}</strong></div>
    <div className="gulf-controls">
      <label>年份 <select value={year} onChange={e=>{setChosenYear(Number(e.target.value));setPicked(null);setHover(null);setOffset(0);setZoom(0);}}>{years.map(y=><option key={y}>{y}</option>)}</select></label>
      <label>指标 <select value={metric} onChange={e=>setMetric(e.target.value==="avg"?"avg":"sum")}><option value="sum">每周过境次数</option><option value="avg">已发布日的日均过境</option></select></label>
      <button type="button" aria-label="放大通行图" disabled={zoom===5} onClick={()=>changeZoom(zoom+1)}><Plus size={15}/>放大</button>
      <button type="button" aria-label="缩小通行图" disabled={!zoom} onClick={()=>changeZoom(zoom-1)}><Minus size={15}/>缩小</button>
      <button type="button" onClick={()=>changeZoom(0)}>全年</button>
    </div>
    {zoom>0&&<div className="gulf-controls"><button type="button" aria-label="向前移动窗口" disabled={!start} onClick={()=>{setHover(null);setOffset(start-1);}}><ArrowLeft size={15}/></button><label className="gulf-range">滑动查看日期 <input type="range" min={0} max={Math.max(0,weeks.length-count)} value={start} onChange={e=>{setHover(null);setOffset(Number(e.target.value));}}/></label><button type="button" aria-label="向后移动窗口" disabled={start+count>=weeks.length} onClick={()=>{setHover(null);setOffset(start+1);}}><ArrowRight size={15}/></button><span>{visible[0]?.start} 至 {visible.at(-1)?.end}</span></div>}
    <svg viewBox="0 0 980 262" className="gulf-chart" role="img" aria-label={`${year} 年霍尔木兹海峡通行折线图`}
      onPointerLeave={()=>setHover(null)} onPointerMove={ev=>{
        if(ev.pointerType==="touch")return;
        const p=ev.currentTarget.getBoundingClientRect(), a=(ev.clientX-p.left)*980/p.width;
        const i=Math.round((a-left)/(right-left)*(visible.length-1));
        setHover(start+Math.max(0,Math.min(visible.length-1,i)));
      }} onClick={ev=>{
        const p=ev.currentTarget.getBoundingClientRect(), a=(ev.clientX-p.left)*980/p.width;
        focusWeek(start+Math.round(Math.max(0,Math.min(1,(a-left)/(right-left)))*(visible.length-1)));
      }}>
      <text x={left} y={16} className="hormuz-axis">{metric==="sum"?"次／周":"次／日"}</text>
      {Array.from({length:5},(_,i)=>top*i/4).map(v=><g key={v}><line x1={left} x2={right} y1={y(v)} y2={y(v)} className="hormuz-grid"/><text x={left-9} y={y(v)+4} textAnchor="end" className="hormuz-axis">{fmt(v)}</text></g>)}
      {selected>=start&&selected<start+visible.length&&<line x1={x(selected-start)} x2={x(selected-start)} y1={yp} y2={yo} stroke="#71869a" strokeDasharray="4 4"/>}
      {visible.map((w,i)=>(i%Math.max(1,Math.ceil(visible.length/9))===0||i===visible.length-1)&&<text key={w.start} x={x(i)} y={249} textAnchor="middle" className="hormuz-axis">{w.start.slice(5)}</text>)}
      {series.map(s=><g key={s.key}>{visible.slice(0,-1).map((w,i)=>{
        const n=visible[i+1],a=value(w,s.key),b=value(n,s.key);
        if(a===null||b===null)return null;
        return <line key={w.start} x1={x(i)} x2={x(i+1)} y1={y(a)} y2={y(b)} stroke={s.color} strokeWidth={2.8} strokeDasharray={w.days<7||n.days<7?"6 4":undefined}/>;
      })}{visible.map((w,i)=>{const v=value(w,s.key);return v===null?null:<circle key={w.start} cx={x(i)} cy={y(v)} r={start+i===selected?5:visible.length>25?2.5:4} fill={w.days<7?"white":s.color} stroke={s.color} strokeWidth={1.6}/>;})}</g>)}
    </svg>
    <div className="hormuz-trend-legend">{series.map(s=><span key={s.key}><i style={{background:s.color}}/>{s.name}</span>)}</div>
    <div className="gulf-controls">
      <label>精确查一周 <select value={selected} onChange={e=>focusWeek(Number(e.target.value),true)}>{weeks.map((w,i)=><option key={w.start} value={i}>{w.start} 至 {w.end}{w.days===0?"（未有数据）":""}</option>)}</select></label>
      <button type="button" aria-label="上一周" disabled={selected===0} onClick={()=>focusWeek(selected-1)}><ArrowLeft size={15}/>上一周</button>
      <button type="button" aria-label="下一周" disabled={selected===weeks.length-1} onClick={()=>focusWeek(selected+1)}>下一周<ArrowRight size={15}/></button>
    </div>
    {selectedWeek&&<div className="gulf-week"><strong>{selectedWeek.start} 至 {selectedWeek.end}</strong><div><span>已发布 {selectedWeek.days}／{selectedWeek.expected} 天</span><span>合计 {fmt(selectedWeek.total)} 次</span><span>油轮 {fmt(selectedWeek.tanker)} 次</span></div>
      <details><summary>查看该周逐日明细</summary><div className="macro-table-wrap"><table className="macro-table"><thead><tr><th>日期（UTC）</th><th>商船过境</th><th>油轮过境</th></tr></thead><tbody>{Array.from({length:selectedWeek.expected},(_,i)=>date(utc(selectedWeek.start)+i*d)).map(s=><tr key={s}><td>{s}</td><td>{fmt(rowMap.get(s)?.total??null)}</td><td>{fmt(rowMap.get(s)?.tanker??null)}</td></tr>)}</tbody></table></div></details>
    </div>}
    <p className="hormuz-method">仅统计霍尔木兹海峡通道的 AIS 过境观测，不代表整个波斯湾或通航许可。周按周一至周日（UTC），跨年周仅计本年天数。空心点和虚线表示不足七天；缺测不填零，周合计只计已发布日。</p>
  </section>;
}

