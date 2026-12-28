"""Editorial quality gates shared by the rolling and final report."""
import re
from datetime import date
from urllib.parse import urlsplit,parse_qsl
from collections import defaultdict
from difflib import SequenceMatcher
import unicodedata

START="2026-12-21"  # do not reinterpret already published historical issues
def headline(row):
    t=str(row.get("originalTitle") or row.get("title") or "")
    source=str(row.get("source") or "")
    # RSS appends publisher name; never use it as geographic evidence.
    if source and t.casefold().endswith((" - "+source).casefold()):t=t[:-(len(source)+3)]
    return t.strip()

def host(row):
    try:return (urlsplit(row.get("url","")).hostname or "").lower().removeprefix("www.")
    except ValueError:return ""

def reason(row):
    if row.get("date","")<START:return ""
    h=host(row);title=headline(row);source=str(row.get("source",""))
    if h=="lebanonlocalnews.com" or re.search(r"\bLebanon Local(?: News)?\b",source,re.I) or re.search(r"\bOregon\b",title,re.I) and row.get("country")=="LB":return "国别不符"
    if h=="news.google.com" or row.get("fromFeed") and not row.get("dateVerified"):return "原始发布日期未核实（RSS发现日期不是新闻日期）"
    if h=="pcm.gov.lb" and (re.fullmatch(r"(?:رئيس مجلس الوزراء )?الدكتور نواف سلام[. ]*",title) or str(row.get("title","")).strip() in {"总理纳瓦夫·萨拉姆博士","总理纳瓦夫·萨拉姆"}):return "标题缺少事件"
    if row.get("url","").startswith("https://t.me/moheiq/15042"):return "后续报道已替代"
    return ""

def normalize(s):
    return "".join(c for c in unicodedata.normalize("NFKC",s).casefold() if c.isalnum())
def canonical_url(url):
    try:
        u=urlsplit(url);q=tuple(sorted((k.casefold(),v) for k,v in parse_qsl(u.query) if not k.lower().startswith(("utm_","fbclid","gclid"))))
        return (u.hostname.removeprefix("www."),u.path.rstrip("/"),q)
    except (ValueError,AttributeError):return url

def evidence_score(r):
    return (r.get("analysis",{}).get("origin")=="编辑核验研判",bool(r.get("summaryZh")),r.get("analysis",{}).get("basis")=="来源正文",r.get("kind")=="官方披露",bool(r.get("title")),-date.fromisoformat(r["date"]).toordinal())

def event_rows(rows):
    """Deduplicate current editorial rows across day buckets, preserving corroboration.
    Exact named events can carry a reviewed eventId; do not merge unrelated same-topic news."""
    groups=[];keys={}
    for r in sorted(rows,key=lambda x:(x["date"],x["url"])):
        norm=normalize(headline(r));zh=normalize(r.get("title",""))
        names=[("url",canonical_url(r["url"]))]
        if r.get("eventId"):names.append(("event",r["eventId"]))
        for t in (norm,zh):
            if len(t)>=12:names.append(("title",r["country"],t))
        match=next((keys[k] for k in names if k in keys),None)
        if match is None:
            # Nearly identical headlines from different publishers on the same date;
            # require long strings and extremely high overlap, preserve distinct updates.
            if len(norm)>=32:
                for i,g in enumerate(groups):
                    if r["country"]==g[0]["country"] and r["date"]==g[0]["date"]:
                        other=normalize(headline(g[0]))
                        if len(other)>=32 and SequenceMatcher(None,norm,other).ratio()>=.95:
                            match=i;break
        if match is None:match=len(groups);groups.append([])
        groups[match].append(r)
        for k in names:keys[k]=match
    result=[]
    for group in groups:
        winner=dict(max(group,key=evidence_score))
        others=[]
        seen={canonical_url(winner["url"])}
        for r in group:
            for item in [{"url":r["url"],"source":r.get("source","来源")},*r.get("supportingSources",[])]:
                k=canonical_url(item["url"])
                if k not in seen:seen.add(k);others.append(item)
        if others:winner["supportingSources"]=others[:8]
        result.append(winner)
    return result

def normalize_role_title(row):
    # Arabic "al-ra'is" can refer to the cabinet head. Only fix the
    # verified Lebanese cabinet-source mistranslation; Aoun remains president.
    if host(row)=="pcm.gov.lb" and "萨拉姆总统" in row.get("title",""):
        return {**row,"title":row["title"].replace("萨拉姆总统","萨拉姆总理")}
    return row

def sanitize(rows,as_of):
    good=[];quarantine=[]
    for r in rows:
        why=reason(r)
        if why:quarantine.append({**{k:r.get(k) for k in ("date","country","source","url","originalTitle")},"reason":why})
        else:
            r=normalize_role_title(r)
            if r.get("date","")>=START and r.get("analysis",{}).get("basis")=="标题":r={k:v for k,v in r.items() if k!="analysis"}
            good.append(r)
    old=[r for r in good if r["date"]<START];new=[r for r in good if r["date"]>=START]
    return old+event_rows(new),quarantine
