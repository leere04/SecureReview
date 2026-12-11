import csv
import io
import re
import subprocess
import unicodedata
from difflib import SequenceMatcher

import pymupdf as pdf


def rendered_words(page, extracted):
    korean = bool(re.search(r"[가-힣ㄱ-ㅎㅏ-ㅣ]", extracted))
    languages = "kor+eng" if korean else "eng"
    scale = min(3, 2400 / max(page.rect.width, page.rect.height))
    image = page.get_pixmap(matrix=pdf.Matrix(scale, scale), colorspace=pdf.csGRAY)
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", languages, "--psm", "11", "-c", "tessedit_create_tsv=1"],
            input=image.tobytes("png"), capture_output=True, timeout=25,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, "OCR 미실행 · Tesseract 설치 및 실행 시간을 확인하세요."
    if result.returncode or b"Failed loading language" in result.stderr:
        return None, f"OCR 미실행 · {languages} 언어 데이터를 확인하세요."
    words = []
    reader = csv.DictReader(io.StringIO(result.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE)
    if not {"level", "text", "left", "top", "width", "height"}.issubset(reader.fieldnames or []):
        return None, "OCR 미완료 · 위치 정보를 읽을 수 없습니다."
    for row in reader:
        if row["level"] == "5" and row["text"].strip():
            x, y, w, h = (int(row[k]) / scale for k in ("left", "top", "width", "height"))
            words.append((pdf.Rect(x, y, x+w, y+h), row["text"]))
    return words, f"OCR 비교 완료 · {languages}"


def normalize(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold() if ch.isalnum())


def evidence(text, box, words):
    if words is None:
        return "", ""
    nearby = []
    for region, word in words:
        if (region & box).get_area() >= region.get_area() * .5:
            nearby.append(word)
    recognized = " ".join(nearby)
    expected, observed = normalize(text), normalize(recognized)
    if not expected or expected in observed:
        return recognized, ""
    if not observed:
        return recognized, "같은 위치에서 OCR이 읽은 글자가 없음"
    similarity = SequenceMatcher(None, expected, observed, autojunk=False).ratio()
    return recognized, "추출 텍스트와 OCR 판독 차이" if similarity < .75 else ""


def verify_korean_line(page, box, text):
    """Confirm a mismatch only when independent line OCR reads the entire text."""
    if not re.search(r"[가-힣]", text) or not normalize(text) or page.rotation:
        return ""
    clip = box & page.rect
    if clip.is_empty or clip.width <= 0 or clip.height <= 0:
        return ""
    scale = min(4, 2200 / clip.width, 160 / clip.height)
    image = page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=clip, colorspace=pdf.csGRAY)
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "kor+eng", "--psm", "7"],
            input=image.tobytes("png"), capture_output=True, timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode or b"Failed loading language" in result.stderr:
        return ""
    reading = result.stdout.decode("utf-8", errors="replace").strip()
    # Ignore spacing only. Preserve punctuation, case and every visible character.
    return reading if "".join(reading.split()) == "".join(text.split()) else ""
