#!/usr/bin/env python3
"""Send one job-enquiry email (with CV) per recruiter via YOUR SMTP, one every 30s.

Dry run by default. Use --send to really send. Runs until the queue is empty, the
daily cap is hit, or a file named STOP exists in this folder (create it when you
get a job:  touch STOP).
"""
from __future__ import annotations
import argparse, csv, os, smtplib, ssl, sys, time, uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, formataddr, make_msgid
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOG = BASE / "outreach_log.csv"
UNSUB = BASE / "unsubscribed.txt"
STOP = BASE / "STOP"
FIELDS = ["timestamp_utc", "email", "company", "status", "detail"]

def load_env(path: Path):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

def norm(e): return (e or "").strip().lower()

def read_log():
    sent, today = set(), 0
    if LOG.exists():
        day = datetime.now(timezone.utc).date().isoformat()
        for r in csv.DictReader(LOG.open(newline="", encoding="utf-8")):
            if r["status"] in ("sent", "rejected"):
                sent.add(norm(r["email"]))
            if r["status"] == "sent" and r["timestamp_utc"].startswith(day):
                today += 1
    return sent, today

def log(email, company, status, detail=""):
    new = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new: w.writeheader()
        w.writerow({"timestamp_utc": datetime.now(timezone.utc).isoformat(), "email": email,
                    "company": company, "status": status, "detail": detail[:300]})

def suppressed():
    out = set()
    if UNSUB.exists():
        for l in UNSUB.read_text(encoding="utf-8").splitlines():
            l = norm(l)
            if l and not l.startswith("#"): out.add(l)
    return out

def is_suppressed(email, sup):
    return email in sup or "@" + email.split("@")[1] in sup

def build(rec, tpl_subject, tpl_body, cv: Path):
    name = rec.get("name", "").strip()
    company = rec.get("company", "").strip()
    body = tpl_body.format(
        greeting=name or "there", company_phrase=company or "your agency",
        sender_name=os.environ["FROM_NAME"], linkedin=os.environ.get("LINKEDIN_URL", ""),
        github=os.environ.get("GITHUB_URL", ""))
    m = EmailMessage()
    m["From"] = formataddr((os.environ["FROM_NAME"], os.environ["FROM_EMAIL"]))
    m["To"] = rec["email"]
    if os.environ.get("REPLY_TO"): m["Reply-To"] = os.environ["REPLY_TO"]
    m["Subject"] = tpl_subject
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=os.environ["FROM_EMAIL"].split("@")[1])
    m["List-Unsubscribe"] = f"<mailto:{os.environ.get('REPLY_TO') or os.environ['FROM_EMAIL']}?subject=unsubscribe>"
    m.set_content(body)
    m.add_attachment(cv.read_bytes(), maintype="application", subtype="pdf", filename=cv.name)
    return m

def connect():
    host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587"))
    ctx = ssl.create_default_context()
    s = smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) if port == 465 else smtplib.SMTP(host, port, timeout=30)
    if port != 465:
        s.ehlo(); s.starttls(context=ctx); s.ehlo()
    s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
    return s

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, default=BASE / "recruiters.csv")
    ap.add_argument("--body", type=Path, default=BASE / "body.txt")
    ap.add_argument("--delay", type=int, default=30)
    ap.add_argument("--daily-cap", type=int, default=100, help="Max sends per UTC day (Gmail hard limit is ~500)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()
    load_env(BASE / ".env")

    raw = a.body.read_text(encoding="utf-8")
    if not raw.startswith("Subject:"): sys.exit("body.txt must start with a 'Subject:' line")
    subject, _, body = raw.partition("\n")
    subject = subject[len("Subject:"):].strip(); body = body.lstrip("\n")

    sent, today = read_log(); sup = suppressed(); seen = set(); queue = []
    for r in csv.DictReader(a.csv.open(newline="", encoding="utf-8-sig")):
        e = norm(r.get("email"))
        if not e or "@" not in e or e in seen or e in sent or is_suppressed(e, sup): continue
        seen.add(e); r["email"] = e; queue.append(r)
    if a.limit: queue = queue[:a.limit]
    print(f"Queue: {len(queue)} | sent today: {today}/{a.daily_cap} | mode: {'SEND' if a.send else 'DRY RUN'}")

    if not a.send:
        for i, r in enumerate(queue[:20], 1): print(f"{i}. {r['email']} | {r.get('company','')}")
        if queue:
            print("\n--- preview ---\nSubject:", subject)
            print(body.format(greeting="there", company_phrase=queue[0].get("company") or "your agency",
                  sender_name=os.environ.get("FROM_NAME", "?"), linkedin=os.environ.get("LINKEDIN_URL", ""),
                  github=os.environ.get("GITHUB_URL", "")))
        return 0

    need = ["SMTP_HOST", "SMTP_USER", "SMTP_PASS", "FROM_NAME", "FROM_EMAIL"]
    miss = [k for k in need if not os.environ.get(k)]
    if miss: sys.exit(f"Missing in .env: {', '.join(miss)}")
    cv = Path(os.environ.get("CV_PATH", "cv.pdf"))
    cv = cv if cv.is_absolute() else BASE / cv
    if not cv.is_file(): sys.exit(f"CV not found: {cv}")
    if "YOUR-" in os.environ.get("LINKEDIN_URL", "") + os.environ.get("GITHUB_URL", ""):
        sys.exit("Fill in LINKEDIN_URL / GITHUB_URL in .env first")

    server, fails = connect(), 0
    for i, rec in enumerate(queue):
        if STOP.exists(): print("STOP file found - halting."); break
        if today >= a.daily_cap: print("Daily cap reached - rerun tomorrow."); break
        e = rec["email"]
        try:
            server.send_message(build(rec, subject, body, cv))
            log(e, rec.get("company", ""), "sent"); today += 1; fails = 0
            print(f"[{i+1}/{len(queue)}] SENT {e}")
        except smtplib.SMTPRecipientsRefused as ex:
            log(e, rec.get("company", ""), "rejected", str(ex)); print(f"REJECTED {e}")
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPSenderRefused) as ex:
            log(e, rec.get("company", ""), "error", str(ex)); sys.exit(f"Auth/sender problem, stopping: {ex}")
        except (smtplib.SMTPServerDisconnected, smtplib.SMTPException, OSError) as ex:
            fails += 1; log(e, rec.get("company", ""), "error", str(ex)); print(f"ERROR {e}: {ex}")
            if fails >= 3: sys.exit("3 failures in a row - stopping (possible rate limit/block).")
            try: server.quit()
            except Exception: pass
            time.sleep(60); server = connect()
        if i < len(queue) - 1:
            for _ in range(a.delay):
                if STOP.exists(): break
                time.sleep(1)
    try: server.quit()
    except Exception: pass
    print(f"Done. Log: {LOG}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
