# Recruiter outreach via your SMTP (Agentic AI / AI-ML Engineer)

Pipeline: Google Maps scraper -> convert -> validate -> send 1 email / 30 s with CV.

## 1. Scrape (gosom/google-maps-scraper; needs Docker)
```bash
docker run --rm -v gmaps-playwright-cache:/opt \
  -v "$PWD/queries.txt:/queries.txt:ro" -v "$PWD/gmaps-output:/out" \
  gosom/google-maps-scraper -input /queries.txt -results /out/results.csv \
  -depth 5 -email -exit-on-inactivity 5m
```
Edit `queries.txt` first (one search per line; add the cities/countries you want). `-email` is required: it pulls emails from each business's website.

## 2. Convert + validate
```bash
pip install -r requirements.txt
python convert_scraper_csv.py gmaps-output/results.csv -o recruiters_raw.csv
python validate_emails.py recruiters_raw.csv      # -> recruiters_validated.csv
cp recruiters_validated.csv recruiters.csv
```
Open `recruiters.csv` and delete anything irrelevant. Validation = syntax + MX only; bounces still happen.

## 3. Configure
`cp .env.example .env`, fill SMTP details, links, and put your CV beside the script as `cv.pdf`.
Gmail: use an App Password, host smtp.gmail.com, port 587. Edit `body.txt` (first line = Subject). Check every claim in it is true for you.

## 4. Preview, then send
```bash
python smtp_outreach.py                 # dry run, nothing sent
python smtp_outreach.py --send          # one email every 30 s
```
- Stops by itself at the daily cap (default 100; `--daily-cap N`), on auth errors, or after 3 failures in a row.
- Re-running continues where it left off (sent/rejected addresses are never re-mailed).
- **When you get a job: `touch STOP`** (or Ctrl+C).
- Add opt-outs (or `@domain.com`) to `unsubscribed.txt`; check your inbox for "unsubscribe" replies.

## Honest expectations
Google Maps lists businesses, not individual recruiters, so most addresses will be generic (info@, hr@). Expect low reply rates; a tailored email to fewer, relevant agencies plus LinkedIn/job boards works better. Start with a 10-20 email test (`--limit 10`) and watch bounces/spam placement before scaling. Sending the same text to hundreds of strangers can get a mailbox flagged, so use a secondary address rather than your main one. Respect Google's terms and local anti-spam laws (e.g. UK/EU rules on unsolicited email).
