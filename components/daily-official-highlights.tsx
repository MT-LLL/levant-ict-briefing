"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { translatedInsights, useInsightsSnapshot, type ChineseInsight } from "@/components/insights-refresh";

const markets: Record<string, string> = { IQ: "伊拉克", JO: "约旦", LB: "黎巴嫩" };

export function selectDailyHighlights(rows: ChineseInsight[], limit = 6) {
  const urls = new Set<string>(), counts = new Map<string, number>();
  return [...rows].sort((a, b) => b.date.localeCompare(a.date)).filter(row => {
    if (!Object.prototype.hasOwnProperty.call(markets, row.country) || urls.has(row.url)) return false;
    const count = counts.get(row.source) ?? 0;
    if (count >= 2) return false;
    counts.set(row.source, count + 1);
    urls.add(row.url);
    return true;
  }).slice(0, limit);
}

export function DailyOfficialHighlights() {
  const state = useInsightsSnapshot("customers");
  const latest = selectDailyHighlights((["customers", "compliance", "competitors"] as const).flatMap(group => translatedInsights(state, group)));
  return <section className="card card-pad" style={{ marginBlock: 14 }} aria-label="三国最新官方动态">
      <div className="section-head">
        <div><h2 className="section-title">三国最新官方动态</h2><p className="section-sub">每日查源，按官方发布日期展示；不计入本期双周简报统计。</p></div>
        <Link href="/customers" className="section-sub">更多中文动态 →</Link>
      </div>
      {latest.length ? <div className="feed">{latest.map(row => <article className="feed-item" key={row.url}>
        <div className="feed-meta"><time dateTime={row.date}>{row.date}</time><span>·</span><span>{markets[row.country]}</span><span>·</span><span>{row.publisher}</span></div>
        <a className="feed-title" href={row.url} target="_blank" rel="noopener noreferrer">{row.titleZh} <ExternalLink size={12} style={{ display: "inline" }} aria-label="查看原文"/></a>
      </article>)}</div> : <p className="section-sub">暂无可发布的中文官方动态；双周简报和历史记录不变。</p>}
  </section>;
}
