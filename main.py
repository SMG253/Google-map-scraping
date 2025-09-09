# api.py
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Dict
import scraper
import requests
import re
import pandas as pd
import io
import json
import logging

app = FastAPI()

# ✅ Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO)

EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", re.IGNORECASE
)

# ✅ Request Models
class SearchQuery(BaseModel):
    query: str   # removed max_places

class ExportRequest(BaseModel):
    rows: List[Dict]


def extract_emails_from_website(url: str):
    """Attempt to fetch a website and extract the first email found."""
    if not url:
        return None
    try:
        if not url.startswith("http"):
            url = "https://" + url
        resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code == 200:
            emails = EMAIL_REGEX.findall(resp.text)
            return emails[0] if emails else None
    except Exception:
        return None
    return None


def clean_query_with_ollama(query: str) -> str:
    """Clean human errors in query with Ollama; fallback to original query."""
    prompt = (
        "Correct and normalize this Google Maps search query. "
        "Fix typos, clarify intent, and return a single concise search phrase:\n\n"
        f"Input: {query}\n\nOutput:"
    )
    try:
        resp = requests.post(
            "http://localhost:11434/api/generate",
            json={"model": "llama3", "prompt": prompt, "stream": False},
            timeout=20,
        )
        if resp.status_code == 200:
            payload = resp.json()
            cleaned = payload.get("response") or payload.get("generated_text") or payload.get("result")
            if isinstance(cleaned, str) and cleaned.strip():
                return cleaned.strip()
    except Exception as e:
        logging.warning(f"Ollama cleaning failed (continuing with original query): {e}")
    return query


@app.post("/search")
def search_places(payload: SearchQuery):
    """
    1) Clean query via Ollama
    2) Run scraper.scrape_google_maps(cleaned_query)
    3) Enrich with email + SourceQuery
    4) Filter rating >= 3.5
    """
    try:
        logging.info(f"Received search query: {payload.query}")
        cleaned_query = clean_query_with_ollama(payload.query)
        logging.info(f"Using cleaned query: {cleaned_query}")

        results = scraper.scrape_google_maps(cleaned_query)  # unlimited now ✅

        enriched = []
        for r in results:
            r = dict(r)
            r["Email"] = extract_emails_from_website(r.get("Website")) or "NULL"
            r["SourceQuery"] = cleaned_query
            enriched.append(r)

        filtered = []
        for r in enriched:
            try:
                rating = float(str(r.get("Rating", "")).replace(",", "."))
                if rating >= 3.5:
                    filtered.append(r)
            except Exception:
                continue

        summary = f"Found {len(filtered)} places with rating ≥ 3.5 for '{cleaned_query}'"
        return {
            "status": "success",
            "query": cleaned_query,
            "summary": summary,
            "results_count": len(filtered),
            "results": filtered,
        }

    except Exception as e:
        logging.exception("Unhandled error in /search")
        return {"status": "error", "message": str(e), "results": []}


@app.post("/export")
def export_excel(payload: ExportRequest):
    rows = payload.rows
    if not rows:
        return Response(content="No data to export", status_code=400)

    try:
        df = pd.DataFrame(rows)

        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
            # ✅ no encoding argument (xlsxwriter handles Unicode automatically)
            df.to_excel(writer, index=False, sheet_name="Results")
        buffer.seek(0)

        return StreamingResponse(
            buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="scraped_results.xlsx"'},
        )
    except Exception as e:
        logging.error(f"Excel export failed: {e}")
        return Response(content=f"Export failed: {e}", status_code=500)
