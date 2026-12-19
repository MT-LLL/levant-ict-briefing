"""Refresh every supported feed once, aggregate factual statuses, never send mail."""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PY=sys.executable
TASKS={
    "profile":([[PY,"scripts/sync-worldbank.py"]],310),
    "macro-markets":([[PY,"scripts/sync-macro-markets.py"]],180),
    "ports":([["node","scripts/sync-ports.mjs"]],250),
    "hormuz":([["node","scripts/sync-hormuz.mjs"]],200),
    "freight":([["node","scripts/sync-gulf-freight.mjs"]],120),
    "operator-financials":([["node","scripts/sync-operator-financials.mjs"]],180),
    "insights":([[PY,"scripts/sync-insights.py"],[PY,"scripts/localize-insights.py"]],310),
    "people":([[PY,"scripts/check-government-sources.py"]],180),
    "sources":([[PY,"scripts/recheck-social.py"]],180),
}
GROUPS=("customers","competitors","compliance")
MANIFEST=ROOT/"public/data/site-refresh.json"

def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def read(path,default=None):
    try:return json.loads((ROOT/path).read_text())
    except (OSError,ValueError):return default

def run(key,offline):
    commands,limit=TASKS[key]
    for command in commands:
        env=os.environ.copy()
        if command[-1]=="scripts/localize-insights.py":
            if offline:command=[*command,"--offline"]
        else:
            env.pop("LLM_API_KEY",None)
            env.pop("LLM_BASE_URL",None)
            env.pop("LLM_MODEL",None)
        try:
            result=subprocess.run(command,cwd=ROOT,env=env,timeout=limit,capture_output=True,text=True)
            if result.stdout:print("["+key+"] "+result.stdout.strip()[-2700:],flush=True)
            if result.stderr:print("["+key+"] "+result.stderr.strip()[-1200:],flush=True)
            if result.returncode!=0:return {"checkedAt":now(),"status":"unavailable","note":"本轮采集未完成，保留已发布资料。"}
        except (OSError,subprocess.TimeoutExpired):
            return {"checkedAt":now(),"status":"unavailable","note":"本轮采集超时或未能启动，保留已发布资料。"}
    return {"checkedAt":now(),"status":"ok","note":"已完成本轮清单检查。"}

def checked(result,key):
    return result.get(key,{"checkedAt":None,"status":"not-checked","note":"本轮未运行；数据来自已发布资料。"})

def describe(result,key,status,note):
    base=checked(result,key)
    if base["status"]=="ok": result[key]={**base,"status":status,"note":note}

def coverage(ok,total):
    if total and ok==total:return "ok"
    return "partial" if ok else "unavailable"

def annotate(result):
    if checked(result,"profile")["status"]=="ok":
        wdi=read("data/worldbank-check.json",{})
        ok,total=wdi.get("indicatorsOk",0),wdi.get("indicatorsTotal",16)
        describe(result,"profile",coverage(ok,total),
                 f"世界银行 {ok}/{total} 项指标成功检查；每项保留观测年份，本土策略研判按原核验日期。")
    rows=read("public/data/macro-markets.json",{}) or {}
    market=[*rows.get("fx",{}).values(),*rows.get("energy",{}).values()]
    markets_ok=sum(row.get("status")=="verified" for row in market)
    describe(result,"macro-markets",coverage(markets_ok,6),f"油气及汇率 {markets_ok}/6 个官方系列有效，未核实源使用保留值。")
    source_state=(read("public/data/gulf-freight-releases.json",{}) or {}).get("sources",[])
    n_freight=sum(x.get("status")=="verified" for x in source_state)
    describe(result,"freight",coverage(n_freight,len(source_state)),f"运价 {n_freight}/{len(source_state)} 个官方发布入口已检查，不复制授权点位。")
    ops=(read("public/data/operator-financials.json",{}) or {}).get("checks",{})
    ops_n=sum(row.get("status") not in {None,"unavailable"} for row in ops.values())
    describe(result,"operator-financials",coverage(ops_n,len(ops)),f"运营商 {ops_n}/{len(ops)} 个已接入披露目录正常，原财报期间不变。")
    hz=read("data/hormuz-monitor.json",{}) or {}
    if checked(result,"hormuz")["status"]=="ok":
        a=hz.get("meta",{}).get("snapshotAt") or ""
        b=(hz.get("advisories") or {}).get("checkedAt") or (hz.get("advisories") or {}).get("snapshotAt") or ""
        run_date=result["hormuz"]["checkedAt"][:10]
        complete=sum(v[:10]==run_date for v in (a,b))
        describe(result,"hormuz",coverage(complete,2),"霍尔木兹船舶通行与航运公告独立采集；部分来源异常时保留原观测期。")
    ports=read("data/ports-weekly.json",{}) or {}
    describe(result,"ports","ok" if ports.get("ports") else "unavailable",
             "港口 AIS 数据按官方最新日汇总；不以模型估计代替吞吐实绩。")
    social=(read("config/social-audit.json",{}) or {}).get("rows",{})
    ids=sum(row.get("identity")=="confirmed" for row in social.values())
    tg=[r for r in social.values() if r.get("collection")!="link"]
    tg_ok=sum(r.get("collection")=="ok" for r in tg)
    describe(result,"sources",coverage(ids+tg_ok,len(social)+len(tg)),
             f"账号归属本轮复证 {ids}/{len(social)}；Telegram 公开预览 {tg_ok}/{len(tg)} 可采集；其它平台仅列入口。")
    people=read("data/people-source-check.json",{}) or {}
    describe(result,"people",people.get("status","partial"),
             f"职务官方依据 {people.get('reachable',0)}/{people.get('total',0)} 可读；任免与在任日期仍以人工核验为准。")
    data=read("public/data/insights-refresh.json",{}) or {}
    for group in GROUPS:
        state=checked(result,"insights")
        if state["status"]!="ok":
            result[group]=state
            continue
        feeds=[f for f in data.get("feeds",[]) if group in f.get("groups",[])]
        ok=sum(f.get("status")=="ok" for f in feeds)
        cover=(data.get("localization") or {}).get("coverage",{}).get(group,{})
        total,localized=cover.get("total",0),cover.get("translated",0)
        status=coverage(ok,len(feeds))
        if localized<total and status=="ok":status="partial"
        result[group]={**state,"status":status,
          "note":f"官方信源 {ok}/{len(feeds)} 正常；{localized}/{total} 条已有中文，已归类内容同步到子模块。"}
    return result

def aggregate(entries,finished,note):
    results=[r for r in entries if r.get("checkedAt")]
    if not results:return {"checkedAt":None,"status":"not-checked","note":"尚未完成全站检查。"}
    success=any(r["status"] in {"ok","partial"} for r in results)
    full=len(entries)==len(results) and all(r["status"]=="ok" for r in results)
    return {"checkedAt":finished,"status":"ok" if full else "partial" if success else "unavailable","note":note}

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--only",help="Run only listed tasks (diagnostic).")
    cli.add_argument("--offline-translation",action="store_true")
    opt=cli.parse_args()
    selected=opt.only.split(",") if opt.only else list(TASKS)
    if not set(selected)<=set(TASKS):cli.error("unknown task")
    with ThreadPoolExecutor(max_workers=5) as pool:
        result=dict(zip(selected,pool.map(lambda k:run(k,opt.offline_translation),selected)))
    result=annotate(result);finished=now()
    macro=aggregate([checked(result,k) for k in ("macro-markets","freight","ports","hormuz","operator-financials","profile")],finished,
                   "已检查油气、汇率、航运、运营商披露与世界银行指标。GDP、财政等年报沿用官方版本及各自数据日期。")
    profile=checked(result,"profile")
    sources=checked(result,"sources")
    people=checked(result,"people")
    daily_page=aggregate([macro,profile,sources,people,*[checked(result,k) for k in GROUPS]],finished,
                         "首页日更与各页同源；更新状态不等于所有指标都有新一期数据。")
    history=sorted((ROOT/"legacy").glob("w*-*.html"))
    edition={"checkedAt":finished,"status":"edition" if history else "unavailable",
             "note":"简报独立保留正式期次和发布日期；日更官方动态与正文分开，不因巡检改期。"}
    archive={**edition,"note":"已检查归档目录。历史简报保留原期次；只有正式有新一期才入档。"}
    pages={"home":daily_page,"briefings":edition,"archive":archive,"macro":macro,"profile":profile,
           "people":people,"sources":sources,**{k:checked(result,k) for k in GROUPS}}
    manifest={"schema":1,"checkedAt":finished,"pages":pages,"sources":result}
    if opt.only:
        print(json.dumps(manifest,ensure_ascii=False,indent=2))
        return
    tmp=MANIFEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    tmp.replace(MANIFEST)
    print("Pages:",{k:v["status"] for k,v in pages.items()})

if __name__=="__main__":main()
