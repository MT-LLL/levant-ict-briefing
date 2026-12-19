"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";
import snapshot from "@/public/data/insights-refresh.json";

export type Group = "customers" | "competitors" | "compliance";
type Row = { title: string; titleZh?: string; targets?: Partial<Record<Group, string[]>>; date: string; url: string; country: string; source: string; publisher: string };
export type ChineseInsight = Row & { titleZh: string };
type Feed = { id: string; name: string; url: string; groups: Group[]; status: "ok" | "retained" | "unavailable"; checkedAt: string; count: number; lastSuccessAt?: string };
type Snapshot = { schema: 1; checkedAt: string; groups: Record<Group, Row[]>; feeds: Feed[] };
const initial = snapshot as Snapshot;
const buttonUrl = "https://github.com/MT-LLL/levant-ict-briefing/actions/workflows/insights-refresh.yml";
const regions: Record<string, string> = { IQ: "伊拉克", JO: "约旦", LB: "黎巴嫩", GLOBAL: "全球披露（非当地中标）" };
const descriptions: Record<Group, string> = {
  customers: "跟踪主管部门、客户与公开机构的新发布。下方客户预算、战略和建议仍为原有研判，不因一条公告自动改写。",
  competitors: "区分三国动态与厂商面向全球的披露。全球产品或证券公告不是在本地签约、中标或部署的证据。",
  compliance: "跟踪监管和投资主管机构的最新公告，不把新闻稿当成已生效法规。下方六维评分是单独标注日期的研判快照，不自动改分。"
};
const titles: Record<Group, string> = { customers: "客户和行业最新发布", competitors: "友商最新公开披露", compliance: "监管与营商最新公告" };
const external = (link: string) => /^https:\/\//i.test(link);
function localTime(value?: string) {
  if (!value || !Number.isFinite(Date.parse(value))) return "—";
  return new Intl.DateTimeFormat("zh-CN",{timeZone:"Asia/Baghdad",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date(value));
}
export function InsightRefreshDate({ checkedAt }: { checkedAt: string }) {
  const displayed = localTime(checkedAt);
  if (displayed === "—") return <span>暂无后台采集记录</span>;
  return <span>信源刷新 <strong><time dateTime={checkedAt} title={`最近一次后台采集：${displayed}（巴格达时间）`}>{displayed}</time></strong><small>（巴格达）</small></span>;
}
export function useInsightsSnapshot(group: Group) {
  const [data, setData] = useState(initial), [busy, setBusy] = useState(false), [message, setMessage] = useState("");
  const active = useRef(false);
  const latest = useRef(initial);
  const refresh = useCallback(async (manual = false) => {
    if (active.current) return;
    active.current = true;
    if (manual) setBusy(true);
    try {
      const url = new URL("../data/insights-refresh.json", location.href);
      url.searchParams.set("check", String(Date.now()));
      const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(12000) });
      if (!response.ok) throw Error("snapshot");
      const next: Snapshot = await response.json();
      if (next.schema !== 1 || !Array.isArray(next.feeds) || !Array.isArray(next.groups?.[group]) || !Number.isFinite(Date.parse(next.checkedAt))) throw Error("schema");
      if (Date.parse(next.checkedAt) >= Date.parse(latest.current.checkedAt)) {
        latest.current = next;
        setData(next);
      }
      if (manual) setMessage(`已重新读取已发布数据。后台最近检查：${localTime(latest.current.checkedAt)}（巴格达）。`);
    } catch {
      if (manual) setMessage("暂时读不到发布数据，保留上次结果。");
    } finally { active.current = false; setBusy(false); }
  }, [group]);
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => { if (!document.hidden) void refresh(); }, 15 * 60000);
    return () => clearInterval(timer);
  }, [refresh]);
  return { data, busy, message, refresh };
}
type InsightsState = ReturnType<typeof useInsightsSnapshot>;
const isoRegion: Record<string, string> = { IRQ:"IQ", JOR:"JO", LBN:"LB" };
const translateRegion = (country: string) => isoRegion[country] ?? country.toUpperCase();

export function translatedInsights(state: InsightsState, group: Group, country = "ALL", target?: string) {
  const local = translateRegion(country);
  const seen = new Set<string>();
  return (state.data.groups[group] ?? []).filter((row): row is ChineseInsight => {
    if (!external(row.url) || typeof row.titleZh !== "string" || !/\p{Script=Han}/u.test(row.titleZh) || /\p{Script=Arabic}/u.test(row.titleZh)) return false;
    if (local !== "ALL" && row.country !== local) return false;
    if (target && (!Array.isArray(row.targets?.[group]) || !row.targets[group]?.includes(target))) return false;
    if (seen.has(row.url)) return false;
    seen.add(row.url);
    return true;
  }).sort((a,b) => b.date.localeCompare(a.date));
}

export function InsightModuleUpdates({ rows, title = "最新公开动态", limit = 5 }: { rows: ChineseInsight[]; title?: string; limit?: number }) {
  const shown = rows.slice(0, limit);
  return <div className="insight-module-updates" style={{marginBlock:"12px"}}>
    <p><strong>{title}</strong></p>
    {shown.length ? <ul style={{paddingInlineStart:"1.25rem"}}>{shown.map(row=><li key={row.url} style={{marginBlock:"6px"}}>
      <a href={row.url} target="_blank" rel="noopener noreferrer">{row.titleZh} <ExternalLink size={12} style={{display:"inline"}} aria-label="查看原文"/></a>
      <small style={{display:"block"}}><time dateTime={row.date}>{row.date}</time> · {regions[row.country] ?? row.country} · {row.publisher}</small>
    </li>)}</ul> : <p className="section-sub">暂无符合当前范围且已译为中文的新动态；原有资料仍保留。</p>}
    {rows.length > limit && <details><summary>另有 {rows.length - limit} 条中文动态</summary><ul style={{paddingInlineStart:"1.25rem"}}>{rows.slice(limit).map(row => <li key={row.url} style={{marginBlock:"6px"}}><a href={row.url} target="_blank" rel="noopener noreferrer">{row.titleZh}</a><small style={{display:"block"}}>{row.date} · {regions[row.country] ?? row.country} · {row.publisher}</small></li>)}</ul></details>}
  </div>;
}

export function InsightsRefresh({ group, country = "ALL", target, state }: { group: Group; country?: string; target?: string; state: InsightsState }) {
  const { data, busy, message, refresh } = state;
  const local = translateRegion(country);
  const rows = translatedInsights(state, group, country, target);
  const available = (data.groups[group] ?? []).filter(x => (local === "ALL" || x.country === local) && (!target || x.targets?.[group]?.includes(target)));
  const chosen = new Map<string, number>();
  const visible = rows.filter(row => {
    const key = group === "competitors" ? row.source : row.country;
    const limit = group === "competitors" ? 2 : local === "ALL" ? 4 : 12;
    const count = chosen.get(key) ?? 0;
    if (count >= limit) return false;
    chosen.set(key, count + 1);
    return true;
  }).slice(0, 12);
  const feeds = (data.feeds ?? []).filter(feed => feed.groups?.includes(group));
  const status = new Map(feeds.map(feed => [feed.id, feed.status]));
  return <section className="card card-pad" style={{marginBlock:"16px"}} aria-label={titles[group]}>
    <div className="operator-toolbar">
      <div><h2 className="section-title">{titles[group]}</h2><p>每日查源 · 后台最近检查：{localTime(data.checkedAt)}（巴格达） · {feeds.filter(f=>f.status==="ok").length}/{feeds.length} 个信源本轮正常 · {rows.length} 条中文动态</p></div>
      <button className="button" disabled={busy} type="button" onClick={() => void refresh(true)}><RefreshCw size={15}/>{busy ? "刷新中…" : "刷新已发布数据"}</button>
    </div>
    <p className="section-sub">{descriptions[group]}</p>
    <div className="section-sub"><a href={buttonUrl} target="_blank" rel="noopener noreferrer">立即从信源采集（仓库管理员） <ExternalLink size={12} style={{display:"inline"}}/></a> · 采集发布后，再用上方按钮查看。</div>
    {message && <p role="status" className="section-sub">{message}</p>}
    {rows.length ? <div className="macro-table-wrap" style={{marginTop:"12px"}}><table className="macro-table"><thead><tr><th>来源发布日期</th><th>范围</th><th>中文标题（点击查看原文）</th><th>发布方</th></tr></thead><tbody>
      {visible.map(row=><tr key={row.url}><td>{row.date}</td><td>{regions[row.country] ?? row.country}</td><td><a href={row.url} target="_blank" rel="noopener noreferrer">{row.titleZh} <ExternalLink size={12} style={{display:"inline"}}/></a></td><td>{row.publisher}{status.get(row.source)!=="ok" && <small style={{display:"block"}}>保留上次已核验数据</small>}</td></tr>)}
    </tbody></table></div> : <p className="section-sub">{available.length ? "本范围的更新正在等待中文翻译，暂不展示外语标题。" : "此范围暂无带发布日期的中文新动态。原有资料继续保留。"}</p>}
    <details style={{marginTop:"12px"}}><summary>采集覆盖与状态</summary><ul>{feeds.map(feed=><li key={feed.id}>{external(feed.url) ? <a href={feed.url} target="_blank" rel="noopener noreferrer">{feed.name}</a> : feed.name} · {feed.status==="ok" ? `本轮正常（${feed.count} 条）` : feed.status==="retained" ? `本轮未能读取，沿用 ${localTime(feed.lastSuccessAt)} 的数据` : "暂未采集成功"}</li>)}</ul></details>
  </section>;
}
