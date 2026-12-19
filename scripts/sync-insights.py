"""Build a public index of dated disclosures. No AI, scraped article bodies, or private inputs."""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "public/data/insights-refresh.json"
NOW = datetime.now(timezone.utc)
TODAY = NOW.date()
CHECKED = NOW.isoformat(timespec="seconds")
GROUPS = ("customers", "competitors", "compliance")
MONTHS = {name.lower(): i for i, name in enumerate(
    "January February March April May June July August September October November December".split(), 1
)}
FORMS = {"6-K", "8-K", "10-Q", "10-K", "20-F", "40-F"}
SOURCES = [
    ("moc", "伊拉克通信部", "IQ", ("customers",), "moc", "https://moc.gov.iq/news?lang=en"),
    ("planning", "伊拉克规划部", "IQ", ("customers", "compliance"), "rss", "https://mop.gov.iq/feed/"),
    ("cbi", "伊拉克中央银行 CBI", "IQ", ("customers", "compliance"), "cbi", "https://cbi.iq/news"),
    ("nic", "伊拉克国家投资委员会 NIC", "IQ", ("customers", "compliance"), "rss", "https://investpromo.gov.iq/category/news/feed/"),
    ("cmc", "伊拉克通信与媒体委员会 CMC", "IQ", ("customers", "compliance"), "rss", "https://cmc.iq/feed/"),
    ("modee", "约旦数字经济和创业部", "JO", ("customers", "compliance"), "gov", "https://www.modee.gov.jo/EN/Modules/News"),
    ("trc", "约旦电信监管委员会 TRC", "JO", ("customers", "compliance"), "gov", "https://trc.gov.jo/En/Modules/News"),
    ("investjo", "约旦投资部 Invest Jordan", "JO", ("customers", "compliance"), "investjo", "https://invest.jo/news/"),
    ("tra", "黎巴嫩电信监管局 TRA", "LB", ("customers", "compliance"), "tra", "https://www.tra.gov.lb/Press-releases-" + str(TODAY.year)),
    ("zte", "中兴通讯", "GLOBAL", ("competitors",), "zte", "https://www.zte.com.cn/global/about/news.html"),
    *[(f"sec-{cik}", vendor + " · 美国 SEC EDGAR", "GLOBAL", ("competitors",), "sec", f"https://data.sec.gov/submissions/CIK{cik}.json") for cik, vendor in (
        ("0000924613", "诺基亚"), ("0000717826", "爱立信"), ("0001571996", "戴尔"), ("0000051143", "IBM"), ("0001730168", "Broadcom（VMware 母公司）")
    )],
]
LOOKUP = {x[0]: x for x in SOURCES}


def host(url):
    name = urlsplit(url).hostname or ""
    return name.removeprefix("www.")


def fetch(url):
    agent = "Levant ICT public disclosures https://github.com/MT-LLL/levant-ict-briefing"
    with requests.get(url, headers={"User-Agent": agent}, timeout=(8, 14), stream=True) as response:
        response.raise_for_status()
        if urlsplit(response.url).scheme != "https" or host(url) != host(response.url):
            raise ValueError("unexpected source redirect")
        size, chunks = 0, []
        for block in response.iter_content(65536):
            size += len(block)
            if size > 4_000_000:
                raise ValueError("source response too large")
            chunks.append(block)
        return b"".join(chunks)


def parse_date(value):
    value = str(value or "")
    for pattern, order in (
        (r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", "ymd"),
        (r"\b(\d{1,2})[\s-]+([A-Za-z]{3,9})[\s,-]+(20\d{2})\b", "dMy"),
        (r"\b([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(20\d{2})\b", "Mdy"),
        (r"\b(\d{1,2})/(\d{1,2})/(20\d{2})\b", "dmy"),
    ):
        match = re.search(pattern, value)
        if not match:
            continue
        p = dict(zip(order, match.groups()))
        try:
            m = p.get("m") or next(v for k, v in MONTHS.items() if k.startswith(p["M"].lower()))
            d = date(int(p["y"]), int(m), int(p["d"]))
            return d if d <= TODAY else None
        except (ValueError, StopIteration):
            pass
    return None


def make_row(spec, title, url, published):
    key, name, country, groups, kind, base = spec
    title = " ".join(str(title or "").split())
    if not published or not 8 <= len(title) <= 350 or published < TODAY - timedelta(days=400):
        return None
    url = urljoin(base, url or "")
    u = urlsplit(url)
    permitted = {host(base)} | ({"sec.gov"} if kind == "sec" else set())
    if u.scheme != "https" or u.username is not None or host(url) not in permitted or not u.path.strip("/") or url == base:
        return None
    # Arabic/English titles are source metadata, not a machine-authored conclusion.
    if country == "GLOBAL" and kind != "sec":
        tags = [(code, re.search(regex, title, re.I)) for code, regex in
                [("IQ", r"\bIraq(?:i)?\b|العراق"), ("JO", r"\bJordan(?:ian)?\b|الأردن"), ("LB", r"\bLeban(?:on|ese)\b|لبنان")]]
        matches = [code for code, hit in tags if hit]
        if len(matches) == 1:
            country = matches[0]
    return {"title": title, "url": urlunsplit(u._replace(fragment="")), "date": published.isoformat(), "country": country, "source": key, "publisher": name}


def parse_payload(spec, content):
    key, name, country, groups, kind, base = spec
    out = []
    def append(title, url, stamp):
        row = make_row(spec, title, url, stamp)
        if row:
            out.append(row)

    if kind == "sec":
        json_data = json.loads(content)
        cik = str(int(json_data["cik"]))
        if cik != str(int(key.removeprefix("sec-"))):
            raise ValueError("issuer identity mismatch")
        fields = json_data["filings"]["recent"]
        for f, published, acc, doc, label in zip(*(fields[k] for k in
                 ("form", "filingDate", "accessionNumber", "primaryDocument", "primaryDocDescription"))):
            if f not in FORMS or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", acc) or not re.fullmatch(r"[\w.-]+\.html?", doc, re.I):
                continue
            append(name.split(" · ")[0] + " · " + f + ("｜" + label if label and label.upper()!=f else ""),
                   f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}", parse_date(published))
    elif kind == "rss":
        doc = ElementTree.fromstring(content)
        for item in doc.findall("./channel/item"):
            ts = item.findtext("pubDate")
            try:
                d = parsedate_to_datetime(ts).date() if ts else None
            except (TypeError, ValueError):
                continue
            append(item.findtext("title"), item.findtext("link"), d if d and d <= TODAY else None)
    else:
        page = BeautifulSoup(content.decode("utf-8") if kind == "tra" else content, "html.parser")
        for a in page.select("a[href]"):
            title = a.get_text(" ", strip=True)
            href = a["href"]
            path = urlsplit(href).path.lower()
            if len(title) < 12 and kind!="investjo":
                continue
            if kind == "tra":
                first = re.match(r"^(\d{2})(\d{2})(20\d{2})\s*[- ]*\s*(.+)", title)
                if "trapressreleases/" not in path or not first:
                    continue
                d, m, y, title = first.groups()
                append(re.sub(r"^press\s*release\s+(?:english|arabic)\s*[-–]?\s*", "", title, flags=re.I),
                       href, parse_date(f"{y}-{m}-{d}"))
                continue
            if kind == "moc" and (not path.startswith("/news/") or "font-semibold" not in a.get("class", [])):
                continue
            if kind == "zte" and ("/about/news/" not in path or "new-sider" not in a.get("class", [])):
                continue
            if kind == "cbi" and (not re.fullmatch(r"/news/view/\d+/?", path) or len(title)<22):
                continue
            if kind == "investjo" and not re.search(r"/news/.+|/node/\d+$", path):
                continue
            if kind == "gov" and not re.search(r"/(news|newsdetails)/.+|/newsdetails\.", path):
                continue
            for parent in (a, a.parent, a.parent.parent, a.parent.parent.parent, a.parent.parent.parent.parent):
                if parent.name in {"body", "main", "html", "[document]"}:
                    break
                if len(parent.select("a[href]")) > (8 if kind=="cbi" else 4):
                    break
                clock = parent.find("time")
                d = parse_date((clock.get("datetime") or clock.get_text(" ",strip=True)) if clock else parent.get_text(" ", strip=True))
                if d and kind == "investjo":
                    heading = parent.find(["h2", "h3", "h4", "h5"])
                    if heading:
                        append(heading.get_text(" ", strip=True), href, d)
                        break
                elif d:
                    append(title, href, d)
                    break
    by_url = {row["url"]: row for row in out}
    ordered = sorted(by_url.values(), key=lambda row: (row["date"], row["url"]), reverse=True)
    if not ordered:
        raise ValueError("no valid dated releases in source response")
    return ordered[:18]


def collect(spec, fixtures):
    if fixtures:
        data = (fixtures / (spec[0] + ".html")).read_bytes()
    else:
        data = fetch(spec[-1])
    return parse_payload(spec, data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", type=Path, help="Use already downloaded official payloads; avoid network")
    parser.add_argument("--only", help="Comma-separated source IDs")
    args = parser.parse_args()
    subset = set(args.only.split(",")) if args.only else set(LOOKUP)
    previous = json.loads(DEST.read_text()) if DEST.exists() else {"feeds": [], "groups": {}}
    older_feeds = {f["id"]: f for f in previous["feeds"]}
    previous_rows = {}
    for rows in previous["groups"].values():
        for row in rows:
            previous_rows.setdefault(row["source"], {})[row["url"]] = row
    rows_by_group = {group: {} for group in GROUPS}
    feeds = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks = {spec[0]: pool.submit(collect, spec, args.fixtures) for spec in SOURCES if spec[0] in subset}
        for spec in SOURCES:
            key, name, country, groups, kind, base = spec
            old = older_feeds.get(key, {})
            cached = previous_rows.get(key, {})
            if key not in tasks:
                feed = old or {"id": key, "name": name, "url": base, "groups": groups, "status": "unavailable", "count": 0, "checkedAt": None}
                rows = list(cached.values())
            else:
                feed = {"id": key, "name": name, "url": base, "groups": groups, "checkedAt": CHECKED}
                try:
                    results = tasks[key].result()
                    if cached and max(r["date"] for r in results) < max(r["date"] for r in cached.values()):
                        raise ValueError("official source older than checked copy")
                    updated = {}
                    for r in results:
                        prev = cached.get(r["url"], {})
                        encoding_repair = (key == "tra" and r["date"] == prev.get("date")
                                           and re.search(r"[ØÙ][\\sØÙ]|[\\x80-\\x9f]", prev.get("title","")))
                        if (prev.get("title") == r["title"] or encoding_repair) and prev.get("titleZh"):
                            r["titleZh"] = prev["titleZh"]
                        updated[r["url"]] = r
                    merged = {**cached, **updated}
                    rows = sorted(merged.values(), key=lambda r: (r["date"], r["url"]), reverse=True)[:18]
                    feed.update(status="ok", count=len(results), lastSuccessAt=CHECKED)
                    print(key, len(results), results[0]["date"])
                except Exception as error:
                    rows = list(cached.values())
                    feed.update(status="retained" if rows else "unavailable", count=len(rows), lastSuccessAt=old.get("lastSuccessAt"))
                    print(key, "unavailable:", str(error)[:180])
            for group in groups:
                for row in rows:
                    if group=="compliance" and key=="planning" and not re.search(
                            r"قانون|الاستثمار|التخطيط الاقتصادي|التحول الاقتصادي|تنظيم|ضوابط|economic reform|regulat|invest", row["title"], re.I):
                        continue
                    rows_by_group[group][row["url"]] = row
            feeds.append(feed)
    result = {"schema": 1, "checkedAt": CHECKED, "feeds": feeds,
              "groups": {group: sorted(rows.values(), key=lambda r:(r["date"], r["url"]), reverse=True) for group, rows in rows_by_group.items()}}
    temp = DEST.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
    temp.replace(DEST)


if __name__ == "__main__":
    main()

