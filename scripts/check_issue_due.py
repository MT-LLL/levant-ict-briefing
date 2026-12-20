#!/usr/bin/env python3
"""Select the last fully completed Baghdad ISO week; never select a future period."""
import os
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def get_issue(now):
    local=now.astimezone(ZoneInfo("Asia/Baghdad"))
    first=local.date()-timedelta(days=local.weekday()+7)
    year,week,_=first.isocalendar()
    return f"{year}-W{week:02d}",first,first+timedelta(days=6)
def main():
    now=datetime.now(ZoneInfo("Asia/Baghdad"));issue,start,end=get_issue(now)
    # One attempt per edition, including reruns. Never fall back to the old issue.
    reserved=(ROOT/"data/weekly-mail-reservations"/f"{issue}.json").exists()
    eligible=not reserved and not (now.weekday()==0 and now.hour<9)
    values={"due":str(eligible).lower(),"issue":issue,"start":str(start),"end":str(end),"message":f"{issue} {start}–{end}: "+("ready" if eligible else "reserved or before 09:00 Baghdad")}
    for k,v in values.items(): print(f"{k}={v}")
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            for k,v in values.items():f.write(f"{k}={v}\n")
if __name__=="__main__":main()
