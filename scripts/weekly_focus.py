"""Deterministic whole-week editorial ranking, shared by rolling and final editions."""
import re
from datetime import timedelta
from urllib.parse import urlsplit
from editorial_analysis import reject, TECH, HAN, ARABIC
from news_quality import reason

TOPICS = {
    "友商": re.compile(r"中兴|诺基亚|爱立信|三星|华为|Gartner|ZTE|Nokia|Ericsson|Samsung|Huawei|竞争对手|友商",re.I),
    "运营商": re.compile(r"运营商|Alfa|touch|漫游|5G|FTTH|IXP|通信|光纤|电信|宽带|网络|互联网|Asiacell|Zain|Orange|Korek|Umniah|Ogero|telecom|broadband|fiber|fibre|اتصالات|انترنت",re.I),
    "政治": re.compile(r"政府|总理|总统|巴黎|内阁|议会|总理|总统|部长|外交|大使馆|监管|司法|政策|法案|法规|选举|制裁|边境|停火|cabinet|parliament|prime minister|government|regulat|election|sanction|border|سياسة|الحكومة|البرلمان|مجلس الوزراء|الرئيس|رئيس|مجلس النواب|وزير|الوزارة|الانتخابات|سياسي|اتفاقية",re.I),
    "经济": re.compile(r"央行|银行|融资|经济|工业|汇率|财政|预算|融资|金融|投资|贸易|石油|油气|GDP|经济|重建|债务|支付|通胀|增长|central bank|econom|budget|invest|oil|trade|debt|finance|inflation|الاقتصاد|النفط|الاستثمار|الموازنة|التمويل|المصرف|مصرف|إعادة الإعمار|الصناعة|التجارة|أسعار",re.I),
}
IMPACT = re.compile(r"启用|上线|签署|批准|发布|收购|升级|扩展|预算|融资|监管|授标|招标|采购|改革|增长|下降|重建|价格|对接|实施|协议|launch|award|contract|acqui|deploy|expan|approv|budget|invest|reform|agreement|regulat",re.I)
ROUTINE = re.compile(r"表彰|退休|接待.*代表团|礼节|慰问|祝贺|ceremony|honou?r|congratulat|retire",re.I)

def topic(row):
    title = row.get("title","") + " " + row.get("originalTitle","")
    if row.get("country")=="GLOBAL" or TOPICS["友商"].search(title):return "友商"
    for key in ("运营商","经济","政治"):
        if TOPICS[key].search(title):return key
    return "ICT与行业"

def relevant(text):
    return bool(TECH.search(text) or any(p.search(text) for p in TOPICS.values()))

def key_url(url):
    u=urlsplit(url)
    # Keep query string (often the source article ID), remove fragments only.
    return (u.netloc.lower(),u.path.rstrip("/"),u.query)

def score(row):
    t=row.get("title","")+" "+row.get("originalTitle","")
    if ROUTINE.search(t):return -1
    a=row.get("analysis") or {}
    if not relevant(t) and not a:return -1
    return (5 if topic(row)=="运营商" else 3) + (5 if IMPACT.search(t) else 0) + (8 if a.get("basis")=="来源正文" else 1 if a else 0) + (2 if row.get("kind") in ("官方披露","官方社媒") else 0) + (2 if row.get("summaryZh") else 0)

def ranked(rows, limit=12):
    """Review *all* eligible rows, not just newest or a fixed two per country."""
    ordered=sorted((r for r in rows if r.get("title") and HAN.search(r["title"]) and not ARABIC.search(r["title"]) and not reject(r) and not reason(r) and score(r)>=0),
                   key=lambda r:(score(r),r["date"],r["url"]),reverse=True)
    unique=[]; urls=set(); titles=set()
    for r in ordered:
        url=key_url(r["url"]); title=re.sub(r"[\W_]", "",r["title"].casefold())
        if url in urls or title in titles:continue
        urls.add(url);titles.add(title);unique.append(r)
    # At least one significant item of each available focus category, then fill
    # from the full importance ranking. No routine padding if news is sparse.
    chosen=[]; seen=set()
    for category in ("运营商","政治","经济","友商","ICT与行业"):
        r=next((r for r in unique if topic(r)==category),None)
        if r and len(chosen)<limit:chosen.append(r);seen.add(r["url"])
    for r in unique:
        if len(chosen)>=limit:break
        if r["url"] not in seen:chosen.append(r);seen.add(r["url"])
    return [{**r,"focusCategory":topic(r)} for r in sorted(chosen,key=lambda r:(score(r),r["date"],r["url"]),reverse=True)]

def current_focus(days, as_of):
    start=as_of-timedelta(days=as_of.weekday())
    year,week,_=start.isocalendar()
    rows=[r for day,d in days.items() if start.isoformat()<=day<=as_of.isoformat()
          for r in d.get("items",[]) if r.get("date")==day]
    return {"issue":f"{year}-W{week:02d}","start":start.isoformat(),"end":(start+timedelta(days=6)).isoformat(),
            "asOf":as_of.isoformat(),"highlights":ranked(rows)}
