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
    # Match the attachment's visual hierarchy and full content rather than
    # summarising it into a second template. Use inline styles and tables
    # instead of semantic layout/CSS that desktop Outlook may strip.
    esc = lambda x: html.escape(str(x if x is not None else ""), quote=True)
    online = esc(online_url)
    font = "Arial,'Microsoft YaHei',sans-serif"
    body = f"font-family:{font};font-size:15px;line-height:1.65;color:#15324d;"
    table = 'role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"'
    link_style = "color:#185fa5;text-decoration:underline;"
    small_style = "font-size:12px;line-height:1.5;color:#567086;"
    countries = {"IQ": "伊拉克", "JO": "约旦", "LB": "黎巴嫩", "GLOBAL": "全球 / 友商"}
    weekdays = "一二三四五六日"
    days = report["days"]
    period = esc(report.get("period") or f'{days[0]["date"]} 至 {days[-1]["date"]}（巴格达时间）')
    generated = esc(report.get("generated", ""))
    pub = f" · 发布日期 {generated}" if generated else ""
    def link(url, label, fallback=online):
        target = esc(url) if isinstance(url, str) and re.match(r"^https?://[^\s]+$", url, re.I) else fallback
        return f'<a href="{target}" style="{link_style}">{esc(label)}</a>'
    def news(row,include_analysis=True):
        metadata = " · ".join(esc(x) for x in (countries.get(row.get("country"), row.get("country", "")), row.get("source", ""), row.get("kind", "")) if x)
        a=row.get("analysis") if include_analysis else None;details=""
        if a:
            labels={"facts":"新闻事实","impact":"对我们的启示","outlook":"趋势预判","watch":"跟踪建议"}
            details=f'<table {table} bgcolor="#f0f7fa" style="margin-top:7px;border-left:3px solid #278098;"><tr><td style="padding:9px 12px;{body}"><span style="{small_style}">{esc(a.get("sector"))} · {esc(a.get("origin"))} · 依据：{esc(a.get("basis"))}</span>'+''.join(f'<p style="margin:6px 0;"><b>{label}：</b>{esc(a.get(key))}</p>' for key,label in labels.items())+'</td></tr></table>'
        if not a:
            source_analysis=row.get("analysis") or {}
            source_summary=row.get("summaryZh") or (source_analysis.get("facts") if source_analysis.get("basis")=="来源正文" else "")
            if source_summary:details=f'<p style="margin:6px 0;">{esc(source_summary)}</p>'
        return f'<li style="margin:9px 0;{body}"><b>{esc(row.get("title", ""))}</b><br><span style="{small_style}">{metadata} · {link(row.get("url"), "原文")}{"".join(" · "+link(i.get("url"),i.get("source","补充信源")) for i in row.get("supportingSources",[]) if isinstance(i.get("url"),str) and re.match(r"^https?://",i["url"]))}</span>{details}</li>'
    def ul(items, empty="暂无经中文化的该日新闻；不代表没有事件。"):
        return f'<ul style="padding-left:22px;margin:9px 0 0;{body}">{items or f"<li>{esc(empty)}</li>"}</ul>'
    def heading(text, size=21, level=2):
        return f'<h{level} style="margin:0 0 12px;font-family:{font};font-size:{size}px;line-height:1.25;color:#15324d;font-weight:bold;">{esc(text)}</h{level}>'
    def section(content, section_id=""):
        ident = f' id="{esc(section_id)}"' if section_id else ""
        return f'<tr><td style="padding:0 0 16px;"><table {table} bgcolor="#ffffff" style="border:1px solid #dfe8f3;border-radius:12px;"><tr><td{ident} style="padding:20px;{body}">{content}</td></tr></table></td></tr>'
    summary = ul("".join(f'<li style="margin:9px 0;">{esc(s)}</li>' for s in report["summary"]), "暂无本期总结。")
    featured={r["url"] for r in report["highlights"]}
    highlights = ul("".join(news(r) for r in report["highlights"]), "暂无关键动态。")
    nav = " &nbsp; ".join(f'<a href="{online}#day{i}" style="display:inline-block;background:#e5effa;padding:6px 12px;margin:4px;color:#185fa5;text-decoration:none;border-radius:8px;">{esc(d["date"][5:])}</a>' for i,d in enumerate(days))
    sections = section(heading("本期总结")+summary+'<div style="padding-top:18px;">'+heading("关键动态及来源",18,3)+highlights+'</div>'+f'<div style="padding-top:12px;">{nav}</div>')
    for i,d in enumerate(days):
        count = f'中文动态 {len(d["items"])} 条 · 待译 {d.get("pending",0)} 条'
        title = f'{d["date"]} · 周{weekdays[i]}'
        # Every item is included in the message body, not just three headlines.
        sections += section(heading(title)+f'<p style="margin:0 0 12px;{body}">{count}</p>'+heading("新闻与信息",18,3)+ul("".join(news(row,row.get("url") not in featured) for row in d["items"])), f"day{i}")
    # Outlook and other clients do not reliably support collapsible details.
    # Keep data below all news, with a direct link to the original folded appendix.
    sections += section(heading("日度数据附录",18,2)+f'<p style="margin:0;{body}">官方汇率、油气价格与巡检快照已统一放在原版周报底部，默认折叠。 <a href="{online}#daily-data" style="{link_style}">打开日度数据附录 →</a></p>')
    preview = ""
    if has_preview:
        preview = section(f'<a href="{online}"><img src="cid:briefing-preview" alt="周报原版预览" width="720" style="display:block;width:100%;max-width:720px;height:auto;border:0;"></a>')
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>黎凡特 ICT 周报 · {esc(issue)}</title></head>
<body bgcolor="#f4f7fb" style="margin:0;background:#f4f7fb;{body}"><table {table} bgcolor="#f4f7fb"><tr><td align="center" style="padding:12px 9px;">
<!--[if mso]><table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"><tr><td><![endif]-->
<table {table} style="max-width:980px;margin:auto;{body}">
<tr><td style="padding:0 0 16px;"><table {table} bgcolor="#123c65" style="border-radius:12px;"><tr><td style="padding:24px;color:#ffffff;font-family:{font};">
<h1 style="font-size:26px;line-height:1.25;color:#ffffff;margin:0 0 10px;">黎凡特 ICT 周报 · {esc(issue)}</h1>
<p style="font-size:15px;line-height:1.65;margin:0 0 6px;color:#ffffff;">{period}{pub}</p>
<p style="font-size:15px;margin:0 0 10px;color:#ffffff;">伊拉克 · 约旦 · 黎巴嫩</p>
<p style="font-size:13px;margin:0;"><a href="{online}" style="color:#e5effa;text-decoration:underline;">查看原版周报 ↗</a></p>
</td></tr></table></td></tr>
{sections}{preview}
<tr><td style="padding:0 8px 14px;{small_style}">动态数据按当时留存快照展示，观测日期与检查时间独立。新闻链接指向原始发布入口；未译内容不显示。完整原版 HTML 随邮件附送。</td></tr></table>
<!--[if mso]></td></tr></table><![endif]-->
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
