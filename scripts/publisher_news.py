"""Bounded dated publisher collection; RSS discovery is not proof of publication date."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, urljoin
import re
from bs4 import BeautifulSoup
import requests
from pcm_news import parse_date as arabic_date

TZ=ZoneInfo("Asia/Baghdad")
UA={"User-Agent":"Mozilla/5.0"}
HOSTS={"www.petra.gov.jo","petra.gov.jo","ninanews.com","www.ninanews.com","www.ppa.gov.lb"}
RELEVANT=re.compile(r"telecom|5g|internet|broadband|fiber|fibre|digital|cyber|cloud|investment|stock exchange|social media|data cent|smart id|\bSSC updates app\b|investment|financing|budget|industrial estate|infrastructure|energy|oil|electric|اتصال|انترنت|إنترنت|رقمي|سيبراني|ألياف|شبك|الموازنة|تمويل|استثمار|نفط|طاقة|رادار|مطار|المياه",re.I)
LOCAL=re.compile(r"Jordan|Amman|Aqaba|Irbid|TRC|SSC|civil status|Petra|Kingdom|Orange|Zain|Umniah|Salt Industrial|government|Ministr",re.I)
def get(url):
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname not in HOSTS or u.username or u.password:raise ValueError("unsupported publisher")
    with requests.get(url,headers=UA,timeout=(4,9),allow_redirects=False,stream=True) as r:
        if r.status_code!=200:raise ValueError(f"HTTP {r.status_code}")
        raw=b""
        for chunk in r.iter_content(16384):
            raw+=chunk
            if len(raw)>(3000000 if u.hostname=="www.ppa.gov.lb" else 900000):raise ValueError("oversized response")
    return BeautifulSoup(raw,"html.parser")

def text(tag):return " ".join(tag.get_text(" ",strip=True).split()) if tag else ""
def petra_date(s):
    m=re.search(r"(\d{2})/(\d{2})/(20\d{2})",s)
    if not m:return None
    try:return date(int(m[3]),int(m[2]),int(m[1])).isoformat()
    except ValueError:return None
def petra_cards(soup,day):
    found={}
    for a in soup.select(".card-news .news-card-content a[href]"):
        title=text(a.select_one("h4"));d=petra_date(text(a.select_one(".card-date")))
        url=urljoin("https://www.petra.gov.jo",a["href"]);u=urlsplit(url)
        if d!=day or u.hostname not in HOSTS or not re.fullmatch(r"/en/news/[^/]+",u.path) or not RELEVANT.search(title) or not LOCAL.search(title):continue
        found[url]={"platform":"Official","source":"约旦通讯社 Petra","country":"jo","url":url,"date":d,"title":title,"text":"","dateVerified":True}
    return list(found.values())
def petra_day(day):
    url=f"https://www.petra.gov.jo/en/news/search/news_week/{day}"
    soup=get(url)
    if not soup.select(".card-news .card-date"):raise ValueError("no dated archive cards")
    return petra_cards(soup,day)
def article(row):
    soup=get(row["url"]);u=urlsplit(row["url"])
    if "petra.gov.jo" in u.hostname:
        root=soup.select_one(".news-inner-section")
        if root is None:raise ValueError("article not found")
        title=text(root.select_one("h1"));d=petra_date(text(root.select_one(".card-date-news")))
        body=text(root.select_one(".news-inner-content"))
    else:
        root=soup.select_one(".news-details-header")
        if root is None:raise ValueError("article not found")
        title=text(root.select_one("h3")); ds=text(root.select_one(".post-date"))
        d=arabic_date(re.sub(r"\s*,\s*"," ",ds))
        # Article-specific container; never use the unrelated page/feed text.
        body=text(root.parent.select_one(".post-content"))
    if not d or not title or (row.get("date") and d!=row["date"]):raise ValueError("publisher date mismatch")
    if row.get("title") and re.sub(r"\W+","",row["title"].casefold())!=re.sub(r"\W+","",title.casefold()):raise ValueError("publisher title mismatch")
    return {**row,"title":title,"date":d,"dateVerified":True,"text":body[:1800] if len(body)>=80 else ""}
def nina_index():
    soup=get("https://ninanews.com/website/")
    result={}
    for a in soup.select('a[href*="/website/News/Details?"]'):
        title=text(a)
        if not title or not RELEVANT.search(title):continue
        u=urlsplit(urljoin("https://ninanews.com",a["href"]))
        if u.hostname not in HOSTS or not re.fullmatch(r"/website/News/Details",u.path,re.I) or not re.fullmatch(r"key=\d+",u.query,re.I):continue
        url="https://ninanews.com/website/News/Details?Key="+u.query.split("=")[1]
        result.setdefault(url,{"platform":"Official","source":"伊拉克国家通讯社 NINA","country":"iq","url":url,"title":title})
    return list(result.values())[:14]
def collect(days):
    now=datetime.now(TZ).date();dts=[(now-timedelta(days=n)).isoformat() for n in range(min(days,8))]
    health=[];rows=[]
    def directory(day):
        try:return petra_day(day),None
        except Exception as e:return [],str(e)
    with ThreadPoolExecutor(max_workers=6) as pool:
        results=list(pool.map(directory,dts))
    rows=[x for rs,e in results for x in rs]
    health.append({"source":"official:petra.gov.jo:dated-archive","status":"partial" if any(e for rs,e in results) else "ok","count":len(rows),"daysChecked":sum(not e for rs,e in results),"daysRequested":len(dts)})
    # Limit body reads and distribute across days; directory date is independently verified.
    selected=[]
    queues={d:[r for r in rows if r["date"]==d] for d in dts}
    while len(selected)<24 and any(queues.values()):
        for d in dts:
            if queues[d] and len(selected)<24:selected.append(queues[d].pop(0))
    try:nina=nina_index()
    except Exception:nina=[];health.append({"source":"official:ninanews.com:index","status":"error","count":0})
    def checked(r):
        try:return article(r)
        except Exception:return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        fetched=list(pool.map(checked,selected+nina))
    verified={x["url"]:x for x in fetched if x and dts[-1]<=x["date"]<=dts[0]}
    combined={r["url"]:r for r in rows};combined.update(verified)
    health.append({"source":"official:publisher-article-bodies","status":"partial" if not fetched or sum(bool(x and x.get("text")) for x in fetched)<len(fetched) else "ok","count":sum(bool(x and x.get("text")) for x in fetched),"attempted":len(fetched)})
    # Official Lebanese procurement registry. The index's last-edit date is NOT
    # the initial publication date: confirm from the individual record.
    try:
        procurement=[];errors=0
        for path,stage in (("/ar/tenders","tender"),("/ar/award-advanced-search","award")):
            listing=get("https://www.ppa.gov.lb"+path)
            found={}
            for tr in listing.select("tr"):
                a=tr.select_one('a[href*="/ar/tenders/details/"]')
                if not a:continue
                title=text(a);u=urlsplit(a["href"])
                if u.hostname!="www.ppa.gov.lb" or not re.search(r"/ar/tenders/details/\d+(?:/awards)?$",u.path):continue
                if not re.search(r"اتصالات|معلوماتية|برمج|نظام.*إلكتروني|مكونات شبكة|ألياف|سيبران|LTE|DWDM|PCS|Cloud|Software",title,re.I):continue
                found[a["href"]]=(title,stage)
            def detail(pair):
                url,(title,stage)=pair
                try:
                    page=get(url);fields={}
                    for tr in page.select("tr"):
                        tds=tr.find_all("td",recursive=False)
                        if len(tds)>=2:fields.setdefault(text(tds[0]).rstrip(" :"),text(tds[1]))
                    key="تاريخ نشر النتيجة" if stage=="award" else "تاريخ نشر الخطة"
                    stamp=fields.get(key,"");m=re.search(r"20\d{2}-\d{2}-\d{2}",stamp)
                    d=m[0] if m else arabic_date(stamp)
                    if not d or not dts[-1]<=d<=dts[0]:return None
                    body="؛ ".join(k+": "+v for k,v in fields.items() if v and any(x in k for x in ("موضوع الشراء","طريقة الشراء","الموعد النهائي لتقديم العروض","تاريخ نشر","تاريخ توقيع العقد","المورد الفائز","نهاية فترة التجميد","المبلغ","قيمة ضمان العرض")))
                    return {"platform":"Official","country":"lb","source":"黎巴嫩公共采购管理局 PPA","date":d,"dateVerified":True,"url":url,"title":title,"text":body[:1800]}
                except Exception:return None
            with ThreadPoolExecutor(max_workers=4) as pool:
                hits=list(pool.map(detail,list(found.items())[:6]))
            procurement.extend(r for r in hits if r)
        for r in procurement:combined.setdefault(r["url"],r)
        health.append({"source":"official:ppa.gov.lb:dated-procurement","status":"ok" if procurement else "partial","count":len(procurement)})
    except Exception as e:health.append({"source":"official:ppa.gov.lb","status":"error","error":str(e)})
    return list(combined.values()),health
