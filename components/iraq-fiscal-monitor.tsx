"use client";

import fiscal from "@/data/iraq-fiscal-history.json";
import { MacroLineChart } from "@/components/macro-charts";
import { ExternalLink } from "lucide-react";

const n = (v: number, digits = 2) => v.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const delta = (prev: number, next: number) => (next / prev - 1) * 100;
const signed = (v: number) => (v >= 0 ? "+" : "−") + n(Math.abs(v), 1) + "%";
const rows = fiscal.rows.map(row => ({
  ...row,
  nonOil: Math.round((row.total - row.petroleum) * 10000) / 10000,
  oilShare: row.petroleum / row.total * 100,
}));
const labels = rows.map(row => String(row.year));
const last = rows[rows.length - 1];
const prev = rows[rows.length - 2];
const source = (id: string) => fiscal.sources.find(item => item.id === id);
const colors = ["#B86121", "#295F95", "#315A41", "#7753A1"];

export function IraqFiscalMonitor() {
  const ctx = fiscal.oilContext;
  return <div className="gulf-module">
    <div className="macro-note blue"><strong>来源核验：</strong>伊拉克央行年度经济报告转引财政部会计司的公共预算<strong>实际执行</strong>。2021–2025 是目前核验到的五个完整年度；年报表格注明数据仍可修订，不等于审计确认值。用统一的执行口径，不混入预算数或 IMF 估计。</div>
    <div className="customer-kpis">
      <div><span>2025 实际总收入</span><strong>{n(last.total)}</strong><small>万亿 IQD · 同比 {signed(delta(prev.total,last.total))}</small></div>
      <div><span>2025 石油及矿产收入</span><strong>{n(last.petroleum)}</strong><small>万亿 IQD · 同比 {signed(delta(prev.petroleum,last.petroleum))}</small></div>
      <div><span>2025 非油收入</span><strong>{n(last.nonOil)}</strong><small>万亿 IQD · 同比 {signed(delta(prev.nonOil,last.nonOil))}</small></div>
      <div><span>2025 石油及矿产占比</span><strong>{n(last.oilShare,1)}%</strong><small>2022 年高点为 {n(rows[1].oilShare,1)}%</small></div>
    </div>
    <section className="hormuz-panel">
      <h3 className="macro-subtitle">财政收入总量与构成（2021—2025）</h3>
      <MacroLineChart labels={labels} unit="万亿 IQD" precision={2} series={[
        {name:"财政总收入",color:colors[1],values:rows.map(r=>r.total)},
        {name:"石油及矿产",color:colors[0],values:rows.map(r=>r.petroleum)},
        {name:"非油收入",color:colors[2],values:rows.map(r=>r.nonOil)},
      ]}/>
      <div className="macro-table-wrap"><table className="macro-table"><thead><tr>
        <th scope="col">年份</th><th scope="col">财政总收入</th><th scope="col">石油及矿产</th><th scope="col">非油收入</th><th scope="col">石油及矿产占比</th><th scope="col">总收入同比</th><th scope="col">原始来源</th>
      </tr></thead><tbody>{rows.map((r,i)=>{
        const evidence=source(r.evidence);
        return <tr key={r.year}><th scope="row">{r.year}</th><td>{n(r.total)}</td><td>{n(r.petroleum)}</td><td>{n(r.nonOil)}</td><td>{n(r.oilShare,1)}%</td><td>{i?signed(delta(rows[i-1].total,r.total)):"—"}</td><td>{evidence&&<a href={evidence.url} target="_blank" rel="noopener noreferrer">{evidence.label}<ExternalLink size={11} style={{display:"inline"}}/></a>}</td></tr>;
      })}</tbody></table></div>
    </section>
    <section className="hormuz-panel">
      <h3 className="macro-subtitle">财政对石油及矿产的依赖度</h3>
      <MacroLineChart labels={labels} unit="%" precision={2} series={[{name:"石油及矿产占实际总收入",color:colors[0],values:rows.map(r=>r.oilShare)}]}/>
      <p className="section-sub">占比按同一张表的实际总收入重算，包含转移收入。2023 年年报部分比例用的是剔除转移收入的分母，不能直接和本图比例混用。</p>
    </section>
    <section className="hormuz-panel">
      <h3 className="macro-subtitle">非油收入分项（万亿 IQD）</h3>
      <MacroLineChart labels={labels} unit="万亿 IQD" precision={2} series={[0,1,3,5].map((i,j)=>({name:fiscal.columns[i],color:colors[j],values:rows.map(r=>r.components[i])}))}/>
      <div className="macro-table-wrap"><table className="macro-table"><thead><tr><th scope="col">年份</th>{fiscal.columns.map(label=><th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map(row=><tr key={row.year}><th scope="row">{row.year}</th>{row.components.map((v,i)=><td key={i}>{n(v)}</td>)}</tr>)}</tbody>
      </table></div>
      <p className="section-sub">2023 年转移收入实际为负，按原表保留。非油收入为财政总收入扣除石油及矿产，不等于非油税收；上面只画四项，其余分项见表。</p>
    </section>
    <div className="macro-note amber"><strong>2025 年为何下降：</strong>央行指出平均出口油价从每桶 {n(ctx.basePrice)} 美元降到 {n(ctx.newPrice)} 美元，同时出口量从 {n(ctx.baseVolume / 100,2)} 亿桶降至 {n(ctx.newVolume / 100,2)} 亿桶。源表将石油与矿产列为同一项，没有单列天然气。本模块不把约旦或黎巴嫩的其它口径混入比较。2026 年年内数据见 <a href="https://www.mof.gov.iq/In-Year-Reports-2026" target="_blank" rel="noopener noreferrer">伊拉克财政部年内执行报告</a>，不与完整年度混画。</div>
    <div className="macro-source-links"><span>年度原表及交叉核对</span><div>{fiscal.sources.map(s=><a key={s.id} href={s.url} target="_blank" rel="noopener noreferrer">{s.label} <ExternalLink size={11}/><small>{s.years}</small></a>)}</div></div>
  </div>;
}
