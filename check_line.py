"""Use a benign heading to check an exact reading and an incorrect reference."""
from pathlib import Path
import sys
import pymupdf
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from ocr_compare import verify_korean_line

with pymupdf.open(root / "evaluation/layouts/single.pdf") as document:
    page=document[0]
    (box,) = page.search_for("담당 업무")
    assert verify_korean_line(page,box,"담당 업무")
    assert not verify_korean_line(page,box,"담당 일정")
    assert not verify_korean_line(page,box,"담당 업무!")
print("PASS: correct reading accepted, changed word and punctuation rejected")
