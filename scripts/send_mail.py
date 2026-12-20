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
    summary = "".join("<li>"+html.escape(x)+"</li>" for x in report["summary"])
    days = ""
    for i,d in enumerate(report["days"]):
        headlines = "".join("<li>"+html.escape(row["title"])+"</li>" for row in d["items"][:3])
        days += f'<li><a href="{online_url}#day{i}">{html.escape(d["date"])}</a>：{len(d["items"])} 条中文动态<ul>{headlines or "<li>暂无已译动态</li>"}</ul></li>'
    preview = ""
    if has_preview:
        preview = f"""
        <a href="{online_url}" target="_blank" style="display:block;text-decoration:none;">
          <img src="cid:briefing-preview" alt="周报原版预览"
               style="display:block;width:100%;max-width:960px;height:auto;border:1px solid #e5e7eb;border-radius:8px;" />
        </a>"""
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><body style="margin:0;padding:0;background:#f4f6f8;font-family:Arial,'Microsoft YaHei',sans-serif;">
  <div style="max-width:980px;margin:0 auto;padding:24px 16px;">
    <div style="background:#0b315b;color:#ffffff;padding:24px;border-radius:10px 10px 0 0;">
      <div style="font-size:22px;font-weight:bold;">黎凡特地区 ICT 周报</div>
      <div style="font-size:14px;margin-top:8px;color:#dbeafe;">{issue} · 伊拉克代表处 李辉 00621351 · MSSD AI团队</div>
    </div>
    <div style="background:#ffffff;padding:20px;border:1px solid #e5e7eb;">
      <p style="font-size:14px;color:#374151;line-height:1.8;margin:0 0 16px;">
        点击下方链接，即可在浏览器中打开<strong>与网站完全一致、可交互的原版简报</strong>。
        邮件附件也包含原版 HTML，可下载后离线打开。
      </p>
      <p style="text-align:center;margin:0 0 18px;">
        <a href="{online_url}" target="_blank"
           style="display:inline-block;background:#185FA5;color:#ffffff;text-decoration:none;padding:12px 26px;border-radius:7px;font-size:15px;font-weight:bold;">
          打开可交互原版简报 →
        </a>
      </p>
      <h3>本期总结</h3><ul>{summary}</ul><h3>七天明细</h3><ul>{days}</ul>
      {preview}
      <p style="font-size:12px;color:#6b7280;line-height:1.7;margin:16px 0 0;">
        邮件附件为原版 HTML，七天新闻和数据可离线阅读；原始信源链接需联网打开。
      </p>
    </div>
  </div>
</body></html>"""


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
