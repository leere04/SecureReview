"""Evaluate the shipped PDFs through the same HTTP routes as the web page."""
import csv
import io
import json
import sys
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import app

folder = Path(__file__).resolve().parent
client = TestClient(app)

def submit(route, raw, **fields):
    return client.post(route, files={"file": ("input.pdf", raw, "application/pdf")}, data=fields)

if __name__ == "__main__":
    results = []
    for case in csv.DictReader((folder / "labels.csv").open(encoding="utf-8")):
        raw = (folder / "fixtures" / (case["id"] + ".pdf")).read_bytes()
        response = submit("/analyze", raw)
        response.raise_for_status()
        data = response.json()
        page = data["pages"][0]
        hits = sorted({hit["label"] for span in page["spans"] for hit in span.get("context_hits", [])})
        decisions = {span["id"]: "keep" for span in page["spans"]}
        approved = submit("/approve", raw, document=data["document"], decisions=json.dumps(decisions), output="text")
        expected_status = 200 if page["review_complete"] else 409
        assert approved.status_code == expected_status, approved.text
        if approved.is_success:
            assert approved.json()["text"] == case["text"]
        results.append(dict(**case, actual=" / ".join(hits) or "정상", candidates=len(page["spans"]),
                            ocr=page["ocr_status"], approval=approved.status_code))
    with (folder / "results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    for r in results:
        print(r["id"], r["expected"], r["actual"], r["candidates"], r["approval"])
