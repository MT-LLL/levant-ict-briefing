import { DailyOfficialHighlights } from "@/components/daily-official-highlights";
import { BriefingView } from "@/components/briefing-view";
import { DailyTimeline, type Day } from "@/components/daily-timeline";
import { SocialSignals } from "@/components/social-signals";
import { Scale } from "lucide-react";
import Link from "next/link";
import report from "@/data/report.json";
import weekly from "@/data/weekly-current.json";
import daily from "@/public/data/daily-intelligence.json";
import signals from "@/data/social-signals.json";

export default function BriefingsPage(){
 const anchor=daily.updatedAt.slice(0,10);const entries=Object.entries(daily.days).map(([date,d])=>({...d,date})) as Day[];
 const hasWeek=!!weekly.issue;
 return <><div className="hero"><div><div className="eyebrow">Weekly Intelligence · {hasWeek?weekly.issue:"每周一 09:00 巴格达"}</div><h1>ICT 周报与每日动态</h1><p>{hasWeek?report.period:"首期周报将在上一完整周结束后发布；历史双周简报保留。"} · 网站每日更新</p></div><div className="top-actions"><Link className="button" href="/compliance"><Scale size={14}/>合规与营商分析</Link><a className="button secondary" href={`../archive/${report.sourceFile}`}>{hasWeek?"下载/查看本期原版":"查看上期历史双周简报"}</a></div></div>
 <DailyTimeline days={entries} anchor={anchor} live/>
 {hasWeek?<><section className="card card-pad"><h2 className="section-title">本期总结</h2><div className="summary-list">{weekly.summary.map((s,i)=><div className="summary-item" key={i}><span className="summary-dot"/>{s}</div>)}</div></section><DailyTimeline days={weekly.days as Day[]} anchor={report.period.slice(0,10)}/></>:null}
 <DailyOfficialHighlights/>
 {hasWeek?<BriefingView countries={report.countries}/>:<details className="card card-pad"><summary>上一期双周简报（历史归档）</summary><BriefingView countries={report.countries}/></details>}
 <SocialSignals signals={signals}/>
 <details className="card card-pad" style={{marginBlock:14}}><summary style={{cursor:"pointer",fontWeight:700}}>展开日度数据附录：官方汇率、油气价格与巡检快照</summary>
 {hasWeek&&<DailyTimeline days={weekly.days as Day[]} anchor={report.period.slice(0,10)} dataOnly/>}
 <DailyTimeline days={entries} anchor={anchor} live dataOnly/>
 </details></>
}
