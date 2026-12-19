"use client";

import { useCallback,useEffect,useRef,useState } from "react";
import { ExternalLink,RefreshCw } from "lucide-react";
import { MacroLineChart } from "@/components/macro-charts";
import base from "@/public/data/macro-markets.json";

type Energy={publisher:string;source:string;latestSource?:string;unit:string;rows:numberRow[];status:string};
type numberRow=[string,number];
type Fx={date:string;value:number;bid?:number;ask1?:number;ask?:number;usdPerEur?:number;cnyPerEur?:number;publisher:string;basis:string;source:string;status:string};
type FxCode="IQD"|"CNY"|"JOD"|"LBP";
type FxHistory={rows:numberRow[];secondaryRows?:numberRow[];unit?:string;source:string;publisher:string;basis:string;status?:string};
type Snapshot={schema:number;publishedAt:string;energy:Partial<Record<"brent"|"gas",Energy>>;fx:Partial<Record<FxCode,Fx>>;fxHistory?:Partial<Record<FxCode,FxHistory>>};
const initial=base as unknown as Snapshot;
const values={IQD:"伊拉克第纳尔",USD:"美元",CNY:"人民币（RMB）",JOD:"约旦第纳尔",LBP:"黎巴嫩镑"};
const fxCodes:FxCode[]=["IQD","CNY","JOD","LBP"];
const fxColors={IQD:"#226a94",CNY:"#947015",JOD:"#267446",LBP:"#8e429d"};
const fmt=(n:number|undefined,maximumFractionDigits=4)=>n===undefined?"—":n.toLocaleString("zh-CN",{maximumFractionDigits});
function SourceLink({url,label}:{url:string;label:string}){
  return /^https:\/\//.test(url)?<a href={url} target="_blank" rel="noopener noreferrer">{label} <ExternalLink size={12} style={{display:"inline"}}/></a>:null;
}
function useSnapshot(){
  const [data,setData]=useState(initial),[busy,setBusy]=useState(false),[error,setError]=useState(false),[checked,setChecked]=useState<string|null>(null);
  const inFlight=useRef(false);
  const refresh=useCallback(async()=>{
    if(inFlight.current)return;
    inFlight.current=true;setBusy(true);
    try{
      const url=new URL("../data/macro-markets.json",window.location.href);
      url.searchParams.set("t",String(Date.now()));
      const res=await fetch(url,{cache:"no-store",signal:AbortSignal.timeout(12000)}),snapshot:Snapshot=await res.json();
      if(!res.ok||snapshot.schema!==1||!snapshot.energy||!snapshot.fx||!Number.isFinite(Date.parse(snapshot.publishedAt)))throw Error("source");
      setData(old=>snapshot.publishedAt>=old.publishedAt?snapshot:old);
      setChecked(new Date().toISOString());setError(false);
    } catch{setError(true);}
    finally{setBusy(false);inFlight.current=false;}
  },[]);
  useEffect(()=>{
    void refresh();
    const i=window.setInterval(()=>{if(document.visibilityState==="visible")void refresh();},15*60000);
    return()=>window.clearInterval(i);
  },[refresh]);
  return {data,busy,error,checked,refresh};
}
function Toolbar({title,result}:{title:string;result:ReturnType<typeof useSnapshot>}){
  const {data,busy,error,checked,refresh}=result;
  return <><div className="operator-toolbar"><div><h3>{title}</h3><p>站点版本：{data.publishedAt.slice(0,16).replace("T"," ")} UTC{checked?` · 页面已检查 ${checked.slice(11,16)} UTC`:""}</p></div><button className="button" type="button" onClick={()=>void refresh()} disabled={busy}><RefreshCw size={15}/>{busy?"刷新中…":"刷新最新发布数据"}</button></div>{error&&<p role="status" className="operator-missing">暂未读到新版本，保留当前数据。</p>}</>;
}
export function EnergyPriceMonitor(){
  const result=useSnapshot();
  const {energy}=result.data;
  return <div className="gulf-module">
    <Toolbar title="国际油价与天然气现货价格" result={result}/>
    <p className="hormuz-method">采用美国 EIA 已发布的日度现货价。不是盘中成交、期货或零售报价；周末、节假日及源方未发布的日期没有读数。两个品种单位不同，分图显示。</p>
    {([{key:"brent",label:"布伦特原油",color:"#a96319"},{key:"gas",label:"Henry Hub 天然气",color:"#1b64a4"}] as const).map(item=>{
      const d=energy[item.key],last=d?.rows.at(-1);
      return <section className="hormuz-panel" key={item.key}>
        <div className="hormuz-panel-heading"><div><span>美国能源信息署 EIA · 日度现货</span><h3>{item.label}</h3></div>{last&&<strong>{fmt(last[1],3)} {d?.unit} · {last[0]}</strong>}</div>
        {d&&d.rows.length?<>
          {d.status==="retained"&&<p className="operator-missing">本轮官方源不可用，保留上次有效数据。</p>}
          <MacroLineChart labels={d.rows.map(x=>x[0])} series={[{name:item.label,color:item.color,values:d.rows.map(x=>x[1])}]} unit={d.unit}/>
          <div className="operator-source"><SourceLink url={d.source} label="EIA 原始日度序列"/>{d.latestSource&&<SourceLink url={d.latestSource} label="EIA 最近现货价格表"/>}</div>
        </>:<p>尚未核验到该品种的日度数据。</p>}
      </section>;
    })}
  </div>;
}
export function OfficialExchangeMonitor(){
  const result=useSnapshot();
  const fx=result.data.fx;
  const [filter,setFilter]=useState<FxCode|"ALL">("ALL");
  return <div className="gulf-module">
    <Toolbar title="官方汇率参考 · 1 USD 折合" result={result}/>
    <p className="hormuz-method">各发布方的更新频率和口径不同。这里显示官方参考值，不是银行成交报价或平行市场汇率。每行保留自己的观测日期，不把月度数据冒充今日报价。</p>
    <div className="macro-table-wrap"><table className="macro-table"><thead><tr><th>币种</th><th>1 USD 折合</th><th>报价日期</th><th>口径与官方原始来源</th></tr></thead><tbody>
      {(["IQD","USD","CNY","JOD","LBP"] as const).map(code=>{
        if(code==="USD")return <tr key={code}><td>USD · 美元</td><td>1.0000 USD</td><td>—</td><td>基准币种，不是单独的行情</td></tr>;
        const r=fx[code];
        return <tr key={code}><td>{code} · {values[code]}</td><td><strong>{fmt(r?.value,code==="CNY"?6:4)} {code}</strong>
        {r?.bid!==undefined&&r.ask!==undefined&&<small style={{display:"block"}}>{code==="IQD"?`买入 ${fmt(r.bid)} · 卖出 1 ${fmt(r.ask1)} · 卖出 2 ${fmt(r.ask)}`:code==="LBP"?`买入 ${fmt(r.bid)} · 卖出 ${fmt(r.ask)}`:`低 ${fmt(r.bid)} · 高 ${fmt(r.ask)}`}</small>}</td>
        <td>{r?.date??"—"}{r?.status==="retained"&&<small style={{display:"block"}}>保留上次可核验值</small>}</td>
        <td>{r?<><div>{r.basis}</div><SourceLink url={r.source} label={r.publisher}/>{code==="CNY"&&<div><SourceLink url="https://www.chinamoney.com.cn/chinese/bkccpr/" label="另查中国外汇交易中心中间价"/></div>}</>:<>未获取已核验读数，不以零填充。</>}</td></tr>;
      })}
    </tbody></table></div>
    <section className="hormuz-panel" style={{marginTop:"16px"}}>
      <div className="hormuz-panel-heading"><div><span>官方已发布的观察值 · 滚动 12 个月</span><h3>各币种每日走势（1 美元折合）</h3></div></div>
      <p className="hormuz-method">各币种独立纵轴，横坐标按实际日期。只展示官方可核验的日度报价；未发布日无数据点。美元本身为基准，固定 1:1，不单独画图。</p>
      <div className="gulf-controls" aria-label="筛选汇率走势图">
        {(["ALL",...fxCodes] as const).map(code=><button type="button" key={code} onClick={()=>setFilter(code)} aria-pressed={filter===code} style={filter===code?{fontWeight:700,borderColor:"#226a94"}:undefined}>{code==="ALL"?"全部币种":code}</button>)}
      </div>
    </section>
    {fxCodes.filter(code=>filter==="ALL"||filter===code).map(code=>{
      const history=result.data.fxHistory?.[code], quote=fx[code];
      const newest=history?.rows.at(-1), first=history?.rows[0];
      const high=new Map(history?.secondaryRows??[]);
      const points=history?.rows??[];
      const unit=history?.unit??`${code} / USD`;
      const color=fxColors[code];
      const series=history?.secondaryRows?[
        {name:"官方低价",color,values:points.map(x=>x[1])},
        {name:"官方高价",color:"#a86718",values:points.map(x=>high.get(x[0])??null)}
      ]:[{name:code,color,values:points.map(x=>x[1])}];
      return <section className="hormuz-panel" key={code}>
        <div className="hormuz-panel-heading"><div><span>{history?.publisher??quote?.publisher??"官方来源待核验"}</span><h3>{code} · {values[code]}</h3></div>{newest&&history&&<strong>{fmt(newest[1],code==="CNY"?6:4)}{high.has(newest[0])?`–${fmt(high.get(newest[0]))}`:""} {unit} · {newest[0]}</strong>}</div>
        <p className="hormuz-method">{history?.basis??quote?.basis}{first&&newest? ` · ${first[0]} 至 ${newest[0]} · ${history?.rows.length} 个观察日`:""}</p>
        {history?.status==="retained"&&<p className="operator-missing">本轮历史源读取失败，保留最近一次可核验数据。</p>}
        {history?.status==="partial"&&<p className="operator-missing">官方历史覆盖不足一年；只画已核验的观察日，不回填。</p>}
        {history&&history.rows.length>1?<MacroLineChart calendar precision={code==="CNY"?6:4} labels={points.map(x=>x[0])} series={series} unit={unit}/>:<p className="operator-missing">暂未核验到足够的日度历史数据，无法画出走势；最新报价见上表。</p>}
        {history?.source&&<div className="operator-source"><SourceLink url={history.source} label="官方历史数据来源"/>{code==="IQD"&&<SourceLink url="https://cbi.iq/news/view/3355" label="2026-10-07 官方牌价调整公告"/>}</div>}
      </section>;
    })}
  </div>;
}

