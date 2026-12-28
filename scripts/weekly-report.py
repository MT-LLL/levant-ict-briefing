#!/usr/bin/env python3
"""Date-based daily intelligence ledger and immutable last-completed-week report."""
import argparse
import html
import importlib.util
import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from editorial_analysis import reject, enrich, normalize, translate_source_summaries
from weekly_focus import current_focus, ranked, relevant
from news_quality import reason, sanitize, event_rows, normalize_role_title, START

ROOT = Path(__file__).resolve().parents[1]
BAGHDAD = ZoneInfo("Asia/Baghdad")
LEDGER = ROOT / "public/data/daily-intelligence.json"
CN = {"IQ":"伊拉克","JO":"约旦","LB":"黎巴嫩","GLOBAL":"全球/友商"}
MARKETS = {"伊拉克":"IQ","约旦":"JO","黎巴嫩":"LB","IQ":"IQ","JO":"JO","LB":"LB","GLOBAL":"GLOBAL"}
KEY = re.compile(r"telecom|\b5g\b|internet|broadband|fiber|fibre|digital|cyber|data.center|cloud|network|spectrum|technology|tender|procurement|investment|oil|gas|port|electric|اتصال|انترنت|إنترنت|رقمي|سيبراني|شبكة|ألياف|استثمار|مناقصة|نفط|طاقة|电信|通信|互联网|宽带|光纤|数字|网络|数据中心|云计算|招标|采购|投资|石油|油气|港口|能源|电力|人工智能",re.I)
SPEC = importlib.util.spec_from_file_location("localization", ROOT/"scripts/localize-insights.py")
LOC = importlib.util.module_from_spec(SPEC)
# Imported only when translation is requested; CLI test/render does not access the API.
def localizer():
    SPEC.loader.exec_module(LOC)
    return LOC

def read(path, default=None):
    try:return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError):return default

def write(path, value):
    path = Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(path)

def today(): return datetime.now(BAGHDAD).date()
def publication_date(value):
    if not isinstance(value,str):return None
    try:
        if len(value)==10:return date.fromisoformat(value)
        stamp=datetime.fromisoformat(value.replace("Z","+00:00"))
        return stamp.astimezone(BAGHDAD).date() if stamp.tzinfo else None
    except ValueError:return None

def closed_week(as_of):
    start=as_of-timedelta(days=as_of.weekday()+7)
    end=start+timedelta(days=6)
    y,w,_=start.isocalendar()
    return start,end,f"{y}-W{w:02d}"

def safe_url(value):
    if not isinstance(value,str):return False
    try:
        u=urlsplit(value);return u.scheme in ("http","https") and bool(u.hostname) and not u.username and not u.password
    except ValueError:return False

def clean(s):return " ".join(str(s or "").split())
def is_zh(s):return bool(re.search(r"[\u3400-\u9fff]",s or "")) and not re.search(r"[\u0600-\u06ff\ufffd]",s or "")

def candidates(as_of, body_by_url=None):
    newest={}
    def add(day,country,source,url,title,zh,kind,summary=None,extra=None):
        pub=publication_date(day); country=MARKETS.get(str(country or "").upper(),MARKETS.get(country))
        if not pub or not as_of-timedelta(days=90)<=pub<=as_of or not country or not safe_url(url) or not clean(title):return
        row={"date":pub.isoformat(),"country":country,"source":clean(source),"url":url,"originalTitle":clean(title),"title":clean(zh) if is_zh(zh) else "","kind":kind}
        if extra:
            for k in ("dateVerified","fromFeed","feedPublishedAt","eventId","supportingSources"):
                if k in extra:row[k]=extra[k]
        if is_zh(summary):row["summaryZh"]=clean(summary)[:500]
        if reject(row) and not reason(row):return
        previous=newest.get(url)
        if not previous or (not previous["title"] and row["title"]):newest[url]=row
    insight=read(ROOT/"public/data/insights-refresh.json",{}) or {}
    for group,rows in insight.get("groups",{}).items():
        for row in rows:
            country=row.get("country")
            if country not in ("IQ","JO","LB"):
                if group!="competitors":continue
                country="GLOBAL"
            add(row.get("date"),country,row.get("publisher"),row.get("url"),row.get("title"),row.get("titleZh"),"官方披露",row.get("summaryZh"))
    for row in read(ROOT/"config/social-signals.json",[]) or []:
        add(row.get("date"),row.get("country"),row.get("account"),row.get("url"),row.get("title"),row.get("title"),"官方社媒",row.get("summary"))
    # A daily final collection sees recent articles; existing saved files recover missing days.
    for path in sorted((ROOT/"data/raw").glob("20??-??-??.json"))[-16:]:
        d=read(path,{}) or {}
        for row in d.get("items",[]):
            title=clean(row.get("title"))
            if not relevant(title) or re.search(r"Lebanon County|Lebanon, (?:PA|NH|TN)|Lebanon High School|Jordan (?:Brand|Sneakers)|NBA|football",title,re.I):continue
            add(row.get("date"),row.get("country"),row.get("source"),row.get("url"),title,row.get("title_zh") or (title if is_zh(title) else ""),"社媒" if row.get("platform")=="Telegram" else "官方披露" if row.get("platform")=="Official" else "新闻",row.get("summary_zh") or (row.get("text") if is_zh(row.get("text")) else None),row)
            if body_by_url is not None and row.get("url") in newest and row.get("text"):body_by_url[row["url"]]=clean(row["text"])[:1800]
    for seed in read(ROOT/"config/daily-editorial-seed.json",[]) or []:
        pub=publication_date(seed.get("date"))
        if pub and as_of-timedelta(days=90)<=pub<=as_of and safe_url(seed.get("url")) and is_zh(seed.get("title")):
            a=normalize(seed.get("analysis"),"来源正文","编辑核验研判")
            if a or is_zh(seed.get("summaryZh")):
                newest[seed["url"]]={**seed,"dateVerified":True,**({"analysis":a} if a else {})}
    return newest

def translate(rows,offline=False,as_of=None,final_week=False):
    pending=[r for r in rows if not r["title"]]
    if as_of is not None:
        if final_week:
            start,end,_=closed_week(as_of)
            pending=[r for r in pending if start.isoformat()<=r["date"]<=end.isoformat()]
        else:
            start=as_of-timedelta(days=as_of.weekday())
            pending.sort(key=lambda r:(r["date"]>=start.isoformat(),r["date"]),reverse=True)
    if offline or not pending:return
    loc=localizer()
    base=(os.getenv("LLM_BASE_URL") or "https://api.moonshot.cn/v1").rstrip("/")
    u=urlsplit(base);key=os.getenv("LLM_API_KEY")
    if not key or u.scheme!="https" or u.hostname not in {"api.moonshot.cn","api.moonshot.ai"} or u.username or u.query or u.fragment:return
    seed=read(ROOT/"config/insights-zh-seed.json",{}) or {}
    for r in pending:
        if loc.valid(seed.get(r["originalTitle"])):r["title"]=seed[r["originalTitle"]]
    pending=[r for r in pending if not r["title"]]
    from hashlib import sha256
    # Prioritize latest, limit daily API usage.
    pending.sort(key=lambda r:r["date"],reverse=True)
    for i in range(0,min(90 if final_week else 60,len(pending)),15):
        chunk=pending[i:i+15]; payload=[{"id":sha256(r["originalTitle"].encode()).hexdigest()[:16],"title":r["originalTitle"]} for r in chunk]
        try:
            labels=loc.request_batch(payload,key,base,os.getenv("LLM_MODEL") or "kimi-k3")
        except Exception:
            print("Headline translation incomplete; original retained for retry; no untranslated headline published.")
            break
        for r in chunk:
            if loc.valid(labels.get(r["originalTitle"])):r["title"]=labels[r["originalTitle"]]

def daily_metrics():
    m=read(ROOT/"public/data/macro-markets.json",{}) or {}; result=[]
    def field(label,reading,val,unit,source,status):
        if reading and val is not None and safe_url(source):result.append({"label":label,"date":reading,"value":val,"unit":unit,"url":source,"status":status or "未核验"})
    for k,r in m.get("energy",{}).items():
        if r.get("rows"):
            day,val=r["rows"][-1];field({"brent":"布伦特","gas":"亨利港天然气"}.get(k,k),day,val,r.get("unit"),r.get("source"),r.get("status"))
    for k,r in m.get("fx",{}).items():
        field(k+"/USD",r.get("date"),r.get("value"),"每1美元兑本币",r.get("source"),r.get("status"))
    return result

def observed_metrics(days,as_of):
    market=read(ROOT/"public/data/macro-markets.json",{}) or {}
    history=[*[(k,r) for k,r in market.get("energy",{}).items()],
             *[(k,r) for k,r in market.get("fxHistory",{}).items()]]
    labels={"brent":"布伦特","gas":"亨利港天然气","IQD":"IQD/USD","JOD":"JOD/USD 低值","LBP":"LBP/USD","CNY":"CNY/USD（ECB 交叉参考）"}
    cutoff=(as_of-timedelta(days=90)).isoformat()
    for k,row in history:
        if not safe_url(row.get("source")):continue
        for day,value in row.get("rows",[]):
            if not cutoff<=day<=as_of.isoformat() or value is None:continue
            v=days.setdefault(day,{"items":[]});obs=v.setdefault("observations",[])
            obs[:]=[o for o in obs if o["label"]!=labels.get(k,k)]
            obs.append({"label":labels.get(k,k),"date":day,"value":value,"unit":row.get("unit",""),"url":row["source"],"status":"官方历史观测"})
        if k=="JOD":
            for day,value in row.get("secondaryRows",[]):
                if not cutoff<=day<=as_of.isoformat() or value is None:continue
                v=days.setdefault(day,{"items":[]});obs=v.setdefault("observations",[])
                obs[:]=[o for o in obs if o["label"]!="JOD/USD 高值"]
                obs.append({"label":"JOD/USD 高值","date":day,"value":value,"unit":row.get("unit",""),"url":row["source"],"status":"官方历史观测"})

def update_daily(as_of,offline=False,record_snapshot=True):
    previous=read(LEDGER,{"schema":1,"days":{}})
    days={k:v for k,v in previous.get("days",{}).items() if k>= (as_of-timedelta(days=90)).isoformat()}
    all_old={r["url"]:r for v in days.values() for r in v.get("items",[])}
    body_by_url={}
    new=candidates(as_of,body_by_url)
    for url,r in new.items():
        old=all_old.get(url,{})
        if not r["title"] and old.get("title"):r["title"]=old["title"]
        if not r.get("summaryZh") and old.get("summaryZh") and r.get("date")==old.get("date"):r["summaryZh"]=old["summaryZh"]
        if not r.get("analysis") and old.get("analysis") and all(r.get(k)==old.get(k) for k in ("date","title","originalTitle")):r["analysis"]=old["analysis"]
    all_old.update(new)
    cleaned,removed=sanitize([r for r in all_old.values() if r["date"]<=as_of.isoformat() and (not reject(r) or reason(r))],as_of)
    # Retain unresolved source evidence for review, not in displayed/translated rows.
    quarantine={r["url"]:r for r in previous.get("quarantine",[]) if r.get("date","")>=(as_of-timedelta(days=90)).isoformat()}
    quarantine.update({r["url"]:r for r in removed})
    for r in cleaned:quarantine.pop(r["url"],None)
    translate(cleaned,offline,as_of,final_week=not record_snapshot)
    # Fresh translations must pass the same narrow role correction as retained titles.
    cleaned=[normalize_role_title(r) for r in cleaned]
    cleaned=event_rows([r for r in cleaned if r["date"]>=START]) + [r for r in cleaned if r["date"]<START]
    for v in days.values():v["items"]=[]
    for r in cleaned:
        if reject(r) or r["date"]<(as_of-timedelta(days=90)).isoformat() or r["date"]>as_of.isoformat():continue
        days.setdefault(r["date"],{"items":[]})["items"].append(r)
    for r in quarantine.values():
        if r.get("date") and r["date"]<=as_of.isoformat():days.setdefault(r["date"],{"items":[]})
    for d,v in days.items():v["quarantinedCount"]=sum(r.get("date")==d for r in quarantine.values())
    for v in days.values():v["items"].sort(key=lambda r:(r["kind"]!="官方披露",r["country"],r["url"]))
    if record_snapshot:
        manifest=read(ROOT/"public/data/site-refresh.json",{}) or {}
        checked=manifest.get("checkedAt")
        if publication_date(checked)==as_of:
            raw=read(ROOT/"data/raw"/f"{as_of}.json",{}) or {}
            health=read(ROOT/"data/raw"/f"health-{as_of}.json",[]) or []
            sources=manifest.get("sources",{})
            days.setdefault(as_of.isoformat(),{"items":[]}).update({"checkedAt":checked,"metrics":daily_metrics(),
              "checks":[{"label":k,"status":v.get("status"),"note":v.get("note")} for k,v in sources.items()],
              "newsCollectedAt":raw.get("collectedAt"),"newsSourcesOk":sum(h.get("status")=="ok" for h in health),"newsSourcesTotal":len(health)})
    enrich(days,as_of,offline,body_by_url,final_week=not record_snapshot)
    translate_source_summaries(days,as_of,offline,body_by_url,final_week=not record_snapshot)
    observed_metrics(days,as_of)
    doc={"schema":1,"updatedAt":datetime.now(BAGHDAD).isoformat(timespec="seconds"),"days":dict(sorted(days.items(),reverse=True)), "currentFocus":current_focus(days,as_of),"quarantine":list(quarantine.values())[-3000:]}
    write(LEDGER,doc);return doc

def visible(day):
    return [r for r in day.get("items",[]) if is_zh(r.get("title")) and not reject(r) and not reason(r)]

def make_report(doc,as_of):
    start,end,issue=closed_week(as_of)
    blocks=[]
    for n in range(7):
        day=(start+timedelta(days=n)).isoformat();d=doc.get("days",{}).get(day,{})
        rows=[r for r in visible(d) if r.get("date")==day]
        blocks.append({"date":day,"checkedAt":d.get("checkedAt"),"metrics":d.get("metrics",[]),"observations":d.get("observations",[]),"checks":d.get("checks",[]),
          "items":rows,"quarantinedCount":d.get("quarantinedCount",0),"pending":sum(not is_zh(r.get("title")) for r in d.get("items",[]) if not reject(r) and not reason(r)),"newsCollectedAt":d.get("newsCollectedAt")})
    # Defense in depth: identical events cannot reappear in full daily email.
    if start.isoformat()>=START:
        cleaned=event_rows([r for d in blocks for r in d["items"]])
        for d in blocks:d["items"]=[r for r in cleaned if r["date"]==d["date"]]
    allrows=[r for d in blocks for r in d["items"]]
    # URLs deduplicated in daily ledger; weekly analysis is limited to dated, translated evidence.
    if not allrows:raise SystemExit("No verified Chinese material from the completed week; no edition or email generated.")
    counts={k:sum(r["country"]==k for r in allrows) for k in ("IQ","JO","LB")}
    summary=[f"{start} 至 {end} 共收录 {len(allrows)} 条已译中文动态。伊拉克 {counts['IQ']} 条、约旦 {counts['JO']} 条、黎巴嫩 {counts['LB']} 条；全球友商 {sum(r['country']=='GLOBAL' for r in allrows)} 条。",
      f"七天中 {sum(bool(d['checkedAt']) for d in blocks)} 天留有完整网站巡检记录；未核验日期不代表没有事件。待译 {sum(d['pending'] for d in blocks)} 条、原始日期或国别待核验等排除素材 {sum(d.get('quarantinedCount',0) for d in blocks)} 条不计入正文。"]
    highlights=ranked(allrows)
    for category in ("运营商","政治","经济","友商","ICT与行业"):
        selected=[r for r in highlights if r["focusCategory"]==category]
        if selected:
            a=selected[0].get("analysis") or {}
            summary.append(category+"：本期优先关注 "+str(len(selected))+" 项关键动态。")
            if a.get("outlook"):summary.append(category+" · 重点趋势预判："+a["outlook"])
    countries={}
    for k in ("IQ","JO","LB"):
        sections=[]
        for d in blocks:
            items=[{"title":r["title"],"date":r["date"],"badge":r["kind"],"text":r["source"],"detail":"","opportunity":"","links":[{"label":"查看原文","url":r["url"]}]} for r in d["items"] if r["country"]==k]
            if items:sections.append({"category":d["date"],"items":items})
        countries[k.lower()]={"name":CN[k],"sections":sections}
    return {"schema":1,"issue":issue,"period":f"{start} 至 {end}（巴格达时间）","start":start.isoformat(),"end":end.isoformat(),
      "generated":as_of.isoformat(),"sourceFile":issue+".html","summary":summary,"highlights":highlights,"days":blocks,"countries":countries,
      "stats":{"news":len(allrows),"opportunities":sum(bool(re.search(r"招标|采购|征求报价|投标|招募供应商",r["title"])) for r in allrows),"telegram":sum("社媒" in r["kind"] for r in allrows),"countryCounts":{k.lower():v for k,v in counts.items()}}}

def render(report):
    e=lambda s:html.escape(str(s or ""),quote=True)
    def link(row):return f'<a href="{e(row["url"])}" target="_blank" rel="noopener noreferrer">原文</a>'+ "".join(f' · <a href="{e(i["url"])}" target="_blank" rel="noopener noreferrer">{e(i.get("source","补充信源"))}</a>' for i in row.get("supportingSources",[]) if safe_url(i.get("url")))
    def news(r,include_analysis=True,include_summary=True):
        a=r.get("analysis") if include_analysis else None
        details=""
        if a:
            labels={"facts":"新闻事实","impact":"对我们的启示","outlook":"趋势预判","watch":"跟踪建议"}
            details=f'<div class="analysis"><small>{e(a["sector"])} · {e(a["origin"])} · 证据：{e(a["basis"])}</small>'+''.join(f'<p><b>{label}：</b>{e(a.get(key))}</p>' for key,label in labels.items())+'</div>'
        if include_summary and not a:
            source_analysis=r.get("analysis") or {}
            source_summary=r.get("summaryZh") or (source_analysis.get("facts") if source_analysis.get("basis")=="来源正文" else "")
            if source_summary:details=f'<p>{e(source_summary)}</p>' 
        return f'<li><b>{e(r["title"])}</b><small>{e(CN.get(r["country"],r["country"]))} · {e(r["source"])} · {e(r["kind"])} · {link(r)}</small>{details}</li>'
    days=""
    data_days=""
    featured={r["url"] for r in report["highlights"]}
    for n,d in enumerate(report["days"]):
        ms="".join(f'<li>{e(m["label"])}：{e(m["value"])} {e(m["unit"])} <small>观测日 {e(m["date"])} · {e(m["status"])} · {link(m)}</small></li>' for m in d["metrics"])
        obs="".join(f'<li>{e(m["label"])}：{e(m["value"])} {e(m["unit"])} <small>{e(m["status"])} · {link(m)}</small></li>' for m in d.get("observations",[]))
        check="".join(f'<li>{e(c["label"])} · {e(c["status"])}：{e(c["note"])}</li>' for c in d.get("checks",[]))
        days+=f'<section id="day{n}"><h2>{e(d["date"])} · 周{"一二三四五六日"[n]}</h2><p>中文动态 {len(d["items"])} 条 · 待译 {d["pending"]} 条</p><h3>新闻与信息</h3><ul>{"".join(news(r,r["url"] not in featured) for r in d["items"]) or "<li>暂无经中文化的该日新闻；不代表没有事件。</li>"}</ul></section>'
        data_days+=f'<section><h3>{e(d["date"])} · 周{"一二三四五六日"[n]}</h3><p>巡检：{e(d["checkedAt"] or "无当日巡检记录（不代表无新闻）")}</p><h4>当天观测值（后来发布的官方历史数据也可补录）</h4><ul>{obs or "<li>暂无当天官方观测值。</li>"}</ul><h4>当日网站巡检快照</h4><ul>{ms or "<li>没有本日留存的数据快照。</li>"}</ul><details><summary>各信源检查结果</summary><ul>{check or "<li>没有记录。</li>"}</ul></details></section>'
    nav="".join(f'<a href="#day{n}">{e(d["date"][5:])}</a>' for n,d in enumerate(report["days"]))
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>黎凡特 ICT 周报 · {e(report["issue"])}</title><style>body{{font:15px/1.65 Arial,"Microsoft YaHei",sans-serif;background:#f4f7fb;color:#15324d;margin:0}}main{{max-width:980px;margin:auto;padding:20px}}header{{background:#123c65;color:white;border-radius:12px;padding:24px}}section{{background:white;border:1px solid #dfe8f3;border-radius:12px;padding:20px;margin:16px 0}}h1,h2,h3,h4{{line-height:1.25}}summary{{cursor:pointer;font-weight:700}}.data-appendix section{{background:#f8fafc;padding:14px}}a{{color:#185fa5}}nav a{{display:inline-block;background:#e5effa;border-radius:8px;padding:6px 12px;margin:4px}}li{{margin:9px 0}}.analysis{{border-left:3px solid #278089;background:#f2f8fa;padding:10px 14px;margin:9px 0}}.analysis p{{margin:5px 0}}small{{display:block;color:#567086}}footer{{color:#567086}}@media(max-width:600px){{main{{padding:9px}}section,header{{padding:14px}}}}</style></head><body><main><header><h1>黎凡特 ICT 周报 · {e(report["issue"])}</h1><p>{e(report["period"])} · 发布日期 {e(report["generated"])}</p><p>伊拉克 · 约旦 · 黎巴嫩</p></header><section><h2>本期总结</h2><ul>{"".join("<li>"+e(s)+"</li>" for s in report["summary"])}</ul><h3>关键动态及来源</h3><ul>{"".join(news(r) for r in report["highlights"])}</ul><nav aria-label="七天明细">{nav}</nav></section>{days}<section class="data-appendix"><details id="daily-data"><summary>展开日度数据附录：官方汇率、油气价格与巡检快照</summary><p>按七天日期查看当日观测及采集快照。</p>{data_days}</details></section><footer>动态数据按当时留存快照展示，观测日期与检查时间独立。新闻链接指向原始发布入口；未译内容不显示。</footer></main></body></html>'''

def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["daily","weekly","preview"]);p.add_argument("--offline",action="store_true");a=p.parse_args()
    as_of=today()
    if a.mode=="daily":update_daily(as_of,a.offline);return
    if a.mode=="preview":
        doc=read(LEDGER,{"days":{}});rep=make_report(doc,as_of);out=ROOT/"data"/"weekly-preview.html";out.write_text(render(rep),encoding="utf-8");print(out);return
    doc=update_daily(as_of,a.offline,record_snapshot=False)
    rep=make_report(doc,as_of);path=ROOT/"legacy"/"weekly"/(rep["issue"]+".json")
    if not path.exists():
        write(path,rep);path.with_suffix(".html").write_text(render(rep),encoding="utf-8")
    elif not path.with_suffix(".html").exists():raise SystemExit("Existing weekly JSON missing its immutable HTML; review before sending.")
    out=os.getenv("GITHUB_OUTPUT")
    if out:
        with open(out,"a") as f:f.write("issue="+rep["issue"]+"\n")
    print(rep["issue"])
if __name__=="__main__":main()
