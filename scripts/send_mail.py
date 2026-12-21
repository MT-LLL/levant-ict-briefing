#!/usr/bin/env python3
"""Send only the explicitly selected, deployed, completed weekly report."""

import argparse
import hashlib
import html
import json
import os
import re
import smtplib
import time
import urllib.request
from email.header import Header
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from datetime import date,timedelta

ROOT = Path(__file__).resolve().parent.parent
SEND_INTERVAL = 3
PREVIEW_PATH = ROOT / "data" / "briefing-preview.png"


def edition(issue):
    if not re.fullmatch(r"\d{4}-W\d{2}",issue or ""):
        raise SystemExit("A year-aware weekly issue is required; never select a previous edition.")
    path=ROOT/"legacy"/"weekly"/f"{issue}.html"
    report=json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    if report.get("issue")!=issue or len(report.get("days",[]))!=7:
        raise SystemExit("Edition does not have exactly seven calendar days.")
    year,week=map(int,issue.replace("-W","-").split("-"))
    start=date.fromisocalendar(year,week,1)
    if [d.get("date") for d in report["days"]]!=[(start+timedelta(days=i)).isoformat() for i in range(7)]:
        raise SystemExit("Week dates do not match the edition ID; email blocked.")
    return path,report


def verify_published(path):
    online=f"https://mt-lll.github.io/levant-ict-briefing/archive/{path.name}"
    data=path.read_bytes()
    with urllib.request.urlopen(online+"?edition="+hashlib.sha256(data).hexdigest(),timeout=25) as resp:
        remote=resp.read()
    if remote!=data:
        raise SystemExit("Live HTML does not match edition; email blocked.")
    return online,data.decode("utf-8")

def parse_recipients():
    raw = os.environ.get("MAIL_TO", "")
    recipients = [addr.strip() for addr in re.split(r"[,;\n]", raw) if addr.strip()]
    if not recipients:
        raise SystemExit("MAIL_TO 为空：请在 Secrets 中配置收件人")
    return recipients


def build_email_html(issue, online_url, has_preview, report):
    # Email clients (including desktop Outlook) have limited CSS support.
    # Use presentation tables, inline type/spacing, and no scripts or CSS-dependent controls.
    esc = lambda x: html.escape(str(x if x is not None else ""), quote=True)
    online = esc(online_url)
    days = report["days"]
    period = esc(report.get("period") or f'{days[0]["date"]} 至 {days[-1]["date"]}（巴格达时间）')
    countries = {"IQ": "伊拉克", "JO": "约旦", "LB": "黎巴嫩", "GLOBAL": "全球 / 友商"}
    labels = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    news_count = sum(len(d["items"]) for d in days)
    country_counts = {k: sum(r.get("country") == k for d in days for r in d["items"]) for k in countries}
    pending = sum(d.get("pending", 0) for d in days)
    font = "Arial,'Microsoft YaHei','PingFang SC',sans-serif"
    body = f"font-family:{font};font-size:15px;line-height:1.65;color:#243447;"
    table = 'role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"'
    def safe_link(url, fallback):
        return esc(url) if isinstance(url, str) and re.match(r"^https?://[^\s]+$", url, re.I) else fallback
    def headline(row, fallback):
        title = esc(row.get("title", ""))
        target = safe_link(row.get("url"), fallback)
        source = esc(row.get("source", ""))
        return f'<a href="{target}" style="color:#162f49;font-weight:600;text-decoration:none;line-height:1.65;">{title}</a>' + (f'<br><span style="font-size:12px;color:#62758a;">{source}</span>' if source else "")
    def section_label(n, name, desc=""):
        sub = f'<br><span style="font-size:12px;color:#64748b;">{desc}</span>' if desc else ""
        return f'<tr><td style="padding:24px 24px 10px;"><span style="font-size:12px;font-weight:bold;color:#157784;letter-spacing:1px;">{n}</span>&nbsp;<span style="font-size:19px;line-height:1.4;font-weight:bold;color:#123650;">{name}</span>{sub}</td></tr>' 
    summary_rows = ""
    for text in report.get("summary", []):
        label, sep, detail = str(text).partition("：")
        if sep and label in ("伊拉克", "约旦", "黎巴嫩", "全球/友商"):
            summary_rows += f'<tr><td style="padding:12px 14px;border-bottom:1px solid #e4ebf1;{body}"><span style="font-size:12px;font-weight:bold;color:#157784;">{esc(label)}</span><br>{esc(detail)}</td></tr>'
        else:
            summary_rows += f'<tr><td style="padding:10px 14px;border-bottom:1px solid #e4ebf1;{body}">{esc(text)}</td></tr>'
    highlight_rows = ""
    for row in report.get("highlights", []):
        country = esc(countries.get(row.get("country"), row.get("country", "")))
        highlight_rows += f'<tr><td valign="top" style="width:82px;padding:11px 10px 11px 12px;border-bottom:1px solid #e4ebf1;font-size:12px;font-weight:bold;color:#157784;">{country}</td><td valign="top" style="padding:11px 12px 11px 0;border-bottom:1px solid #e4ebf1;{body}">{headline(row, online)}</td></tr>'
    daily = ""
    for i, d in enumerate(days):
        anchor = f"{online}#day{i}"
        items = d["items"]
        rows = "".join(f'<tr><td valign="top" width="20" style="padding:9px 0 9px 12px;color:#157784;font-size:15px;">•</td><td style="padding:9px 12px 9px 0;border-bottom:1px solid #e8edf2;{body}">{headline(row, anchor)}</td></tr>' for row in items[:3])
        if not rows:
            rows = '<tr><td colspan="2" style="padding:12px;color:#64748b;font-size:14px;">暂无已译动态；不代表没有事件。</td></tr>'
        pending_text = f' · 待译 {d.get("pending", 0)} 条' if d.get("pending") else ""
        count = f"{len(items)} 条中文动态{pending_text}"
        more = f'查看当日全部 {len(items)} 条动态' if items else "查看当日记录"
        daily += f'''<tr><td style="padding:0 24px 14px;"><table {table} style="border:1px solid #dce5ee;">
          <tr><td bgcolor="#edf4f9" style="padding:12px 14px;border-left:4px solid #157784;"><strong style="font-size:15px;color:#123650;">{esc(d["date"])} · {labels[i]}</strong><br><span style="font-size:12px;color:#52677c;">{count}</span></td></tr>
          <tr><td><table {table}>{rows}</table></td></tr>
          <tr><td style="padding:11px 14px;"><a href="{anchor}" style="font-size:13px;color:#087d88;text-decoration:underline;font-weight:bold;">{more} →</a></td></tr>
        </table></td></tr>'''
    metrics = [(news_count, "中文动态"), (len(days), "覆盖日期（天）"), (pending, "待译条目")]
    tiles = "".join(f'<td width="33%" valign="top" align="center" bgcolor="#edf4f9" style="padding:12px 4px;border:2px solid #ffffff;"><strong style="font-size:27px;color:#123650;">{value}</strong><br><span style="font-size:12px;color:#52677c;">{label}</span></td>' for value,label in metrics)
    market_line = "　·　".join(f"{countries[k]} {v}" for k,v in country_counts.items())
    preview = ""
    if has_preview:
        preview = f'<tr><td style="padding:16px 24px;"><a href="{online}"><img src="cid:briefing-preview" alt="周报原版预览" width="630" style="width:100%;max-width:630px;height:auto;display:block;border:0;"></a></td></tr>'
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>黎凡特 ICT 周报 · {esc(issue)}</title></head>
<body bgcolor="#edf2f6" style="margin:0;padding:0;background:#edf2f6;{body}">
<table {table} bgcolor="#edf2f6"><tr><td align="center" style="padding:12px 8px;">
<!--[if mso]><table role="presentation" width="680" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
<table {table} bgcolor="#ffffff" style="max-width:680px;margin:auto;background:#ffffff;{body}">
<tr><td bgcolor="#123650" style="padding:24px;color:#ffffff;border-top:5px solid #2bb3b8;">
  <div style="font-size:12px;letter-spacing:1.4px;font-weight:bold;color:#a9e4e5;">LEVANT ICT INTELLIGENCE · WEEKLY EDITION</div>
  <div style="font-size:26px;line-height:1.35;font-weight:bold;padding:10px 0 4px;">黎凡特地区 ICT 周报</div>
  <div style="font-size:15px;color:#dbe7f1;">{esc(issue)} &nbsp;|&nbsp; {period}</div>
  <div style="font-size:12px;color:#c2d5e5;margin-top:12px;">伊拉克代表处 · 李辉 00621351 · MSSD AI团队</div>
</td></tr>
<tr><td style="padding:18px 24px 0;"><table {table}><tr>{tiles}</tr></table>
<div style="font-size:12px;color:#52677c;padding-top:8px;">{esc(market_line)} 条</div></td></tr>
<tr><td style="padding:18px 24px 2px;"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td bgcolor="#157784" style="padding:12px 20px;"><a href="{online}" style="color:#ffffff;font-weight:bold;font-size:15px;text-decoration:none;">阅读完整周报 →</a></td></tr></table></td></tr>
{section_label("01", "本期总结")}
<tr><td style="padding:0 24px;"><table {table} bgcolor="#f7fafc" style="border:1px solid #dce5ee;">{summary_rows}</table></td></tr>
{section_label("02", "重点新闻", "点击标题打开来源")}
<tr><td style="padding:0 24px;"><table {table} style="border:1px solid #dce5ee;">{highlight_rows or '<tr><td style="padding:12px;color:#64748b;">暂无重点动态。</td></tr>'}</table></td></tr>
{section_label("03", "七天新闻速览", "每天展示至多三条，其余新闻可打开当天明细查看。")}
{daily}
{preview}
<tr><td bgcolor="#f1f5f9" style="padding:18px 24px;border-top:1px solid #dce5ee;"><div style="font-size:13px;font-weight:bold;color:#123650;">完整资料与日度数据</div><div style="font-size:13px;line-height:1.7;color:#52677c;">邮件附件为完整 HTML 周报；汇率、油气及信源巡检数据统一放在网页底部的折叠附录中。原始信源链接需联网打开。</div><div style="padding-top:10px;"><a href="{online}#daily-data" style="font-size:13px;color:#087d88;font-weight:bold;text-decoration:underline;">查看日度数据附录 →</a></div></td></tr>
<tr><td bgcolor="#123650" align="center" style="padding:13px;font-size:12px;color:#c2d5e5;">LEVANT ICT INTELLIGENCE &nbsp;·&nbsp; MSSD AI TEAM</td></tr>
</table><!--[if mso]></td></tr></table><![endif]-->
</td></tr></table></body></html>'''


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--issue",required=True)
    cli.add_argument("--verify-only",action="store_true")
    args=cli.parse_args()
    path,report=edition(args.issue)
    filename=path.name
    issue=args.issue
    online_url,source_html=verify_published(path)
    if args.verify_only:
        print("Verified live edition:",issue)
        return
    # Reservation is durably committed by the workflow before SMTP is used.
    reservation=ROOT/"data"/"weekly-mail-reservations"/f"{issue}.json"
    if not reservation.is_file():
        raise SystemExit("Missing durable reservation; email blocked.")
    marker=json.loads(reservation.read_text())
    if marker.get("issue")!=issue or marker.get("state")!="reserved" or marker.get("run_id")!=os.getenv("GITHUB_RUN_ID") or marker.get("run_attempt")!=os.getenv("GITHUB_RUN_ATTEMPT"):
        raise SystemExit("Already attempted or reservation not owned by this run; email blocked.")
    print(f"本期周报：{filename}")

    has_preview = PREVIEW_PATH.exists() and PREVIEW_PATH.stat().st_size > 0
    print("截图预览：", "已生成" if has_preview else "未找到，将仅发送链接和附件")
    email_html = build_email_html(issue, online_url, has_preview, report)

    sender = os.environ["SMTP_USER"]
    recipients = parse_recipients()
    print(f"收件人：{len(recipients)} 人")
    failed = []
    with smtplib.SMTP_SSL("smtp.qq.com", 465) as s:
        s.login(sender, os.environ["SMTP_PASS"])
        for i, addr in enumerate(recipients, 1):
            msg = MIMEMultipart("mixed")
            msg["Subject"] = Header(f"Levant ICT 周报 · {issue}", "utf-8")
            msg["From"] = sender
            msg["To"] = addr

            related = MIMEMultipart("related")
            related.attach(MIMEText(email_html, "html", "utf-8"))
            if has_preview:
                with open(PREVIEW_PATH, "rb") as f:
                    image = MIMEImage(f.read(), _subtype="png")
                image.add_header("Content-ID", "<briefing-preview>")
                image.add_header("Content-Disposition", "inline", filename="briefing-preview.png")
                related.attach(image)
            msg.attach(related)

            attachment = MIMEApplication(source_html.encode("utf-8"), _subtype="html")
            attachment.add_header("Content-Disposition", "attachment", filename=filename)
            msg.attach(attachment)
            try:
                refused=s.sendmail(sender, [addr], msg.as_string())
                if refused: raise RuntimeError("SMTP refused this recipient")
                print(f"[{i}/{len(recipients)}] ✓ {addr}")
            except Exception as e:
                failed.append((addr, str(e)))
                print(f"[{i}/{len(recipients)}] ✗ {addr}: {e}")
            if i < len(recipients):
                time.sleep(SEND_INTERVAL)

    print(f"\n发送完成：成功 {len(recipients) - len(failed)}，失败 {len(failed)}")
    if failed:
        for addr, err in failed:
            print(f"  失败：{addr} — {err}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
