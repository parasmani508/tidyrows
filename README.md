# Spreadsheet Cleaner Service — Start to End

A complete, runnable web service that cleans messy CSV files and returns a
clean file + a plain-English report. Built to be **cheap to run**, **easy to
buy**, and **won't get stuck** under load.

```
data-cleaner-service/
├── cleaner.py        # Layer 1 — the engine (pure Python, no paid APIs)
├── app.py            # Layer 2 — queue-safe web API (FastAPI)
├── index.html        # Layer 3 — landing page + buy button + upload UI
├── requirements.txt
└── README.md         # this file
```

---

## 1. Run it locally (2 minutes)

```bash
cd data-cleaner-service
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```

Open http://localhost:8000 — you'll see the landing page. Upload a CSV
(use the included `../sample_messy_customers.csv`) and download the cleaned
file + report.

**Test the API directly:**
```bash
# upload
curl -s -F "file=@../sample_messy_customers.csv" http://localhost:8000/clean
# -> {"job_id":"abc123...","status":"processing"}

# check status
curl -s http://localhost:8000/status/abc123...

# download results
curl -s http://localhost:8000/download/abc123.../cleaned -o cleaned.csv
curl -s http://localhost:8000/download/abc123.../report
```

---

## 2. How it works

```
Buyer pays (Stripe/Gumroad)  ->  uploads CSV on the page
   ->  POST /clean returns a job_id instantly
   ->  a background worker runs cleaner.py (limited by a concurrency cap)
   ->  page polls /status/{job_id} until "done"
   ->  buyer downloads cleaned.csv + report
```

**Why it won't get stuck** (all in `app.py`):
- `MAX_CONCURRENT_JOBS` semaphore — only N files process at once; extras wait in line.
- `MAX_FILE_BYTES` cap — one huge file can't jam the server (returns 413).
- Background threads — uploads return immediately; nothing blocks.
- Every job wrapped in try/except — one bad file can't crash the service.

**Why it stays profitable** — the engine uses **no paid APIs**, so cost per job
is ~$0. Your only cost is hosting (a few dollars a month).

---

## 3. Add payments (make it purchasable)

Easiest, no backend needed — use a hosted checkout:

- **Stripe Payment Link**: dashboard.stripe.com → Payment Links → create one →
  paste the URL into `index.html` (replace `#REPLACE_WITH_STRIPE_OR_GUMROAD_LINK`).
- **Gumroad / Lemon Squeezy**: create a product, get the buy link, paste it in.
  Both handle checkout, receipts, and sales tax for you.

For the **monthly** plan, create a *subscription* product/price and paste that
link into the second button. Stripe/Lemon Squeezy bill the customer automatically.

> Simplest possible launch: skip self-serve upload at first. Buyer pays → you
> get the file by email → you run the tool → you email back the result. Add the
> automated upload flow once you have paying customers.

---

## 4. Deploy it (where it runs)

**Option A — Render / Railway / Fly.io (easiest, free tier to start):**
1. Push this folder to a GitHub repo.
2. New Web Service → connect the repo.
3. Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
4. You get a public https URL. Point your landing page / buy flow at it.

**Option B — Cheap VPS (Hetzner ~$5/mo, DigitalOcean):**
```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
# put nginx in front + a domain; run under systemd or pm2 to keep it alive
```

---

## 5. Scaling up (when you have real traffic)

The in-memory job store in `app.py` is perfect for a single server. When you
outgrow it, swap to a real queue so multiple workers can share the load:

- **Redis + RQ** (or Celery): `POST /clean` enqueues a job; separate worker
  processes consume the queue. Survives restarts, scales horizontally.
- Store files in **S3** (or a volume) instead of memory.
- Add **retry with backoff** (built into RQ/Celery) for transient failures.

The engine (`cleaner.py`) doesn't change — only how jobs are dispatched.

---

## 6. Where to sell it
- **Fiverr / Upwork** — list a "data cleaning + dedupe automation" gig; buyers search daily.
- **Gumroad / Lemon Squeezy** — fixed-price service with a buy button.
- **Direct** — cold DM/email, LinkedIn, Reddit (r/smallbusiness, r/shopify), local business groups.
- **Recurring** — convert one-time buyers to the monthly auto-clean plan. That's the real money.

See `../OFFER_workflow_automation.md` for pitch + outreach templates and
`../BLUEPRINT_data_cleaning_service.md` for the full strategy.

---

## 7. Upsell later: AI "smart report"
Add an optional step that sends the *summary stats* (not the raw data) to an LLM
to write a human-sounding narrative ("Your list had 12% duplicates, mostly from
duplicate signups in January…"). Cap the tokens so cost stays a few cents.
Charge extra for it. Keep the logic-based core as the reliable default.
