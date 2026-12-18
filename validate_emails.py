#!/usr/bin/env python3
"""Conservative email pre-check: syntax + DNS mail-routing records.

This does NOT attempt SMTP mailbox probing and cannot prove a mailbox exists.
"""
from __future__ import annotations

import argparse
import csv
import re
import socket
from pathlib import Path
from typing import Optional

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)

def get_mx_status(domain: str) -> tuple[bool, str]:
    try:
        import dns.resolver  # provided by dnspython
    except ImportError:
        return False, "dnspython not installed; install requirements.txt"

    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=5)
        hosts = sorted({str(r.exchange).rstrip(".") for r in answers})
        return True, "MX found: " + ", ".join(hosts[:3])
    except Exception as exc:
        # RFC mail routing permits implicit MX via A/AAAA when no MX exists.
        try:
            socket.getaddrinfo(domain, None)
            return True, "No MX record; domain has address record (implicit-MX possibility)"
        except Exception:
            return False, f"No usable MX/address record ({type(exc).__name__})"

def find_email_column(headers: list[str], requested: Optional[str]) -> Optional[str]:
    lowered = {h.strip().lower(): h for h in headers if h}
    if requested:
        return lowered.get(requested.strip().lower())
    candidates = ["email", "emails", "email_address", "e-mail", "mail", "contact_email"]
    for candidate in candidates:
        if candidate in lowered:
            return lowered[candidate]
    # Common scraper exports sometimes store multiple emails in a column named "emails".
    return None

def main() -> int:
    parser = argparse.ArgumentParser(description="Check email syntax and domain mail routing.")
    parser.add_argument("input_csv", type=Path, nargs="?", default=Path("recruiters_raw.csv"))
    parser.add_argument("--email-column", help="Exact email column header (case-insensitive).")
    parser.add_argument("--valid-output", type=Path, default=Path("recruiters_validated.csv"))
    parser.add_argument("--rejected-output", type=Path, default=Path("recruiters_rejected.csv"))
    args = parser.parse_args()

    if not args.input_csv.exists():
        parser.error(f"Input CSV not found: {args.input_csv}")

    with args.input_csv.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            parser.error("Input CSV has no header row.")
        email_col = find_email_column(reader.fieldnames, args.email_column)
        if not email_col:
            parser.error(
                "Could not identify email column. Use --email-column YOUR_HEADER. "
                f"Available columns: {', '.join(reader.fieldnames)}"
            )
        rows = list(reader)
        original_fields = list(reader.fieldnames)

    valid_rows, rejected_rows = [], []
    seen = set()

    for row in rows:
        raw = (row.get(email_col) or "").strip()
        # If scraper gives multiple emails in one cell, split common separators.
        candidates = re.split(r"[;,|\s]+", raw) if raw else [""]
        for candidate in candidates:
            email = candidate.strip().strip("<>()[]{}.,;")
            if not email:
                continue
            if email.lower() in seen:
                continue
            seen.add(email.lower())
            out = dict(row)
            out["email"] = email
            if not EMAIL_RE.fullmatch(email):
                out["validation_status"] = "rejected"
                out["validation_reason"] = "Invalid email syntax"
                rejected_rows.append(out)
                continue

            domain = email.rsplit("@", 1)[1].lower()
            ok, reason = get_mx_status(domain)
            out["validation_status"] = "pass" if ok else "rejected"
            out["validation_reason"] = reason
            (valid_rows if ok else rejected_rows).append(out)

    fields = list(dict.fromkeys(original_fields + ["email", "validation_status", "validation_reason"]))
    for path, data in ((args.valid_output, valid_rows), (args.rejected_output, rejected_rows)):
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(data)

    print(f"Checked {len(seen)} unique non-empty addresses.")
    print(f"DNS/syntax pass: {len(valid_rows)} -> {args.valid_output}")
    print(f"Rejected: {len(rejected_rows)} -> {args.rejected_output}")
    print("Reminder: pass means syntax + domain mail routing only, not mailbox existence.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
