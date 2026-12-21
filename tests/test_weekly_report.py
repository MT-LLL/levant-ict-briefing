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
if __name__=="__main__":unittest.main()
