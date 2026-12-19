"use client";

import { useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";
import published from "@/public/data/gulf-freight-releases.json";

export function GulfFreight() {
  const [data,setData]=useState(published);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  async function refresh(){
    if(busy)return;
    setBusy(true);setNotice("");
    try{
      const url=new URL("../data/gulf-freight-releases.json",window.location.href);
      url.searchParams.set("t",String(Date.now()));
      const res=await fetch(url,{cache:"no-store"});
      const newData:typeof published=await res.json();
      if(!res.ok||newData.schema!==1||!Array.isArray(newData.sources)||newData.sources.length!==2||
        newData.snapshotAt<data.snapshotAt||newData.sources.some(x=>!/^https:\/\/(www\.sse\.net\.cn|www\.balticexchange\.com)\//.test(x.url)))throw Error("Metadata");
      setData(newData);setNotice(newData.snapshotAt>data.snapshotAt?"发布入口已更新。":"已读取最近一次官网检查结果。");
    }catch{setNotice("暂时无法读取更新，已保留上次核验的入口。");}
    finally{setBusy(false);}
  }
  return <section className="hormuz-panel">
    <div className="hormuz-panel-heading"><div><span>OFFICIAL FREIGHT RELEASES</span><h3>波斯湾相关航线运价</h3></div><button type="button" className="button secondary" onClick={()=>void refresh()} disabled={busy}><RefreshCw size={14}/>{busy?"检查中…":"刷新发布入口"}</button></div>
    <p className="hormuz-method">只更新官方发布时间和报告链接。原始运价受授权限制，数值请到发布方查看；集装箱运价与油轮 Worldscale 不混算。</p>
    <div className="gulf-freight">{data.sources.map(s=><div key={s.id}><strong>{s.label}</strong><span>{s.kind}</span><span>{s.status==="verified"?"最近核验发布":"本次未核实，保留上次发布"} {s.period}</span><a target="_blank" rel="noopener noreferrer" href={s.url}>查看官方读数 <ExternalLink size={13}/></a></div>)}</div>
    <small>站点检查：{data.snapshotAt.slice(0,16).replace("T"," ")} UTC</small>{notice&&<p role="status">{notice}</p>}
  </section>;
}

