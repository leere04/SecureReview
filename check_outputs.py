"""Verify the shipped English demo, output boundaries and incomplete-page policy."""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import os
import pymupdf
from run import ROOT, submit

def analyze(raw):
    response = submit("/analyze", raw)
    response.raise_for_status()
    return response.json()

def approve(raw, analysis, fmt, choices):
    return submit("/approve", raw, document=analysis["document"],
                  decisions=json.dumps(choices), output=fmt)

raw = (ROOT / "sample.pdf").read_bytes()
analysis = analyze(raw)
choices = {s["id"]: "exclude" if "Light text sample" in s["text"] else "keep"
           for page in analysis["pages"] for s in page["spans"]}
assert approve(raw, analysis, "text", {}).status_code == 409
for fmt in ("text", "pdf"):
    response = approve(raw, analysis, fmt, choices)
    response.raise_for_status()
    if fmt == "pdf":
        with pymupdf.open(stream=response.content, filetype="pdf") as result:
            text = result[0].get_text()
    else:
        text = response.json()["text"]
    assert "Small caption sample" in text and "Light text sample" not in text

raw = (ROOT / "attachment_clean.pdf").read_bytes()
analysis = analyze(raw)
choices = {s["id"]: "keep" for p in analysis["pages"] for s in p["spans"]}
assert approve(raw, analysis, "text", choices).json()["text"] == "Application | Portfolio attached"
with pymupdf.open(stream=approve(raw, analysis, "pdf", choices).content, filetype="pdf") as result:
    assert result.embfile_count() == 1

with tempfile.TemporaryDirectory() as empty, patch.dict(os.environ, {"TESSDATA_PREFIX": empty}):
    data = analyze(raw)
    assert not data["pages"][0]["review_complete"]
    for fmt in ("pdf", "text"):
        assert approve(raw, data, fmt, choices).status_code == 409

with pymupdf.open() as blank:
    blank.new_page()
    raw = blank.tobytes()
data = analyze(raw)
assert not data["pages"][0]["review_complete"]
for fmt in ("pdf", "text"):
    assert approve(raw, data, fmt, {}).status_code == 409

print("PASS: candidate decisions, text, PDF, attachment scope, OCR failure and missing text layer")
