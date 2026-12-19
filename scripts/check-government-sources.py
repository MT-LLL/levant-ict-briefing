"""Check reachability of published official role evidence; never updates the roster."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT=Path(__file__).resolve().parents[1]
AUDIT=ROOT/"config/people-role-audit.json"
OUT=ROOT/"data/people-source-check.json"
HOSTS={
    "iq.parliament.iq","cabinet.iq","www.cabinet.iq","moc.gov.iq","www.moc.gov.iq",
    "ftc.mof.gov.iq","mop.gov.iq","www.mop.gov.iq","cmc.iq","www.cmc.iq",
    "pm.gov.jo","www.pm.gov.jo","trc.gov.jo","www.trc.gov.jo","rhc.jo","www.rhc.jo",
    "pcm.gov.lb","www.pcm.gov.lb","presidency.gov.lb","www.presidency.gov.lb",
    "tra.gov.lb","www.tra.gov.lb","ogero.gov.lb","www.ogero.gov.lb",
}
MAX=24
WORKERS=6
TIMEOUT=5
REDIRECTS=2


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*_args,**_kwargs):
        return None


def clean(url):
    """Allow only https and known official site authorities; remove fragments."""
    if not isinstance(url,str) or len(url)>1800 or any(c.isspace() or ord(c)<32 for c in url):
        return None
    try:
        p=urlsplit(url)
        if (p.scheme!="https" or p.hostname not in HOSTS or p.username is not None
            or p.password is not None or p.port not in {None,443}):
            return None
        return urlunsplit(("https",p.hostname,p.path or "/",p.query,""))
    except ValueError:
        return None


def probe(original):
    url=original
    opener=build_opener(NoRedirect)
    for attempt in range(REDIRECTS+1):
        try:
            req=Request(url,headers={
                "User-Agent":"Levant ICT public official-link availability check",
                "Range":"bytes=0-4095",
                "Accept":"text/html, application/pdf;q=0.9, */*;q=0.1",
            })
            with opener.open(req,timeout=TIMEOUT) as response:
                return {"url":original,"http":response.status,"status":"reachable"}
        except HTTPError as err:
            status=err.code
            location=err.headers.get("Location","")
            err.close()
            if status in {301,302,303,307,308}:
                nxt=clean(urljoin(url,location)) if location else None
                if nxt and nxt!=url and attempt<REDIRECTS:
                    url=nxt
                    continue
                return {"url":original,"http":status,"status":"redirect_not_checked"}
            return {"url":original,"http":status,"status":"not_reachable"}
        except (URLError,TimeoutError,OSError,ValueError):
            return {"url":original,"http":None,"status":"network_error"}
    return {"url":original,"http":None,"status":"network_error"}


def sources(audit):
    result=[]
    seen=set()
    rejected=0
    for group in ("records","additions"):
        for row in audit.get(group,[]):
            if not isinstance(row,dict):
                continue
            url=clean(row.get("source"))
            if not url:
                rejected+=1
                continue
            p=urlsplit(url)
            # Do not collapse different document identifiers (e.g. article query IDs).
            key=(p.hostname.removeprefix("www."),p.path.rstrip("/"),p.query)
            if key not in seen:
                seen.add(key)
                result.append(url)
    return result,rejected


def run(audit):
    urls,rejected=sources(audit)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results=list(pool.map(probe,urls[:MAX]))
    reachable=sum(r["status"]=="reachable" for r in results)
    total=len(urls)
    status="ok" if reachable==total and total>0 and rejected==0 else "partial" if reachable else "unavailable"
    return {
        "checkedAt":datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status":status,
        "checked":len(results),
        "total":total,
        "reachable":reachable,
        "skipped":max(0,total-len(results)),
        "invalidEvidenceRows":rejected,
        "roleSnapshotCheckedOn":audit.get("checkedOn"),
        "method":"source_reachability_only",
        "note":"仅检查官方证据链接能否访问。链接可访问不代表人员仍在任，任职名录和核验日期仅手动更新。",
        "sources":results,
    }


def main():
    audit=json.loads(AUDIT.read_text(encoding="utf-8"))
    report=run(audit)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=OUT.parent, delete=False) as f:
        tmp=f.name
        try:
            json.dump(report,f,ensure_ascii=False,indent=2)
            f.write("\n")
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp,OUT)
    finally:
        Path(tmp).unlink(missing_ok=True)
    print(f'Government source reachability: {report["reachable"]}/{report["checked"]} reachable'
        f' ({report["total"]} distinct sources); roster untouched.')


if __name__=="__main__":
    main()
