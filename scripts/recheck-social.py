"""Recheck institutional social links and Telegram previews without logging in."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
HOSTS = {
 "iq-moc":"https://moc.gov.iq/", "iq-sanad":"https://moc.gov.iq/",
 "iq-cmc":"https://cmc.iq/", "iq-itpc":"https://itpc.gov.iq/",
 "iq-pmo":"https://cabinet.iq/", "iq-mofa":"https://mofa.gov.iq/",
 "iq-mod":"https://mod.mil.iq/", "iq-moi":"https://moi.gov.iq/",
 "iq-mohe":"https://mohesr.gov.iq/", "iq-mof":"https://www.mof.gov.iq/", "iq-mop":"https://mop.gov.iq/",
 "jo-trc":"https://trc.gov.jo/", "jo-modee":"https://www.modee.gov.jo/",
 "jo-pm":"https://www.pm.gov.jo/", "jo-ytj":"https://www.modee.gov.jo/",
 "jo-mofa":"https://mfa.gov.jo/", "jo-moin":"https://www.moin.gov.jo/",
 "jo-nepco":"https://www.nepco.com.jo/", "lb-tra":"https://www.tra.gov.lb/",
 "lb-ogero":"https://www.ogero.gov.lb/", "lb-pm":"https://pcm.gov.lb/",
 "lb-moph":"https://www.moph.gov.lb/", "lb-mehe":"https://www.mehe.gov.lb/",
 "lb-moe":"https://www.moe.gov.lb/", "lb-moa":"https://agriculture.gov.lb/",
 "lb-moc":"https://culture.gov.lb/", "lb-mot":"https://mot.gov.lb/",
 "lb-idal":"https://investinlebanon.gov.lb/",
}
USER_AGENT="Levant ICT public source audit https://github.com/MT-LLL/levant-ict-briefing"
NOW=datetime.now(timezone.utc)
CHECKED=NOW.isoformat(timespec="seconds")

def host(url):return (urlsplit(url).hostname or "").lower().removeprefix("www.")

def request(url):
    with requests.get(url,headers={"User-Agent":USER_AGENT},timeout=(8,14),stream=True) as response:
        response.raise_for_status()
        if urlsplit(response.url).scheme!="https" or host(response.url)!=host(url):raise ValueError("unexpected redirect")
        size=0; parts=[]
        for chunk in response.iter_content(65536):
            size+=len(chunk)
            if size>3_000_000:raise ValueError("response too large")
            parts.append(chunk)
        return response.url,b"".join(parts)

def social_key(url):
    h=host(url); path=unquote(urlsplit(url).path).strip("/").lower()
    if h in {"x.com","twitter.com","mobile.twitter.com"}:return ("x",path.split("/")[0])
    if h in {"facebook.com","m.facebook.com","web.facebook.com","fb.com"}:
        id_=re.search(r"(?:^|&)id=(\d+)(?:&|$)",urlsplit(url).query)
        return ("fb",id_[1] if path=="profile.php" and id_ else path.split("/")[0])
    if h=="linkedin.com" and path.startswith("company/"):return ("li",path.split("/")[1])
    if h in {"t.me","telegram.me"}:
        path=path.removeprefix("s/")
        return ("tg",path.split("/")[0])
    return None

def office_links(url):
    try:
        origin,body=request(url)
        doc=BeautifulSoup(body,"html.parser")
        return "checked",{k for a in doc.select("a[href]") if (k:=social_key(urljoin(origin,a["href"])))}
    except (requests.RequestException,ValueError):return "site_unavailable",set()

def preview(handle):
    url=f"https://t.me/s/{handle}"
    try:
        origin,body=request(url)
        doc=BeautifulSoup(body,"html.parser")
        posts=doc.select("div.tgme_widget_message[data-post]")
        relevant=[tag for tag in posts if tag["data-post"].lower().startswith(handle.casefold()+"/")]
        profile=doc.select_one(".tgme_channel_info_header_username, .tgme_channel_info_header a[href]")
        if not relevant and not (profile and ("@"+handle.casefold()) in profile.get_text(" ",strip=True).casefold()):
            return {"collection":"unconfirmed","checkNote":"公开页未给出可确认的同名频道预览"}
        count=0
        for post in relevant:
            stamp=post.select_one("time[datetime]")
            if not stamp:continue
            try: published=datetime.fromisoformat(stamp["datetime"].replace("Z","+00:00"))
            except ValueError:continue
            if NOW-timedelta(days=14)<=published<=NOW and post.select_one(".tgme_widget_message_text"):count+=1
        return {"collection":"ok","count":count,"checkNote":"公开预览可读；仅统计预览窗口内近14天有文本的条目"}
    except requests.HTTPError as e:
        status=e.response.status_code
        return {"collection":"error","httpStatus":status,"checkNote":f"公开预览返回 HTTP {status}，未能自动采集"}
    except (requests.RequestException,ValueError):
        return {"collection":"error","checkNote":"公开预览访问失败或超时，未能自动采集"}

def main():
    sources=json.loads((ROOT/"config/sources.json").read_text())
    audit_file=ROOT/"config/social-audit.json"
    try: previous=json.loads(audit_file.read_text())
    except (OSError, ValueError): previous={"rows":{}}
    with ThreadPoolExecutor(max_workers=6) as pool:
        checks={url:pool.submit(office_links,url) for url in sorted(set(HOSTS.values()))}
        previews={s["id"]:pool.submit(preview,s["handle"]) for s in sources if s["platform"]=="Telegram"}
        result={}
        for s in sources:
            id_=s["id"]; url=HOSTS.get(id_.rsplit("-",1)[0])
            status,links=checks[url].result() if url else ("site_unavailable",set())
            key=social_key(s["url"])
            identity="confirmed" if key and key in links else ("not_linked" if status=="checked" else status)
            row={"identity":identity}
            if url:row["officialEvidence"]=url
            old=previous.get("rows",{}).get(id_,{})
            if identity=="confirmed":
                row["lastEvidenceAt"]=CHECKED
                row["verifiedProfile"]=s["url"]
            elif old.get("identity") in {"confirmed","retained"} and old.get("verifiedProfile",s["url"])==s["url"]:
                row.update(identity="retained",officialEvidence=old.get("officialEvidence"),
                           lastEvidenceAt=old.get("lastEvidenceAt") or previous.get("checkedAt"),
                           verifiedProfile=s["url"],verificationNote=old.get("verificationNote"))
            if id_ in previews:row.update(previews[id_].result())
            else:row["collection"]="link"
            result[id_]=row
            print(id_,identity,row["collection"],row.get("httpStatus"),row.get("count"))
    temp=audit_file.with_suffix(".tmp")
    temp.write_text(json.dumps({"checkedAt":CHECKED,"rows":result},ensure_ascii=False,indent=2)+"\n")
    temp.replace(audit_file)

if __name__=="__main__":main()
