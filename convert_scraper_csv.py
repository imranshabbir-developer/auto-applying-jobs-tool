#!/usr/bin/env python3
"""Turn a gosom/google-maps-scraper CSV (run with -email) into recruiters.csv.

Keeps only rows whose category/title looks like recruiting/staffing/HR, splits the
`emails` cell, and writes: email,name,company,job_title,source_link
"""
import argparse, csv, re, sys
from pathlib import Path

KEEP = re.compile(r"recruit|staffing|talent|headhunt|employment|placement|hr |human resources|manpower|search firm", re.I)
SKIP_LOCAL = re.compile(r"^(noreply|no-reply|donotreply|abuse|postmaster|webmaster|privacy|legal|billing|accounts?|support)@", re.I)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scraper_csv", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=Path("recruiters.csv"))
    ap.add_argument("--all", action="store_true", help="Do not filter by recruiting-like category/title")
    a = ap.parse_args()

    seen, rows = set(), []
    with a.scraper_csv.open(newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not a.all and not KEEP.search(f"{r.get('category','')} {r.get('title','')} "):
                continue
            for e in re.split(r"[;,|\s]+", r.get("emails", "") or ""):
                e = e.strip().strip("<>()[]{}.,;").lower()
                if not e or "@" not in e or e in seen or SKIP_LOCAL.match(e):
                    continue
                seen.add(e)
                rows.append({"email": e, "name": "", "company": r.get("title", "").strip(),
                             "job_title": r.get("category", "").strip(), "source_link": r.get("link", "")})
    with a.out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["email", "name", "company", "job_title", "source_link"])
        w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} unique recruiter-business emails -> {a.out}")

if __name__ == "__main__":
    sys.exit(main())
