import { Radio, ExternalLink, CheckCircle2, ShieldCheck } from "lucide-react";
import { Badge, Card } from "@/components/ui";
import sources from "@/data/sources.json";

const timeLabel = (stamp?: string | null) => stamp && Number.isFinite(Date.parse(stamp))
  ? new Intl.DateTimeFormat("zh-CN", {timeZone:"Asia/Baghdad",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date(stamp)) : "未记录";

export default function SourcesPage() {
  const verified = sources.filter(s => s.identityStatus === "confirmed").length;
  const telegram = sources.filter(s => s.platform === "Telegram");
  const healthy = telegram.filter(s => s.collectionStatus === "ok").length;
  const lastIdentity = sources.map(s=>s.identityCheckedAt).filter(Boolean).sort().at(-1);
  const lastCollection = telegram.map(s=>s.collectionCheckedAt).filter(Boolean).sort().at(-1);
  return <>
    <div className="hero">
      <div><div className="eyebrow">Source Operations</div><h1>政府与监管社媒信源</h1><p>账号归属与采集能力分别核对；平台返回错误，不等于账号停用或没有发帖。</p></div>
      <Badge tone="green"><CheckCircle2 size={11}/> 账号复核 {timeLabel(lastIdentity)}（巴格达）</Badge>
    </div>
    <div className="grid kpi-grid">
      <Card className="card-pad"><div className="kpi-label">本轮复核账号归属</div><div className="kpi-value">{verified}/{sources.length}</div><div className="kpi-note">有官网或机构发布的账号证据</div></Card>
      <Card className="card-pad"><div className="kpi-label">仅链接展示</div><div className="kpi-value">{sources.length-telegram.length}</div><div className="kpi-note">X · Facebook · LinkedIn，不统计发帖</div></Card>
      <Card className="card-pad"><div className="kpi-label">Telegram 预览可采集</div><div className="kpi-value">{healthy}/{telegram.length}</div><div className="kpi-note">最近尝试：{timeLabel(lastCollection)}（巴格达）</div></Card>
    </div>
    <Card className="table-card"><div className="table-wrap"><table className="data-table">
      <thead><tr><th>账号归属</th><th>国家</th><th>类型</th><th>机构／人员</th><th>平台入口及证据</th><th>层级</th><th>采集状态／近14天</th></tr></thead>
      <tbody>{sources.map(s => <tr key={s.id}>
        <td><Badge tone={s.identityStatus === "confirmed" ? "green" : "amber"}><ShieldCheck size={10}/> {s.identityStatus === "confirmed" ? "本轮已复核" : s.identityStatus==="retained" ? "保留已核验证据" : "本轮未复证"}</Badge></td>
        <td>{s.country}</td><td>{s.category}</td>
        <td><strong>{s.name}</strong><div className="section-sub" style={{marginTop:3}}>{s.owner}{("currentOfficeholder" in s)&&s.currentOfficeholder ? ` · ${s.currentOfficeholder}` : ""}</div></td>
        <td><a className="social-link" href={s.url} target="_blank" rel="noreferrer"><Radio size={10}/>{s.platform} · @{s.handle}<ExternalLink size={9}/></a>
          <div className="section-sub" style={{marginTop:4}}>{(s.identityStatus === "confirmed" || s.identityStatus==="retained") && s.identityEvidence
            ? <a href={s.identityEvidence} target="_blank" rel="noreferrer">{s.identityStatus==="retained"?"上次官方佐证："+timeLabel(s.lastIdentityProofAt):s.identityNote || "本轮官方账号佐证"} <ExternalLink size={9} style={{display:"inline"}}/></a>
            : <span title={s.verifiedBy}>{s.identityStatus==="not_linked"?"本轮官网未找到该链接":"暂未取得新的账号归属佐证"}</span>}</div></td>
        <td><Badge tone={s.tier === "T1" ? "red" : "default"}>{s.tier}</Badge></td>
        <td>{s.collectionMode === "link" ? "仅提供入口，不自动采集" : s.collectionStatus === "ok" && typeof s.posts14d === "number"
          ? `${s.posts14d} 条（公开预览）`
          : <><Badge tone="amber">未采到</Badge><div className="section-sub">{s.collectionNote || "等待公开采集"}</div></>}</td>
      </tr>)}</tbody>
    </table></div></Card>
  </>;
}
