"""Refresh documented WDI observations; leave curated forecasts and strategies alone."""
import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
import requests

ROOT=Path(__file__).resolve().parents[1]
CHECKED=datetime.now(timezone.utc)
COUNTRIES=("IRQ","JOR","LBN")
INDICATORS={
 "population":"SP.POP.TOTL","internet":"IT.NET.USER.ZS","mobile":"IT.CEL.SETS.P2",
 "broadband":"IT.NET.BBND.P2","urban":"SP.URB.TOTL.IN.ZS","populationGrowth":"SP.POP.GROW",
 "life":"SP.DYN.LE00.IN","labor":"SL.TLF.TOTL.IN","land":"AG.LND.TOTL.K2",
 "air":"IS.AIR.PSGR","port":"IS.SHP.GOOD.TU","reserves":"FI.RES.TOTL.CD","oilRent":"NY.GDP.PETR.RT.ZS",
 "gasRent":"NY.GDP.NGAS.RT.ZS","marketCap":"CM.MKT.LCAP.CD","listed":"CM.MKT.LDOM.NO"}
CODES={v:k for k,v in INDICATORS.items()}
BASE="https://api.worldbank.org/v2/country/IRQ;JOR;LBN/indicator/"

def fetch(batch,start=2019):
    query=BASE+";".join(batch)
    with requests.get(query,params={"source":2,"format":"json","date":f"{start}:{CHECKED.year}","per_page":1000},
                      timeout=(8,20),stream=True) as r:
        r.raise_for_status()
        if urlsplit(r.url).hostname!="api.worldbank.org" or urlsplit(r.url).scheme!="https":raise ValueError("unexpected WDI redirect")
        content=b""
        for chunk in r.iter_content(65536):
            content+=chunk
            if len(content)>2_000_000:raise ValueError("oversized WDI response")
    raw=json.loads(content)
    if not isinstance(raw,list) or len(raw)!=2 or not isinstance(raw[0],dict) or not isinstance(raw[1],list) or not raw[1]:raise ValueError("no WDI rows returned")
    if int(raw[0].get("pages","1"))>1:raise ValueError("incomplete WDI result")
    sets={}
    for row in raw[1]:
        code=row.get("indicator",{}).get("id"); country=row.get("countryiso3code"); value=row.get("value")
        try:y=int(row.get("date",""))
        except (ValueError,TypeError):continue
        if code not in batch or country not in COUNTRIES or not start<=y<=CHECKED.year:continue
        key=CODES[code]
        rows=sets.setdefault(key,{})
        # Distinguish no publication from a genuine zero reported by the source.
        if type(value) not in {float,int} or not math.isfinite(value):continue
        if (key=="population" and value<=0) or (key!="populationGrowth" and value<0):continue
        if key in {"internet","urban","oilRent","gasRent"} and value>100:continue
        rows[(country,y)]=value
    if not sets or not any(sets.values()):raise ValueError("no validated WDI observations")
    return sets

def collect_group(batch):
    try:return fetch(batch),[]
    except (requests.RequestException,ValueError,TypeError):
        # One bounded fallback per batch: single-series requests are less fragile than batches.
        rows={}; missing=[]
        for code in batch:
            try:rows.update(fetch([code]))
            except (requests.RequestException,ValueError,TypeError):missing.append(CODES[code])
        return rows,missing

def replace_json(path,obj):
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n");tmp.replace(path)

def apply(profile,macro,rows):
    profile_changed=macro_changed=0
    for metric in profile["metrics"]:
        kind=metric["id"]
        if kind in {"gdp","growth"}:
            for code in ("IRQ","JOR"):
                value=metric["values"].get(code,{})
                if value.get("year")==2025 and value.get("flag")=="E":
                    value.pop("flag");profile_changed+=1
        values=rows.get(kind,{})
        for code in COUNTRIES:
            choices=[(year,val) for (country,year),val in values.items() if country==code]
            if not choices: continue
            y,v=max(choices)
            prev=metric["values"].get(code)
            if prev and int(prev["year"])>y:continue
            nxt={"year":y,"value":v}
            if prev!=nxt:metric["values"][code]=nxt;profile_changed+=1
    for kind,original in macro["worldBank"].items():
        fresh=rows.get(kind)
        if not fresh:continue
        prev={(r["country"],int(r["year"])):r["value"] for r in original}
        combined={**prev,**fresh}
        if prev!=combined:
            macro["worldBank"][kind]=[{"country":c,"year":y,"value":v} for (c,y),v in sorted(combined.items())]
            macro_changed+=1
    return profile_changed,macro_changed

def main():
    work=list(INDICATORS.values()); sessions={}; failed=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for rows,missing in pool.map(collect_group,[work[i:i+4] for i in range(0,len(work),4)]):
            sessions.update(rows);failed.extend(missing)
    p_file=ROOT/"data/country-profiles.json";m_file=ROOT/"data/macro.json"
    p=json.loads(p_file.read_text());m=json.loads(m_file.read_text())
    cp,cm=apply(p,m,sessions)
    if cp:replace_json(p_file,p)
    if cm:replace_json(m_file,m)
    status="ok" if len(sessions)==len(INDICATORS) else "partial" if sessions else "unavailable"
    replace_json(ROOT/"data/worldbank-check.json",{"checkedAt":CHECKED.isoformat(timespec="seconds"),"status":status,
        "indicatorsOk":len(sessions),"indicatorsTotal":len(INDICATORS),"unavailable":sorted(set(failed)|set(INDICATORS).difference(sessions)),
        "profileValuesChanged":cp,"macroSeriesChanged":cm})
    print(f"WDI: {len(sessions)}/{len(INDICATORS)} indicators; {cp} profile values, {cm} macro series changed")

if __name__=="__main__":main()
