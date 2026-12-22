"""Dated official Lebanese cabinet news cards. RSS currently returns an empty channel."""
from datetime import date
from html.parser import HTMLParser
import re
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,urlopen

BASE="https://pcm.gov.lb/"
PAGES=(BASE,BASE+"latest-news/")
MONTHS={m:i+1 for i,m in enumerate(("كانون الثاني","شباط","آذار","نيسان","أيار","حزيران","تموز","آب","أيلول","تشرين الأول","تشرين الثاني","كانون الأول"))}
def parse_date(text):
    m=re.search(r"(\d{1,2})\s+(.*?)\s+(20\d{2})",text)
    if not m:return None
    try:return date(int(m[3]),MONTHS[m[2]],int(m[1])).isoformat()
    except (KeyError,ValueError):return None
class Cards(HTMLParser):
    def __init__(self):
        super().__init__();self.row=None;self.field=None;self.tag=None;self.rows=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=="a":
            u=urlsplit(urljoin(BASE,d.get("href","")))
            if u.scheme=="https" and u.hostname in ("pcm.gov.lb","www.pcm.gov.lb") and re.fullmatch(r"/(?:government-news|news)/\d+/?",u.path):
                self.row={"url":BASE.rstrip("/")+u.path,"title":"","date":"","text":""}
        if self.row:
            classes=(d.get("class") or "").split()
            for suffix,field in (("-date","date"),("-title","title"),("-excerpt","text")):
                if any(c.endswith(suffix) and c.startswith(("archive-post-grid-","home-hero-")) for c in classes):
                    self.field=field;self.tag=tag;break
    def handle_data(self,data):
        if self.row and self.field:self.row[self.field]+=data
    def handle_endtag(self,tag):
        if tag==self.tag:self.field=None;self.tag=None
        if tag=="a" and self.row:
            r=self.row;self.row=None;self.field=None;self.tag=None
            published=parse_date(" ".join(r["date"].split()));title=" ".join(r["title"].split())
            if published and title:self.rows.append({"platform":"Official","source":"黎巴嫩部长会议官网","country":"lb","title":title,"text":" ".join(r["text"].split())[:1800],"url":r["url"],"date":published})
def parse_html(html):
    p=Cards();p.feed(html);return p.rows
def collect():
    seen={};errors=0
    for url in PAGES:
        try:
            with urlopen(Request(url,headers={"User-Agent":"Levant ICT briefing public source reader"}),timeout=10) as r:
                if urlsplit(r.geturl()).hostname not in ("pcm.gov.lb","www.pcm.gov.lb"):raise ValueError("unverified host")
                raw=r.read(700001)
                if len(raw)>700000:raise ValueError("response oversized")
            rows=parse_html(raw.decode("utf-8","replace"))
            if not rows:raise ValueError("no dated source cards")
            for row in rows:seen[row["url"]]=row
        except Exception:errors+=1
    if not seen:raise ValueError("No dated official cabinet cards; not an indication of no news")
    return list(seen.values()),errors
