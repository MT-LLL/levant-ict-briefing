"use client";

import { useId,useState } from "react";
import { Minus,Plus } from "lucide-react";

type LineSeries={name:string;color:string;values:(number|null)[];dashedFrom?:string;estimateAt?:string};
const valid=(n:number|null|undefined):n is number=>typeof n==="number"&&Number.isFinite(n);
export function MacroLineChart({labels,series,unit="",forecastFrom,calendar=false,precision=4}:{labels:string[];series:LineSeries[];unit?:string;forecastFrom?:string;calendar?:boolean;precision?:number}){
  const id=useId().replace(/:/g,"");
  const [windowSize,setWindow]=useState<number|null>(null);
  const [offset,setOffset]=useState(0);
  const [locked,setLocked]=useState<number|null>(null);
  const [hover,setHover]=useState<number|null>(null);
  const n=labels.length,L=75,R=855,T=27,B=233;
  if(!n||!series.some(s=>s.values.some(valid)))return <div className="macro-empty">暂无可绘制数据</div>;
  const count=Math.max(1,Math.min(windowSize??n,n));
  const start=Math.min(Math.max(0,n-count),Math.max(0,offset));
  const end=start+count-1;
  const active=Math.max(0,Math.min(n-1,hover??locked??end));
  const visible=labels.slice(start,end+1);
  const all=series.flatMap(s=>s.values.slice(start,end+1)).filter(valid);
  let min=Math.min(...all),max=Math.max(...all);
  if(!all.length){min=0;max=1;}
  if(min===max){const pad=Math.max(.01,Math.abs(min)*.05);min-=pad;max+=pad;}
  else{const pad=(max-min)*.11;min-=pad;max+=pad;}
  const display=(v:number|null|undefined)=>valid(v)?v.toLocaleString("zh-CN",{maximumFractionDigits:precision}):"—";
  const times=calendar?labels.map(label=>Date.parse(label)):null;
  const span=times?times[end]-times[start]:NaN;
  const position=(i:number)=>count===1?.5:times&&Number.isFinite(span)&&span>0?(times[i]-times[start])/span:(i-start)/(count-1);
  const x=(i:number)=>L+(R-L)*position(i);
  const locate=(clientX:number,b:DOMRect)=>{
    if(b.width<=0)return end;
    const p=Math.max(0,Math.min(1,((clientX-b.left)*880/b.width-L)/(R-L)));
    if(!times||!Number.isFinite(span)||span<=0)return start+Math.round(p*(count-1));
    const t=times[start]+p*span;
    let a=start,j=end;
    while(a<j){const mid=(a+j)>>1;if(times[mid]<t)a=mid+1;else j=mid;}
    return a>start&&t-times[a-1]<=times[a]-t?a-1:a;
  };
  const y=(v:number)=>B-(B-T)*(v-min)/(max-min);
  const forecast=forecastFrom?labels.indexOf(forecastFrom):-1;
  const focus=(i:number,center=false)=>{
    const pick=Math.min(n-1,Math.max(0,i));setLocked(pick);setHover(null);
    if(center||pick<start||pick>end)setOffset(Math.max(0,Math.min(n-count,pick-Math.floor(count/2))));
  };
  const zoom=(next:number)=>{
    const size=Math.min(n,Math.max(Math.min(2,n),next));setWindow(size===n?null:size);
    setOffset(Math.min(n-size,Math.max(0,active-Math.floor(size/2))));
    setLocked(active);setHover(null);
  };
  const path=(values:(number|null)[],lo:number,hi:number)=>{
    let result="",drawing=false;
    for(let i=Math.max(lo,start);i<=Math.min(hi,end);i++){
      const v=values[i];if(!valid(v)){drawing=false;continue;}
      result+=`${drawing?"L":"M"}${x(i).toFixed(2)},${y(v).toFixed(2)} `;
      drawing=true;
    }
    return result;
  };
  return <div className="macro-chart-wrap macro-zoom">
    <div className="gulf-controls">
      <button type="button" aria-label="放大折线图" disabled={count<=Math.min(2,n)} onClick={()=>zoom(Math.ceil(count/2))}><Plus size={14}/>放大</button>
      <button type="button" aria-label="缩小折线图" disabled={count>=n} onClick={()=>zoom(count*2)}><Minus size={14}/>缩小</button>
      <button type="button" onClick={()=>{setWindow(null);setOffset(0);setHover(null);setLocked(null);}}>全范围</button>
      <label>定位 <select aria-label="定位图中日期或期间" value={active} onChange={e=>focus(Number(e.target.value),true)}>{labels.map((label,i)=><option key={label+i} value={i}>{label}</option>)}</select></label>
    </div>
    {count<n&&<div className="gulf-controls"><label className="gulf-range">移动时间范围 <input type="range" min={0} max={n-count} value={start} onChange={e=>{const a=Number(e.target.value);setOffset(a);setHover(null);setLocked(a+Math.floor(count/2));}}/></label><span>{labels[start]} 至 {labels[end]}</span></div>}
    <svg className="macro-line-chart" viewBox="0 0 880 270" role="img" aria-label={series.map(s=>s.name).join("、")+"趋势图"}
     onPointerMove={e=>{if(e.pointerType==="touch")return;const b=e.currentTarget.getBoundingClientRect();setHover(locate(e.clientX,b));}} onPointerLeave={()=>setHover(null)}
     onClick={e=>{const b=e.currentTarget.getBoundingClientRect();focus(locate(e.clientX,b));}}>
      <defs><clipPath id={`chart-${id}`}><rect x={L} y={T} width={R-L} height={B-T}/></clipPath></defs>
      {Array.from({length:5},(_,i)=>min+(max-min)*i/4).map((v,i)=><g key={i}><line x1={L} x2={R} y1={y(v)} y2={y(v)} className="macro-grid-line"/><text x={L-7} y={y(v)+4} textAnchor="end" className="macro-axis-label">{display(v)}</text></g>)}
      {visible.map((label,i)=>(i%Math.max(1,Math.ceil(count/7))===0||i===count-1)&&<text key={label+i} x={x(start+i)} y={256} textAnchor="middle" className="macro-axis-label">{label}</text>)}
      {forecast>=start&&forecast<=end&&<g><line x1={x(forecast)} x2={x(forecast)} y1={T} y2={B} className="macro-forecast-line"/><text x={Math.min(R-46,x(forecast)+6)} y={T+12} className="macro-forecast-label">预测区间</text></g>}
      {active>=start&&active<=end&&<line x1={x(active)} x2={x(active)} y1={T} y2={B} stroke="#748ea3" strokeDasharray="3 4"/>}
      <g clipPath={`url(#chart-${id})`}>{series.map(s=>{
        const firstDashed=s.dashedFrom?labels.indexOf(s.dashedFrom):forecast;
        return <g key={s.name}>
        <path d={path(s.values,0,firstDashed>=0?firstDashed-1:n-1)} fill="none" stroke={s.color} strokeWidth={2.4}/>
        {firstDashed>=0&&<path d={path(s.values,Math.max(0,firstDashed-1),n-1)} fill="none" stroke={s.color} strokeWidth={2.4} strokeDasharray="6 4"/>}
        {visible.map((label,i)=>{const j=start+i,v=s.values[j];return valid(v)&&(count<31||j===active)?<circle key={label+i} cx={x(j)} cy={y(v)} r={j===active?4:2.7} fill="white" stroke={s.color} strokeWidth={1.7}/>:null;})}
      </g>;})}</g>
      {unit&&<text x={L} y={14} className="macro-unit-label">{unit}</text>}
    </svg>
    <div className="macro-legend">{series.map(s=><span key={s.name}><i style={{background:s.color}}/>{s.name}</span>)}</div>
    <div className="gulf-week"><strong>{labels[active]}{forecast>=0&&active>=forecast?" · 预测区间":""}</strong><div>{series.map(s=><span key={s.name}>{s.name}：{display(s.values[active])}{unit&&valid(s.values[active])?` ${unit}`:""}{s.estimateAt===labels[active]&&valid(s.values[active])?"（IMF 估计）":""}</span>)}</div></div>
  </div>;
}
export function MacroBarChart({ items, unit = "", color = "#2563eb" }: { items: { label: string; value: number; note?: string }[]; unit?: string; color?: string }) {
  const max = Math.max(...items.map(item => Math.abs(item.value)), 1);
  return <div className="macro-bars">{items.map(item => <div className="macro-bar-row" key={item.label}>
    <div className="macro-bar-meta"><span>{item.label}</span><strong>{item.value.toLocaleString("zh-CN", { maximumFractionDigits: 2 })}{unit && <small> {unit}</small>}</strong></div>
    <div className="macro-bar-track"><span style={{ width: `${Math.max(3, Math.abs(item.value) / max * 100)}%`, background: color }}/></div>
    {item.note && <div className="macro-bar-note">{item.note}</div>}
  </div>)}</div>;
}

