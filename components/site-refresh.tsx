"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Database, RefreshCw } from "lucide-react";
import published from "@/public/data/site-refresh.json";

const pageLabels = {
  home: "情报总览", briefings: "双周简报", macro: "国家宏观总览", profile: "国家画像",
  customers: "客户洞察", competitors: "友商洞察", compliance: "合规与营商", people: "政府人员",
  sources: "社媒信源", archive: "历史归档",
} as const;
type Page = keyof typeof pageLabels;
export function siteRefreshPage(pathname: string | null): Page | undefined {
  const key = pathname?.split("/").filter(Boolean).at(-1) ?? "home";
  if (key === "levant-ict-briefing") return "home";
  return Object.prototype.hasOwnProperty.call(pageLabels, key) ? key as Page : undefined;
}
const statusLabels = { ok: "检查完成", partial: "部分信源未确认", unavailable: "本轮未能完成", edition: "按期发布", "not-checked": "暂未检查" } as const;
type PageCheck = { checkedAt: string | null; status: keyof typeof statusLabels; note: string };
type Snapshot = { schema: 1; checkedAt: string | null; pages: Partial<Record<Page, PageCheck>> };
const validTime = (value: unknown): value is string => typeof value === "string" && /^\d{4}-\d{2}-\d{2}T/.test(value) && Number.isFinite(Date.parse(value));
function parseSnapshot(value: unknown): Snapshot {
  const raw = value as { schema?: unknown; checkedAt?: unknown; pages?: Record<string, Partial<PageCheck> | null> } | null;
  if (!raw || raw.schema !== 1 || (raw.checkedAt !== null && !validTime(raw.checkedAt)) || !raw.pages || typeof raw.pages !== "object" || Array.isArray(raw.pages)) throw Error("invalid site refresh data");
  const pages: Snapshot["pages"] = {};
  for (const item of Object.keys(pageLabels) as Page[]) {
    const row = raw.pages[item];
    if (!row || (row.checkedAt !== null && !validTime(row.checkedAt)) || typeof row.note !== "string" || typeof row.status !== "string" || !Object.prototype.hasOwnProperty.call(statusLabels, row.status)) continue;
    pages[item] = { status: row.status, checkedAt: row.checkedAt, note: row.note };
  }
  return { schema: 1, checkedAt: raw.checkedAt, pages };
}
const bundled = parseSnapshot(published);
const baghdad = new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Baghdad", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
type RefreshState = { snapshot: Snapshot | null; busy: boolean; error: boolean; reload: () => Promise<void> };
const SiteRefresh = createContext<RefreshState>({ snapshot: null, busy: false, error: false, reload: async () => {} });

export function SiteRefreshProvider({ children }: { children: React.ReactNode }) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(bundled);
  const [busy, setBusy] = useState(false), [error, setError] = useState(false);
  const active = useRef(false);
  const reload = useCallback(async () => {
    if (active.current) return;
    active.current = true; setBusy(true);
    try {
      // Next's home Link contains its real basePath. Resolve against it instead of guessing from the current page.
      const home = document.querySelector<HTMLAnchorElement>("a[data-site-refresh-home]")?.href;
      if (!home) throw Error("site root is missing");
      const root = new URL(home);
      if (!root.pathname.endsWith("/")) root.pathname += "/";
      if (root.origin !== location.origin) throw Error("unexpected site origin");
      const url = new URL("data/site-refresh.json", root);
      url.searchParams.set("check", String(Date.now()));
      const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(12000) });
      if (!response.ok) throw Error("site refresh fetch failed");
      const next = parseSnapshot(await response.json());
      // A new static deployment includes both the page data and the manifest. Reload
      // the document once per newer version so current badges never cover old content.
      if (next.checkedAt && Date.parse(next.checkedAt) > (Date.parse(bundled.checkedAt ?? "") || 0)) {
        const target = new URL(location.href);
        if (target.searchParams.get("_site") !== next.checkedAt) {
          target.searchParams.set("_site", next.checkedAt);
          location.replace(target.href);
          return;
        }
        throw Error("the CDN has not returned the matching page version");
      }
      setSnapshot(current => !current || (Date.parse(next.checkedAt ?? "") || 0) >= (Date.parse(current.checkedAt ?? "") || 0) ? next : current);
      setError(false);
    } catch { setError(true); }
    finally { active.current = false; setBusy(false); }
  }, []);
  useEffect(() => {
    const visible = () => { if (!document.hidden) void reload(); };
    visible();
    document.addEventListener("visibilitychange", visible);
    const timer = window.setInterval(visible, 15 * 60000);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", visible); };
  }, [reload]);
  return <SiteRefresh.Provider value={{ snapshot, busy, error, reload }}>{children}</SiteRefresh.Provider>;
}

export function SiteRefreshStatus({ page, className }: { page: Page; className?: string }) {
  const { snapshot, busy, error, reload } = useContext(SiteRefresh);
  const checked = snapshot?.pages[page];
  // A site-level run time is never substituted for the date a specific page was checked.
  const pageTime = checked?.checkedAt;
  return <div className={className} aria-label={pageLabels[page] + "的后台巡检"} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 8px", fontSize: 11, color: "#567086", marginBlockEnd: className ? undefined : 10 }}>
    <Database size={14} aria-hidden="true"/>
    <span role="status">后台巡检：{pageTime ? <time dateTime={pageTime}>{baghdad.format(new Date(pageTime))}（巴格达）</time> : busy && !snapshot ? "读取中…" : "暂无本页检查时间"}{checked ? " · " + statusLabels[checked.status] : ""}</span>
    <button type="button" className="button secondary" style={{ padding: "3px 6px", fontSize: 11, lineHeight: 1.4, minHeight: 26 }} disabled={busy} onClick={() => void reload()}><RefreshCw size={12} aria-hidden="true"/>检查新版本</button>
    {checked?.note && <details style={{ maxWidth: "100%" }}><summary>口径</summary><div style={{ maxWidth: "min(420px, 100%)", overflowWrap: "anywhere" }}>{checked.note}</div></details>}
    {error && <small role="status">{snapshot ? "暂未读到新状态，仍显示上次结果。" : "暂时读不到后台状态。"}</small>}
  </div>;
}
