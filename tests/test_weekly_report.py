import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import date,datetime,timezone
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import check_issue_due as gate
import send_mail as mail
spec=importlib.util.spec_from_file_location("weekly",ROOT/"scripts/weekly-report.py")
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
def row(day, title="伊拉克通信部门公布新动态"):
    return {"date":day,"country":"IQ","title":title,"kind":"官方披露","source":"官方来源","url":"https://example.gov/news"}
class WeeklyTests(unittest.TestCase):
    def test_closed_week_and_year_rollover(self):
        self.assertEqual(w.closed_week(date(2026,12,21)),(date(2026,12,14),date(2026,12,20),"2026-W51"))
        self.assertEqual(w.closed_week(date(2027,1,4))[2],"2026-W53")
        self.assertEqual(w.closed_week(date(2027,1,11))[2],"2027-W01")
        self.assertEqual(gate.get_issue(datetime(2026,12,20,21,0,tzinfo=timezone.utc))[0],"2026-W51")
    def test_baghdad_publication_days(self):
        self.assertEqual(w.publication_date("2026-12-13T21:00:00Z"),date(2026,12,14))
        self.assertEqual(w.publication_date("2026-12-20T21:00:00Z"),date(2026,12,21))
        self.assertIsNone(w.publication_date(None))
    def test_seven_days_and_no_future_or_original_language(self):
        ledger={"days":{"2026-12-14":{"items":[row("2026-12-14"),row("2026-12-14","English pending")]},"2026-12-21":{"items":[row("2026-12-21")]}}}
        r=w.make_report(ledger,date(2026,12,21))
        self.assertEqual(len(r["days"]),7);self.assertEqual(r["stats"]["news"],1)
        self.assertEqual(r["days"][0]["pending"],1)
        self.assertEqual(r["days"][-1]["date"],"2026-12-20")
        self.assertNotIn("English pending",w.render(r));self.assertIn('id="day6"',w.render(r))
    def test_daily_figures_are_closed_below_all_seven_news_sections(self):
        day="2026-12-14"
        metric={"label":"布伦特","date":day,"value":85.39,"unit":"USD/bbl","url":"https://example.gov/oil","status":"官方历史观测"}
        ledger={"days":{day:{"items":[row(day)],"observations":[metric],"metrics":[metric]}}}
        page=w.render(w.make_report(ledger,date(2026,12,21)))
        pos=page.index('<details id="daily-data">')
        self.assertLess(page.index('id="day6"'),pos)
        self.assertLess(page.index("新闻与信息"),pos)
        self.assertNotIn("布伦特",page[:pos])
        self.assertIn("85.39",page[pos:])
        self.assertIn("https://example.gov/oil",page[pos:])
        self.assertNotIn('<details id="daily-data" open',page)
    def test_empty_week_blocks(self):
        with self.assertRaises(SystemExit):w.make_report({"days":{}},date(2026,12,21))
    def test_html_escaping_and_email_summary(self):
        r=w.make_report({"days":{"2026-12-14":{"items":[row("2026-12-14","网络 <script>alert(1)</script>")]}}},date(2026,12,21))
        self.assertNotIn("<script>",w.render(r))
        text=mail.build_email_html(r["issue"],"https://example.org/report",False,r)
        self.assertIn("本期总结",text);self.assertIn("#day6",text);self.assertNotIn("<script>",text)
    def test_email_newsletter_layout_and_original_links(self):
        item=row("2026-12-14")
        r=w.make_report({"days":{"2026-12-14":{"items":[item]}}},date(2026,12,21))
        online="https://example.org/2026-W51.html"
        message=mail.build_email_html(r["issue"],online,False,r)
        self.assertIn('role="presentation"',message)
        self.assertIn('[if mso]',message)
        self.assertIn("本期总结",message)
        self.assertIn("关键动态及来源",message)
        self.assertEqual(message.count("新闻与信息"),7)
        self.assertIn(item["url"],message)
        for i in range(7):
            self.assertIn(f'{online}#day{i}',message)
        self.assertIn(f'{online}#daily-data',message)
        self.assertLess(message.index('id="day6"'),message.index("日度数据附录"))
        self.assertNotIn('cid:briefing-preview',message)
        self.assertIn('cid:briefing-preview',mail.build_email_html(r["issue"],online,True,r))
        r["days"][0]["items"][0]["url"]="javascript:alert(1)"
        self.assertNotIn('href="javascript:',mail.build_email_html(r["issue"],online,False,r))
    def test_email_full_daily_content_matches_archive(self):
        day="2026-12-14"
        items=[{**row(day), "title":f"测试新闻 {i}", "url":f"https://example.org/news/{i}"} for i in range(5)]
        r=w.make_report({"days":{day:{"items":items}}},date(2026,12,21))
        message=mail.build_email_html(r["issue"],"https://example.org/report",False,r)
        archive=w.render(r)
        for it in items:
            self.assertIn(it["title"],message)
            self.assertIn(it["title"],archive)
            self.assertIn(it["url"],message)
        self.assertIn("测试新闻 4",message[message.index('id="day0"'):message.index('id="day1"')])
        self.assertNotIn("查看当日全部",message)
    def test_email_rejects_yearless_and_invalid_dates(self):
        with self.assertRaises(SystemExit):mail.edition("w49-50")
        with tempfile.TemporaryDirectory() as t,patch.object(mail,"ROOT",Path(t)):
            p=Path(t)/"legacy/weekly";p.mkdir(parents=True)
            (p/"2026-W51.json").write_text(json.dumps({"issue":"2026-W51","days":[{"date":"2026-12-14"}]*7}))
            with self.assertRaises(SystemExit):mail.edition("2026-W51")


class EditorialTests(unittest.TestCase):
    def test_reject_retained_wrong_geography_without_losing_legitimate_jordan(self):
        from editorial_analysis import reject
        bad=row("2026-12-21","乔丹完成达阵")
        bad.update(country="JO",source="Yahoo Sports",originalTitle="Jordan Love accounts for 3 TDs")
        good=row("2026-12-21","约旦运营商宣布网络升级")
        good.update(country="JO",source="运营商",originalTitle="Jordan telecom network upgrade",url="https://example.gov/jo")
        self.assertTrue(reject(bad));self.assertFalse(reject(good))
        report=w.make_report({"days":{"2026-12-21":{"items":[bad,good]}}},date(2026,12,28))
        self.assertEqual(report["stats"]["news"],1)
        self.assertEqual(report["days"][0]["pending"],0)
        self.assertIn("约旦运营商",w.render(report))
        self.assertNotIn("乔丹完成达阵",w.render(report))

    def test_model_enrichment_is_bounded_validated_and_cached(self):
        from editorial_analysis import enrich
        r=row("2026-12-22","伊拉克通信网络升级")
        r["originalTitle"]="Iraq telecom upgrade"
        data={"2026-12-22":{"items":[r]}}
        a={"sector":"运营商与网络","facts":"消息只披露了通信网络升级，尚无更多详情。","impact":"运营商有可能评估光传输与网络优化需求。","outlook":"后续如果公布范围，才可评估项目资金与实施时间。","watch":"核对客户信息、正式招标公告与技术要求。"}
        calls=[]
        def fake(payload,*args):
            calls.append(payload)
            return [{"id":[],**a},{"id":payload[0]["id"],**a}]
        with patch.dict("os.environ",{"LLM_API_KEY":"fake","LLM_BASE_URL":"https://api.moonshot.cn/v1"}):
            enrich(data,date(2026,12,22),client=fake,fetch=lambda r:"")
            self.assertEqual(calls,[])
            evidence="The operator published a network upgrade statement. The announcement does not identify procurement scope, supplier, or funding."
            enrich(data,date(2026,12,22),client=fake,fetch=lambda r:evidence)
            enrich(data,date(2026,12,22),client=fake,fetch=lambda r:evidence)
        self.assertEqual(len(calls),1)
        self.assertEqual(r["analysis"]["basis"],"来源正文")
        self.assertEqual(r["analysis"]["confidence"],"待后续验证")
        # Verified original links, separate analysis labels, no changed mail cadence.
        rep=w.make_report({"days":data},date(2026,12,28));web=w.render(rep);email=mail.build_email_html(rep["issue"],"https://example.org/issue",False,rep)
        for out in (web,email):
            self.assertIn("对我们的启示",out)
            self.assertIn("趋势预判",out)
            self.assertIn("https://example.gov/news",out)
            self.assertEqual(out.count(a["impact"]),1)
            self.assertIn("跟踪建议",out)

    def test_unverified_numbers_and_api_failure_leave_raw_news(self):
        from editorial_analysis import enrich
        r=row("2026-12-22","伊拉克通信网络升级");r["originalTitle"]="Iraq telecom upgrade"
        data={"2026-12-22":{"items":[r]}}
        a={"sector":"运营商与网络","facts":"通信网络升级将投资500万美元。","impact":"运营商有可能评估光传输与网络优化需求。","outlook":"后续如果公布范围，才可评估项目资金与实施时间。","watch":"核对客户信息、正式招标公告与技术要求。"}
        with patch.dict("os.environ",{"LLM_API_KEY":"fake","LLM_BASE_URL":"https://api.moonshot.cn/v1"}):
            enrich(data,date(2026,12,22),client=lambda p,*args:[{"id":p[0]["id"],**a}],fetch=lambda r:"")
            self.assertNotIn("analysis",r)
            enrich(data,date(2026,12,22),client=lambda *args:(_ for _ in ()).throw(RuntimeError()),fetch=lambda r:"")
        self.assertEqual(r["title"],"伊拉克通信网络升级")
        self.assertNotIn("analysis",r)

if __name__=="__main__":unittest.main()

class AnalysisStarterTests(unittest.TestCase):
    def test_seed_has_all_three_markets_and_dated_source(self):
        seeds=json.loads((ROOT/"config/daily-editorial-seed.json").read_text())
        self.assertEqual({r["country"] for r in seeds},{"IQ","JO","LB","GLOBAL"})
        doc={"days":{}}
        for r in seeds:
            self.assertTrue(w.safe_url(r["url"]))
            self.assertTrue(w.normalize(r.get("analysis"),"来源正文","编辑核验研判") or w.is_zh(r.get("summaryZh")))
            doc["days"].setdefault(r["date"],{"items":[]})["items"].append(r)
        rep=w.make_report(doc,date(2026,12,28))
        self.assertEqual(rep["stats"]["news"],len({r.get("eventId") or r["url"] for r in seeds}))
        fire=[r for day in rep["days"] for r in day["items"] if r.get("eventId")=="IQ-2026-12-26-baiji-oil-fire"]
        self.assertEqual(len(fire),1)
        self.assertTrue(fire[0]["url"].endswith("1333471"))
        self.assertTrue({"1333429","1333432"} <= {r["url"].split("=")[-1] for r in fire[0]["supportingSources"]})
        self.assertIn("未核实原油运输或出口中断",fire[0]["summaryZh"])
        self.assertEqual(len(rep["days"]),7)
        self.assertTrue(any("重点趋势预判" in line for line in rep["summary"]))


class FocusTests(unittest.TestCase):
    def test_current_and_closed_week_remain_separate_and_rank_all_days(self):
        from weekly_focus import current_focus
        rows=[{**row("2026-12-21",f"运营商网络升级项目{i}"),"url":f"https://example.org/upgrade/{i}"} for i in range(17)]
        days={"2026-12-20":{"items":[row("2026-12-20","旧一期新闻")]},"2026-12-21":{"items":rows},"2026-12-22":{"items":[{**row("2026-12-22","政府批准经济预算"),"url":"https://example.org/budget"}]},"2026-12-27":{"items":[row("2026-12-27","未来日期")]} }
        focus=current_focus(days,date(2026,12,22))
        self.assertEqual(focus["issue"],"2026-W52")
        self.assertEqual(len(focus["highlights"]),12)
        self.assertIn("政府批准经济预算",[r["title"] for r in focus["highlights"]])
        self.assertTrue(all("2026-12-21"<=r["date"]<="2026-12-22" for r in focus["highlights"]))
        final=w.make_report({"days":days},date(2026,12,28))
        self.assertTrue(all("2026-12-21"<=r["date"]<="2026-12-27" for r in final["highlights"]))
        self.assertEqual(len(final["highlights"]),12)
        self.assertEqual(current_focus(days,date(2026,12,28))["highlights"],[])
    def test_duplicate_titles_and_routine_not_selected(self):
        from weekly_focus import ranked
        a=row("2026-12-21","运营商网络升级")
        b={**a,"url":"https://example.org/duplicate"}
        c={**a,"title":"央行表彰退休人员","url":"https://example.org/routine"}
        self.assertEqual(len(ranked([a,b,c])),1)

    def test_available_body_translation_validated_and_scoped(self):
        from editorial_analysis import translate_source_summaries
        r=row("2026-12-22","政府推出银行改革方案")
        r["originalTitle"]="Iraq government announced banking reform"
        body="The government announced banking reform, including consultation with banks. It did not publish a budget or contract."
        rows={r["date"]:{"items":[r]}}
        with patch.dict("os.environ",{"LLM_API_KEY":"fake","LLM_BASE_URL":"https://api.moonshot.cn/v1"}):
            translate_source_summaries(rows,date(2026,12,23),body_by_url={r["url"]:body},client=lambda p,*_:[{"id":p[0]["id"],"summaryZh":"政府与银行沟通改革方案，未发布预算金额或合同。"}])
        self.assertIn("未发布预算",r["summaryZh"])
        self.assertNotIn("analysis",r)

    def test_official_pcm_html_requires_dated_article(self):
        from pcm_news import parse_html
        raw='<a href="https://pcm.gov.lb/government-news/123/" class="archive-post-grid-link"><span class="archive-post-grid-date">22 كانون الأول 2026</span><h2 class="archive-post-grid-title">وزارة الاتصالات</h2><p class="archive-post-grid-excerpt">public article excerpt</p></a><a href="https://pcm.gov.lb/news/456/"><h2 class="archive-post-grid-title">No date</h2></a>'
        rows=parse_html(raw)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["date"],"2026-12-22")
        self.assertEqual(rows[0]["url"],"https://pcm.gov.lb/government-news/123/")

class NewsQualityTests(unittest.TestCase):
    def test_unverified_feed_cannot_enter_report_or_focus(self):
        from news_quality import reason,sanitize
        a={**row("2026-12-24","俄勒冈州学校补贴"),"country":"LB","source":"Lebanon Local","originalTitle":"Oregon school stipends - Lebanon Local","url":"https://news.google.com/rss/articles/a"}
        b={**row("2026-12-23","旧约旦科技政策"),"country":"JO","source":"Petra","originalTitle":"Jordan digital policy - Petra","url":"https://news.google.com/rss/articles/b"}
        c={**row("2026-12-23","约旦TRC通信网络新进展"),"country":"JO","url":"https://www.petra.gov.jo/en/news/real","originalTitle":"Jordan TRC new project","dateVerified":True}
        clean,bad=sanitize([a,b,c],date(2026,12,26))
        self.assertEqual(clean,[c]);self.assertEqual(len(bad),2)
        self.assertEqual(len(w.make_report({"days":{"2026-12-24":{"items":[a]},"2026-12-23":{"items":[b,c]}}},date(2026,12,28))["highlights"]),1)
    def test_equal_event_titles_across_days_group_supporting_sources(self):
        from news_quality import event_rows
        a={**row("2026-12-21","同一漫游协议已经签署"),"eventId":"roaming","url":"https://example.gov/a","summaryZh":"已核实的原文摘要"}
        b={**a,"date":"2026-12-22","url":"https://example.gov/b","source":"第二来源","summaryZh":""}
        result=event_rows([a,b]);self.assertEqual(len(result),1);self.assertEqual(result[0]["date"],a["date"]);self.assertEqual(result[0]["supportingSources"][0]["url"],b["url"])
        rep=w.make_report({"days":{a["date"]:{"items":[a]},b["date"]:{"items":[b]}}},date(2026,12,28))
        self.assertEqual(rep["stats"]["news"],1)
        self.assertIn(b["url"],mail.build_email_html(rep["issue"],"https://example.org/report",False,rep))
    def test_petra_original_date_and_title_not_archive_requested_date(self):
        from publisher_news import petra_cards
        from bs4 import BeautifulSoup
        html='<div class="card-news"><div class="news-card-content"><a href="https://www.petra.gov.jo/en/news/a"><h4>Jordan digital economy</h4><span class="card-date">23/12/2026 | 10:00</span></a></div></div><div class="card-news"><div class="news-card-content"><a href="https://www.petra.gov.jo/en/news/b"><h4>Jordan cyber campaign</h4><span class="card-date">01/10/2026</span></a></div></div>'
        rows=petra_cards(BeautifulSoup(html,"html.parser"),"2026-12-23")
        self.assertEqual(len(rows),1);self.assertTrue(rows[0]["dateVerified"])
    def test_salam_role_and_title_only_analysis_cleanup(self):
        from news_quality import sanitize
        a={**row("2026-12-23","萨拉姆总统呼吁召开紧急会议"),"country":"LB","url":"https://pcm.gov.lb/news/45284/","analysis":{"basis":"标题"}}
        good,bad=sanitize([a],date(2026,12,26));self.assertEqual(good[0]["title"],"萨拉姆总理呼吁召开紧急会议");self.assertNotIn("analysis",good[0])

    def test_fresh_pcm_translation_is_corrected_before_ledger_archive_and_email(self):
        from types import SimpleNamespace
        day="2026-12-27"
        raw={**row(day,""),"country":"LB","url":"https://pcm.gov.lb/news/45373/",
             "originalTitle":"الرئيس سلام والرئيس عون يدينان قطع الطرق","dateVerified":True}
        fake=SimpleNamespace(valid=w.is_zh,request_batch=lambda *args:{
            raw["originalTitle"]:"萨拉姆总统和奥恩总统谴责道路封锁"})
        with tempfile.TemporaryDirectory() as t,patch.object(w,"LEDGER",Path(t)/"ledger.json"),patch.object(w,"candidates",return_value={raw["url"]:raw}),patch.object(w,"localizer",return_value=fake),patch.object(w,"enrich"),patch.object(w,"translate_source_summaries"),patch.object(w,"observed_metrics"),patch.dict("os.environ",{"LLM_API_KEY":"fake","LLM_BASE_URL":"https://api.moonshot.cn/v1"}):
            ledger=w.update_daily(date(2026,12,28),record_snapshot=False)
        title=ledger["days"][day]["items"][0]["title"]
        self.assertEqual(title,"萨拉姆总理和奥恩总统谴责道路封锁")
        rep=w.make_report(ledger,date(2026,12,28))
        for rendered in (w.render(rep),mail.build_email_html(rep["issue"],"https://example.org/report",False,rep)):
            self.assertIn(title,rendered)
            self.assertNotIn("萨拉姆总统",rendered)
