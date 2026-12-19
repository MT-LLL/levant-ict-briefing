"""Refresh attributed official energy spot and exchange-reference snapshots."""
import csv,json,re,math,sys
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO,TextIOWrapper
from zipfile import ZipFile,BadZipFile
from urllib.parse import urljoin,urlparse
from xml.etree import ElementTree
import requests
import xlrd
from bs4 import BeautifulSoup
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
FILE=ROOT/"public/data/macro-markets.json"
EIA_BRENT="https://www.eia.gov/dnav/pet/hist/RBRTED.htm"
EIA_GAS="https://www.eia.gov/dnav/ng/hist/rngwhhdD.htm"
EIA_CURRENT="https://www.eia.gov/petroleum/prices/table.php?period=D&show_by=12_series&table_key=PET_PRI_SPT_S1_D"
CBI="https://cbi.iq/page/144"
CBJ="https://cbj.gov.jo/en/Pages/foreignexchangerates"
BDL="https://www.bdl.gov.lb/economicandfinancialdatasub.php?code=9&docId=161&filecode=90"
BDL_DAILY="https://www.bdl.gov.lb/CB%20Com/Statistics%20And%20Research/Daily/BDL_DailyExchangeRates.xls"
ECB_HIST_ZIP="https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
ECB_XML="https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
ECB="https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html"
MONTHS={m.lower():i for i,m in enumerate(("Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"),1)}
TODAY=datetime.now(timezone.utc).date()
START=date(TODAY.year-1,1,1)
try:FX_START=TODAY.replace(year=TODAY.year-1)
except ValueError:FX_START=date(TODAY.year-1,2,28)
now=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
def get(url,max_bytes=5_000_000):
    allowed={"cbi.iq","cbj.gov.jo","www.cbj.gov.jo","bdl.gov.lb","www.bdl.gov.lb","www.ecb.europa.eu","www.eia.gov"}
    with requests.get(url,timeout=(7,16),stream=True) as r:
        r.raise_for_status()
        if urlparse(r.url).scheme!="https" or urlparse(r.url).hostname not in allowed:raise ValueError("unexpected official-source destination")
        chunks=[];size=0
        for part in r.iter_content(65536):
            size+=len(part)
            if size>max_bytes:raise ValueError("oversized response")
            chunks.append(part)
    return b"".join(chunks)
def soup(content):return BeautifulSoup(content,"html.parser")
def cells(row):return [c.get_text(" ",strip=True) for c in row.find_all(["td","th"],recursive=False)]
def number(x):
    if isinstance(x,bool):raise ValueError("boolean quote")
    n=float(str(x).replace(",","").strip())
    if not math.isfinite(n):raise ValueError("non-finite quote")
    return n
def energy_parse(content,kind):
    doc=soup(content)
    if not doc.title or kind.lower() not in doc.title.get_text(" ",strip=True).lower():raise ValueError("unexpected EIA page")
    points={}
    for tr in doc.select("tr"):
        c=cells(tr)
        if len(c)<6:continue
        m=re.match(r"^(20\d{2})\s+([A-Za-z]{3})\s*-\s*(\d{1,2})\s+to\s+",c[0])
        if not m:continue
        year,mon,day=m.groups()
        try:
            d=date(int(year),MONTHS[mon.lower()],int(day))
            if d.weekday()!=0:continue
        except (ValueError,KeyError):continue
        for i,v in enumerate(c[1:6]):
            dt=d+timedelta(days=i)
            if not START<=dt<=TODAY or not v or v in {"-","—","NA","N/A","W"}:continue
            points[dt.isoformat()]=number(v)
    if len(points)<200:raise ValueError("EIA history has insufficient dated observations")
    return points
def eia_latest(content):
    doc=soup(content)
    for table in doc.select("table"):
        dates=[]
        for tr in table.select("tr"):
            c=cells(tr)
            if sum(bool(re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2}",v)) for v in c)>=3:
                dates=[datetime.strptime(v,"%m/%d/%y").date() for v in c if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2}",v)]
        if not dates:continue
        for tr in table.select("tr"):
            c=cells(tr)
            if c and re.sub(r"\s+"," ",c[0]).strip()=="Brent - Europe" and len(c)>len(dates):
                return {d.isoformat():number(v) for d,v in zip(dates,c[1:]) if d<=TODAY and re.fullmatch(r"-?\d+(\.\d+)?",v)}
    return {}
def energy(name,kind,url,unit):
    p=energy_parse(get(url),kind)
    if name=="brent":
        try:p.update(eia_latest(get(EIA_CURRENT)))
        except Exception:pass
    return {"publisher":"美国能源信息署 EIA","source":url,"unit":unit,"rows":[[d,v] for d,v in sorted(p.items())],"status":"verified"}
def cbi():
    index=soup(get(CBI))
    links=[urljoin(CBI,a.get("href","")) for a in index.select("a[href]") if "العملات الرئيسية والذهب" in a.get_text(" ",strip=True) and a["href"].endswith(".xlsx")]
    if not links:raise ValueError("CBI daily official workbook link missing")
    url=links[0]
    if urlparse(url).hostname!="cbi.iq":raise ValueError("unexpected workbook domain")
    return cbi_parse(get(url),url)
def cbi_parse(content,url):
    with BytesIO(content) as raw:
        wb=load_workbook(raw,read_only=True,data_only=True)
        stamps=[]
        for sh in wb.worksheets:
            if sh.title not in {str(TODAY.year),str(TODAY.year-1)}:continue
            rows=list(sh.iter_rows(max_col=4,max_row=450,values_only=True))
            if not any(row[1] and "USD" in str(row[1]) for row in rows[:6]):continue
            if not any(row[3] and "Sell" in str(row[3]) for row in rows[:7]):continue
            month=None
            for row in rows:
                if row[0] is None:continue
                a=str(row[0]).strip()
                m=re.match(r"^([A-Za-z]{3})(?:[A-Za-z]*|\.)(?:[.\s]*20\d{2})?\s*$",a)
                if m and m[1].lower() in MONTHS:month=MONTHS[m[1].lower()];continue
                if month is None or not re.fullmatch(r"\d{1,2}",a) or any(v is None for v in row[1:]):continue
                try:
                    dt=date(int(sh.title),month,int(a))
                    bid,ask1,ask2=[number(v) for v in row[1:]]
                except (ValueError,TypeError):continue
                if dt<=TODAY and 100<=bid<=ask1<=ask2<=100000:stamps.append((dt,bid,ask1,ask2))
        wb.close()
    if not stamps:raise ValueError("CBI daily USD row missing")
    dt,bid,ask1,ask2=max(stamps)
    record={"date":dt.isoformat(),"value":ask2,"bid":bid,"ask1":ask1,"ask":ask2,"publisher":"伊拉克中央银行 CBI","basis":"官方牌价：第二档卖出（Sell 2）；另列买入及第一档卖出","source":url,"status":"verified"}
    return fx_with_rows(record,[(d,v) for d,_,_,v in stamps],url,"每日官方第二档卖出（Sell 2）；不是街市汇率。")
def cbj_rows(content):
    doc=soup(content);quotes=[]
    for tbl in doc.select("table"):
        title=tbl.get_text(" ",strip=True)
        m=re.search(r"Foreign Exchange Rates\s*\(In Fils\)\s*(20\d{2}/\d{2}/\d{2})",title,re.I)
        if not m:continue
        dt=datetime.strptime(m[1],"%Y/%m/%d").date()
        for tr in tbl.select("tr"):
            c=cells(tr)
            if "USD" not in c:continue
            i=c.index("USD")
            if len(c)<i+3:continue
            bid,ask=number(c[i+1])/1000,number(c[i+2])/1000
            if dt<=TODAY and 0.1<=bid<=ask<=3:quotes.append((dt,bid,ask))
    return quotes
def cbj_parse(content,url):
    quotes=cbj_rows(content)
    if not quotes:raise ValueError("CBJ dated USD quote unavailable")
    dt,bid,ask=max(quotes)
    record={"date":dt.isoformat(),"value":round((bid+ask)/2,6),"bid":bid,"ask":ask,"publisher":"约旦中央银行 CBJ","basis":"官方挂牌低／高区间；页面主值为两端中点","source":url,"status":"verified"}
    # CBJ's site permits minor excerpts with attribution, not an annual republication.
    # Retain only the most recent ten published days, in the original fils units.
    days=dict((d,(round(lo*1000),round(hi*1000))) for d,lo,hi in quotes if FX_START<=d<=TODAY)
    out=sorted(days.items())[-10:]
    record["_history"]={"rows":[[d.isoformat(),lo] for d,(lo,_) in out],
        "secondaryRows":[[d.isoformat(),hi] for d,(_,hi) in out],
        "unit":"fils / USD","source":url,"publisher":record["publisher"],"status":"partial",
        "basis":"约旦央行近期官方低价和高价，原始单位 fils（1,000 fils = 1 JOD）。尚未取得可公开复用的一年日度档案。"}
    return record
def cbj():
    for url in ("https://www.cbj.gov.jo/EN/Pages/foreignexchangerates",CBJ):
        try:return cbj_parse(get(url),url)
        except (requests.RequestException,ValueError):continue
    raise ValueError("CBJ dated USD quote unavailable")
def bdl_daily_parse(content,url):
    wb=xlrd.open_workbook(file_contents=content,on_demand=True)
    try:
        out=[]
        for sheet in wb.sheets():
            if not sheet.name.strip().startswith("Daily Exchange Rates") or sheet.ncols!=5 or sheet.nrows<2:continue
            if [str(v).strip() for v in sheet.row_values(0)]!=["Period","Currency","Bid","Ask","Mid"]:continue
            for row in range(1,sheet.nrows):
                if str(sheet.cell_value(row,1)).strip()!="USD" or sheet.cell_type(row,0)!=xlrd.XL_CELL_DATE:continue
                dt=xlrd.xldate_as_datetime(sheet.cell_value(row,0),wb.datemode).date()
                try:bid,ask,mid=map(number,sheet.row_values(row)[2:5])
                except (ValueError,TypeError):continue
                if START<=dt<=TODAY and 100<=bid<=mid<=ask<=1e7:out.append((dt,mid,bid,ask))
        if not out:raise ValueError("BDL daily USD row missing")
        dt,mid,bid,ask=max(out)
        record={"date":dt.isoformat(),"value":mid,"bid":bid,"ask":ask,"publisher":"黎巴嫩中央银行 Banque du Liban","basis":"央行日度中间价；另列买入和卖出，不是街市报价","source":url,"status":"verified"}
        return fx_with_rows(record,[(d,v) for d,v,_,_ in out],url,"黎巴嫩央行逐日中间价；数值不变表示官方牌价不变，不代表街市汇率稳定。")
    finally:wb.release_resources()
def bdl():
    for url in (BDL_DAILY,BDL_DAILY.replace("www.bdl.gov.lb","bdl.gov.lb")):
        try:
            return bdl_daily_parse(get(url,max_bytes=3_000_000),url)
        except (requests.RequestException,ValueError,xlrd.XLRDError):continue
    for url in (BDL,"https://bdl.gov.lb/economicandfinancialdatasub.php?code=9&docId=161&filecode=90"):
        try:
            doc=soup(get(url,max_bytes=2_000_000));out=[]
            if "USD/LBP" not in doc.get_text(" ",strip=True):continue
            for tr in doc.select("tr"):
                c=cells(tr)
                if len(c)<3 or not re.fullmatch(r"[A-Za-z]{3}/20\d{2}",c[0]):continue
                d=datetime.strptime(c[0],"%b/%Y").date()
                v=number(c[1])
                if d<=TODAY and 100<=v<=1e7:out.append((d,v))
            if out:
                dt,value=max(out)
                return {"date":dt.isoformat()[:7],"value":value,"publisher":"黎巴嫩中央银行 Banque du Liban","basis":"官方统计：期末月度汇率，不是当天或街市报价","source":url,"status":"verified"}
        except (requests.RequestException,ValueError):continue
    raise ValueError("BDL monthly USD/LBP source unavailable")
def fx_with_rows(record,points,source,basis):
    rows={d.isoformat():v for d,v in points if FX_START<=d<=TODAY}
    if rows:
        record["_history"]={"rows":[list(r) for r in sorted(rows.items())],"source":source,
            "publisher":record["publisher"],"basis":basis,"status":"verified" if len(rows)>=180 else "partial"}
    return record
def cny_parse(content,source,full):
    doc=ElementTree.fromstring(content)
    points={}
    for el in doc.iter():
        raw_day=el.attrib.get("time")
        if not raw_day:continue
        dt=date.fromisoformat(raw_day)
        if not FX_START<=dt<=TODAY:continue
        rates={r.attrib.get("currency"):number(r.attrib["rate"]) for r in el if "rate" in r.attrib}
        eurusd,eurcny=rates.get("USD"),rates.get("CNY")
        if eurusd is None or eurcny is None or not (0.1<eurusd<10 and 1<eurcny<30):continue
        points[dt]=(eurusd,eurcny)
    return cny_points(points,source,full)
def cny_archive(content):
    points={}
    with ZipFile(BytesIO(content)) as archive:
        member=archive.getinfo("eurofxref-hist.csv")
        if member.file_size>4_000_000:raise ValueError("ECB history archive oversized")
        with TextIOWrapper(archive.open(member),encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                dt=date.fromisoformat(row["Date"])
                if not FX_START<=dt<=TODAY:continue
                if row["USD"]=="N/A" or row["CNY"]=="N/A":continue
                usd,cny=number(row["USD"]),number(row["CNY"])
                if 0.1<usd<10 and 1<cny<30:points[dt]=(usd,cny)
    return cny_points(points,ECB_HIST_ZIP,True)
def cny_points(points,source,full):
    if len(points)<(180 if full else 1):raise ValueError("ECB USD/CNY reference rows missing")
    day=max(points); eurusd,eurcny=points[day]
    record={"date":day.isoformat(),"value":round(eurcny/eurusd,6),"publisher":"欧洲央行 ECB","basis":"ECB 同日参考价经欧元交叉折算：EUR/CNY ÷ EUR/USD；不是人行中间价","source":ECB,"usdPerEur":eurusd,"cnyPerEur":eurcny,"status":"verified"}
    out=fx_with_rows(record,[(d,round(cny/usd,6)) for d,(usd,cny) in points.items()],source,"ECB 同日 EUR/CNY ÷ EUR/USD；不是中国人民银行中间价。")
    if not full:out["_history"]["status"]="retained"
    return out
def cny():
    try:return cny_archive(get(ECB_HIST_ZIP,max_bytes=2_000_000))
    except (requests.RequestException,ValueError,BadZipFile,KeyError) as err:
        print("ECB history unavailable:",err)
        return cny_parse(get(ECB_XML,max_bytes=100_000),ECB_XML,False)
def save_fx_history(state,key,new):
    if not new:return
    if key=="JOD":
        state.setdefault("fxHistory",{})[key]=new
        return
    old=state.setdefault("fxHistory",{}).get(key)
    old_rows={d:v for d,v in old["rows"] if d>=FX_START.isoformat()} if old else {}
    merged={**old_rows,**dict(new["rows"])}
    if not merged:return
    if old and new["status"]=="retained":
        combined={**old,"status":"retained"}
    else:combined=dict(new)
    combined["rows"]=[list(r) for r in sorted(merged.items())]
    state["fxHistory"][key]=combined
def main():
    state=json.loads(FILE.read_text()) if FILE.exists() else {"schema":1,"publishedAt":now(),"energy":{},"fx":{}}
    next_state=json.loads(json.dumps(state))
    jobs=[("energy","brent",lambda:energy("brent","Brent",EIA_BRENT,"美元/桶")),("energy","gas",lambda:energy("gas","Henry Hub",EIA_GAS,"美元/MMBtu")),("fx","IQD",cbi),("fx","JOD",cbj),("fx","LBP",bdl),("fx","CNY",cny)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks=[(group,key,pool.submit(fn)) for group,key,fn in jobs]
        for group,key,job in tasks:
            old=state[group].get(key)
            try:
                result=job.result()
                if old and group=="energy" and old.get("rows"):
                    incoming={d:v for d,v in result["rows"]}
                    newest=result["rows"][-1][0]
                    kept={d:v for d,v in old["rows"] if d>newest and d>=START.isoformat()}
                    if kept:
                        result["rows"]=[list(r) for r in sorted({**incoming,**kept}.items())]
                        result["status"]="retained-newer"
                        if old.get("latestSource"):result["latestSource"]=old["latestSource"]
                if old and group=="fx" and result["date"]<old["date"]:raise ValueError("official feed older than saved quote")
                if group=="fx":
                    history=result.pop("_history",None)
                    if history:save_fx_history(next_state,key,history)
                    elif key in next_state.get("fxHistory",{}):next_state["fxHistory"][key]["status"]="retained"
                next_state[group][key]=result
            except Exception as exc:
                print(key,"source unavailable:",exc)
                if old:next_state[group][key]={**old,"status":"retained"}
                if group=="fx" and key in next_state.get("fxHistory",{}):
                    next_state["fxHistory"][key]["status"]="retained"
                continue
            print(key,result.get("date") or result["rows"][-1][0],result.get("value",result.get("rows",[["",None]])[-1][1]))
    for history in next_state.get("fxHistory",{}).values():
        for field in ("rows","secondaryRows"):
            if field in history:
                history[field]=[[d,v] for d,v in history[field] if FX_START.isoformat()<=d<=TODAY.isoformat()]
    if next_state!=state or not FILE.exists():
        next_state["publishedAt"]=now()
        temp=FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(next_state,ensure_ascii=False,separators=(",",":"))+"\n")
        temp.replace(FILE)
if __name__=="__main__":main()
