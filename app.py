"""
app.py - The WRAPPER (Layer 2): a queue-safe web API around the engine.

Why it won't get stuck:
  * MAX_CONCURRENT_JOBS semaphore  -> only N files processed at once; the rest wait
  * MAX_FILE_BYTES cap             -> one giant file can't jam the server
  * Background processing + job ids -> uploads return instantly, poll for result
  * Each job wrapped in try/except  -> one bad file never crashes the service

This uses background threads + an in-memory job store so it runs out-of-the-box
with zero extra services. For real production scale, swap the in-memory store
for Redis + RQ (see README "Scaling up").

Run:  uvicorn app:app --host 0.0.0.0 --port 8000
"""

import io
import uuid
import threading
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse

from cleaner import clean_csv_bytes

# ---- Config (tune these) -------------------------------------------------
MAX_FILE_BYTES = 10 * 1024 * 1024      # 10 MB cap per upload
MAX_CONCURRENT_JOBS = 4                # how many files process at once
ALLOWED_EXT = {".csv"}
# --------------------------------------------------------------------------

app = FastAPI(title="Spreadsheet Cleaner Service")

JOBS: dict = {}                                  # in-memory job store
_jobs_lock = threading.Lock()
_semaphore = threading.Semaphore(MAX_CONCURRENT_JOBS)

HERE = Path(__file__).parent


def _process(job_id: str, raw: bytes):
    """Runs in a worker thread. The semaphore caps concurrency."""
    with _semaphore:  # if all slots busy, this job waits its turn (no crash)
        try:
            result = clean_csv_bytes(raw)
            with _jobs_lock:
                JOBS[job_id].update(
                    status="done",
                    cleaned_csv=result.to_csv(),
                    report=result.report,
                    stats=result.stats,
                )
        except Exception as e:  # one bad file never takes down the service
            with _jobs_lock:
                JOBS[job_id].update(status="error", error=str(e))


@app.get("/", response_class=HTMLResponse)
def home():
    index = HERE / "index.html"
    if index.exists():
        return index.read_text(encoding="utf-8")
    return "<h1>Spreadsheet Cleaner</h1><p>POST a CSV to /clean</p>"


@app.post("/clean")
async def clean(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Only {', '.join(ALLOWED_EXT)} files are supported.")

    raw = await file.read()
    if len(raw) == 0:
        raise HTTPException(400, "File is empty.")
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(413, f"File too large. Max {MAX_FILE_BYTES // (1024*1024)} MB.")

    job_id = uuid.uuid4().hex[:12]
    with _jobs_lock:
        JOBS[job_id] = {"status": "processing", "created": datetime.now().isoformat()}

    threading.Thread(target=_process, args=(job_id, raw), daemon=True).start()
    return {"job_id": job_id, "status": "processing"}


@app.get("/status/{job_id}")
def status(job_id: str):
    with _jobs_lock:
        job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job id.")
    out = {"job_id": job_id, "status": job["status"]}
    if job["status"] == "done":
        out["stats"] = job.get("stats", {})
    if job["status"] == "error":
        out["error"] = job.get("error")
    return out


@app.get("/download/{job_id}/cleaned")
def download_cleaned(job_id: str):
    with _jobs_lock:
        job = JOBS.get(job_id)
    if not job or job["status"] != "done":
        raise HTTPException(404, "Not ready.")
    data = job["cleaned_csv"].encode("utf-8")
    return StreamingResponse(
        io.BytesIO(data), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=cleaned.csv"},
    )


@app.get("/download/{job_id}/report", response_class=PlainTextResponse)
def download_report(job_id: str):
    with _jobs_lock:
        job = JOBS.get(job_id)
    if not job or job["status"] != "done":
        raise HTTPException(404, "Not ready.")
    return job["report"]


@app.get("/health")
def health():
    with _jobs_lock:
        active = sum(1 for j in JOBS.values() if j["status"] == "processing")
    return {"ok": True, "active_jobs": active, "max_concurrent": MAX_CONCURRENT_JOBS}
