"""
cleaner.py - The cleaning ENGINE (Layer 1).

Pure-Python, no paid APIs. Importable so the web app can call it.
Main entry point:  clean_csv_bytes(raw_bytes) -> CleanResult
"""

import re
import io
import csv
from dataclasses import dataclass
from datetime import datetime
from typing import List, Dict

US_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
    "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
    "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
    "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
    "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY",
}
MISSING_TOKENS = {"", "n/a", "na", "none", "null", "unknown", "-"}


@dataclass
class CleanResult:
    headers: List[str]
    rows: List[Dict[str, str]]
    stats: Dict[str, int]
    report: str

    def to_csv(self) -> str:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=self.headers)
        w.writeheader()
        w.writerows(self.rows)
        return buf.getvalue()


def _title_word(word: str) -> str:
    # Capitalize first letter and any letter after an apostrophe or hyphen
    # so "o'brien" -> "O'Brien" and "mary-jane" -> "Mary-Jane".
    return re.sub(r"(^|['\-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), word.lower())


def clean_name(value: str) -> str:
    v = re.sub(r"\s+", " ", value or "").strip()
    if v.lower() in MISSING_TOKENS:
        return ""
    return " ".join(_title_word(p) for p in v.split())


def clean_email(value: str) -> str:
    v = (value or "").strip().lower()
    if v in MISSING_TOKENS:
        return ""
    if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
        return v
    return ""


def clean_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"({digits[0:3]}) {digits[3:6]}-{digits[6:]}"
    return ""


def clean_date(value: str) -> str:
    v = (value or "").strip()
    if v.lower() in MISSING_TOKENS:
        return ""
    for f in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%b %d %Y", "%B %d %Y",
              "%m-%d-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, f).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return v


def clean_state(value: str) -> str:
    v = (value or "").strip()
    if v.lower() in MISSING_TOKENS:
        return ""
    if len(v) == 2:
        return v.upper()
    return US_STATES.get(v.lower(), v)


def clean_amount(value: str) -> str:
    v = (value or "").strip()
    if v.lower() in MISSING_TOKENS:
        return ""
    return re.sub(r"[^\d.]", "", v)


def _col_of(headers, keyword):
    for h in headers:
        if keyword in h.lower():
            return h
    return None


def clean_csv_bytes(raw: bytes) -> CleanResult:
    """Clean a CSV given as raw bytes. Returns a CleanResult."""
    text = raw.decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        return CleanResult(headers=[], rows=[], stats={"input_rows": 0}, report="Empty file.")

    headers = list(rows[0].keys())
    stats = {
        "input_rows": len(rows), "names_standardized": 0, "emails_invalid": 0,
        "phones_reformatted": 0, "phones_unparseable": 0, "dates_standardized": 0,
        "dates_unparseable": 0, "states_standardized": 0,
        "missing_normalized": 0, "duplicates_removed": 0,
    }

    cleaned = []
    for row in rows:
        new = dict(row)
        for k, v in row.items():
            kl = k.lower()
            original = v if v is not None else ""
            if "name" in kl:
                nv = clean_name(original)
                if nv != original.strip():
                    stats["names_standardized"] += 1
                new[k] = nv
            elif "email" in kl:
                nv = clean_email(original)
                if nv == "" and original.strip().lower() not in MISSING_TOKENS:
                    stats["emails_invalid"] += 1
                new[k] = nv
            elif "phone" in kl:
                nv = clean_phone(original)
                if nv == "" and re.sub(r"\D", "", original):
                    stats["phones_unparseable"] += 1
                elif nv != original.strip():
                    stats["phones_reformatted"] += 1
                new[k] = nv
            elif "date" in kl:
                nv = clean_date(original)
                if nv != original.strip():
                    stats["dates_standardized"] += 1
                elif nv and not re.match(r"\d{4}-\d{2}-\d{2}", nv):
                    stats["dates_unparseable"] += 1
                new[k] = nv
            elif "state" in kl:
                nv = clean_state(original)
                if nv != original.strip():
                    stats["states_standardized"] += 1
                new[k] = nv
            elif any(t in kl for t in ("amount", "spent", "price", "total")):
                new[k] = clean_amount(original)
            else:
                new[k] = re.sub(r"\s+", " ", original).strip()

            if original.strip().lower() in MISSING_TOKENS and original.strip() != "" and new[k] == "":
                stats["missing_normalized"] += 1
        cleaned.append(new)

    # De-duplicate: by email if available, else name+phone
    email_col = _col_of(headers, "email")
    name_col = _col_of(headers, "name")
    phone_col = _col_of(headers, "phone")
    seen, deduped = set(), []
    for row in cleaned:
        email = (row.get(email_col, "") if email_col else "").strip().lower()
        key = email if email else f"{row.get(name_col,'')}|{row.get(phone_col,'')}".lower()
        if key and key in seen:
            stats["duplicates_removed"] += 1
            continue
        seen.add(key)
        deduped.append(row)

    report = _build_report(stats, len(deduped))
    return CleanResult(headers=headers, rows=deduped, stats=stats, report=report)


def _build_report(stats: Dict[str, int], rows_out: int) -> str:
    L = []
    L.append("=" * 52)
    L.append("  DATA CLEANING REPORT")
    L.append("  Generated: " + datetime.now().strftime("%Y-%m-%d %H:%M"))
    L.append("=" * 52)
    L.append("")
    L.append(f"Rows in  : {stats['input_rows']}")
    L.append(f"Rows out : {rows_out}")
    L.append(f"Duplicates removed : {stats['duplicates_removed']}")
    L.append("")
    L.append("WHAT WAS FIXED")
    L.append("-" * 52)
    L.append(f"  Names standardized        : {stats['names_standardized']}")
    L.append(f"  Phones reformatted        : {stats['phones_reformatted']}")
    L.append(f"  Dates standardized        : {stats['dates_standardized']}")
    L.append(f"  States converted to codes : {stats['states_standardized']}")
    L.append(f"  Missing values normalized : {stats['missing_normalized']}")
    L.append("")
    L.append("FLAGGED FOR YOUR REVIEW")
    L.append("-" * 52)
    L.append(f"  Inva