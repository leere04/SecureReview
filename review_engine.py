import base64
import hashlib
import json
from pathlib import Path

import pymupdf as pdf
from pdf_structure import inspect_pdf
from context_review import tag_block
from ocr_compare import rendered_words, evidence, verify_korean_line
from fastapi import HTTPException
from fastapi.responses import Response

def analyze(doc, include_preview=True):
    if doc.needs_pass:
        raise ValueError("암호를 해제한 PDF를 올려 주세요.")
    if not 1 <= len(doc) <= 20:
        raise ValueError("1~20페이지의 PDF를 선택해 주세요.")
    pages = []
    for page in doc:
        bounds = page.rect
        if min(bounds.width, bounds.height) <= 0:
            raise ValueError("페이지 크기를 읽을 수 없습니다.")
        scale = min(2, 960 / max(bounds.width, bounds.height))
        pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), colorspace=pdf.csGRAY)
        words, ocr_status = rendered_words(page, page.get_text())
        extracted = []
        spans = []
        count = 0
        line_checks = 0
        lines = []
        blocks = []
        for block in page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
            rows = []
            blocks.append(rows)
            for line in block.get("lines", []):
                row = []
                rows.append(row)
                parts = []
                lines.append(parts)
                for span in line["spans"]:
                    if not span["text"].strip():
                        continue
                    count += 1
                    span_id = f"{page.number + 1}-{count}"
                    parts.append((span_id, span["text"]))
                    box = pdf.Rect(span["bbox"]) * page.rotation_matrix
                    reasons = []
                    if span["size"] < 4:
                        reasons.append("글자 크기 4pt 미만")
                    if span.get("alpha", 255) < 32:
                        reasons.append("글자 불투명도 13% 미만")
                    color = span["color"]
                    if min((color >> shift) & 255 for shift in (16, 8, 0)) >= 245:
                        # Sample the rendered span to distinguish pale backgrounds from dark menus.
                        samples = []
                        for sample_row in range(5):
                            for col in range(9):
                                x = int((box.x0 + box.width * (col + .5) / 9) * scale)
                                y = int((box.y0 + box.height * (sample_row + .5) / 5) * scale)
                                if 0 <= x < pix.width and 0 <= y < pix.height:
                                    samples.append(pix.pixel(x, y)[0])
                        if samples and sorted(samples)[len(samples) // 2] >= 235:
                            reasons.append("밝은 영역에 흰색 계열 글자")
                    recognized, difference = evidence(span["text"], box, words)
                    confirmed_line = ""
                    if difference and not reasons and line_checks < 8 and any("가" <= ch <= "힣" for ch in span["text"]):
                        line_checks += 1
                        confirmed_line = verify_korean_line(page, box, span["text"])
                        if confirmed_line:
                            recognized, difference = confirmed_line, ""
                    if difference:
                        reasons.append(difference)
                    record = dict(id=span_id, rect=span["bbox"], text=span["text"],
                                  reasons=reasons, recognized=recognized, difference=difference,
                                  line_verified=bool(confirmed_line),
                                  box=[box.x0 / bounds.width, box.y0 / bounds.height,
                                       box.width / bounds.width, box.height / bounds.height])
                    record["visual"] = [reason for reason in reasons if reason != difference]
                    row.append(record)
                    extracted.append(record)
        block_texts = [" ".join("".join(r["text"] for r in row) for row in rows)
                       for rows in blocks]
        for i, rows in enumerate(blocks):
            previous = block_texts[i-1][-160:] if i else ""
            following = block_texts[i+1][:160] if i+1 < len(blocks) else ""
            tag_block(rows, previous, following)
        spans = [record for record in extracted if record["reasons"]]
        result = dict(spans=spans, count=count, ocr_status=ocr_status,
                      review_complete=words is not None and count > 0)
        if include_preview:
            result["extracted"] = extracted
        if include_preview:
            preview = page.get_pixmap(matrix=pdf.Matrix(scale, scale)).tobytes("jpeg", jpg_quality=78)
            result["image"] = base64.b64encode(preview).decode()
        else:
            result["lines"] = lines
        pages.append(result)
    return pages


def read_upload(file, include_preview):
    raw = file.file.read(10_000_001)
    if len(raw) > 10_000_000:
        raise HTTPException(413, "10MB 이하의 PDF를 선택해 주세요.")
    try:
        with pdf.open(stream=raw, filetype="pdf") as doc:
            return hashlib.sha256(raw).hexdigest(), analyze(doc, include_preview), inspect_pdf(raw)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    except (RuntimeError, pdf.FileDataError) as error:
        raise HTTPException(400, "PDF를 열 수 없습니다.") from error

def upload(file):
    digest, pages, structure = read_upload(file, include_preview=True)
    return {"document": digest, "pages": pages, "structure": structure}


def approve(file, document, decisions, output="text"):
    digest, pages, structure = read_upload(file, include_preview=False)
    if digest != document:
        raise HTTPException(409, "문서가 변경되었습니다. 다시 분석해 주세요.")
    if structure["blocked"]:
        raise HTTPException(409, "원본 구조 검사 결과에 따라 승인이 보류되었습니다.")
    incomplete = [str(i) for i, page in enumerate(pages, 1) if not page["review_complete"]]
    if incomplete:
        raise HTTPException(409, "본문 검사 미완료 · OCR 실행 또는 텍스트층 확인 필요 · " + ", ".join(incomplete) + "쪽")
    if output not in ("pdf", "text"):
        raise HTTPException(422, "지원하지 않는 출력 형식입니다.")
    try:
        choices = json.loads(decisions)
    except ValueError as error:
        raise HTTPException(422, "검토 선택을 읽을 수 없습니다.") from error
    required = {span["id"] for page in pages for span in page["spans"]}
    if not isinstance(choices, dict) or set(choices) != required:
        raise HTTPException(409, "현재 문서의 모든 후보를 검토해 주세요.")
    if any(value not in ("keep", "exclude") for value in choices.values()):
        raise HTTPException(409, "미검토 또는 보류 항목이 있습니다.")
    approved_pages = []
    for page in pages:
        lines = []
        for parts in page["lines"]:
            line = "".join(text for span_id, text in parts if choices.get(span_id) != "exclude")
            if line.strip():
                lines.append(line)
        approved_pages.append("\n".join(lines))
    if output == "pdf":
        file.file.seek(0)
        with pdf.open(stream=file.file.read(), filetype="pdf") as doc:
            for page, result, expected in zip(doc, pages, approved_pages):
                excluded = [span for span in result["spans"] if choices[span["id"]] == "exclude"]
                if not excluded:
                    continue
                if page.first_annot and any(a.type[0] == pdf.PDF_ANNOT_REDACT for a in page.annots()):
                    raise HTTPException(409, "기존 삭제 주석과 겹칠 수 있어 PDF를 생성할 수 없습니다.")
                for span in excluded:
                    page.add_redact_annot(pdf.Rect(span["rect"]), fill=False, cross_out=False)
                page.apply_redactions(images=0, graphics=0, text=0)
                # Compare retained text after coordinate-based removal.
                remaining = page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)
                actual = "".join(span["text"] for block in remaining["blocks"]
                                 for line in block.get("lines", []) for span in line["spans"])
                if "".join(actual.split()) != "".join(expected.split()):
                    raise HTTPException(409, "문구가 겹쳐 선택한 텍스트만 제거할 수 없습니다.")
            data = doc.tobytes(garbage=4, deflate=True)
        if inspect_pdf(data)["blocked"]:
            raise HTTPException(409, "승인본 구조 재검사를 통과하지 못했습니다.")
        return Response(data, media_type="application/pdf", headers={"X-Structure-Check":"passed"})
    return {"text": "\n\n".join(approved_pages).strip()}


def viewing_copy(raw, digest):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise HTTPException(409, "문서가 변경되었습니다.")
    original = inspect_pdf(raw)
    if not original["blocked"] or any(f["title"] == "검사 미완료" for f in original["findings"]):
        raise HTTPException(409, "구조 검사가 완료된 차단 문서에서만 열람본을 생성합니다.")
    with pdf.open(stream=raw, filetype="pdf") as source, pdf.open() as flat:
        if source.needs_pass or not 1 <= len(source) <= 20:
            raise HTTPException(422, "페이지 범위 또는 암호를 확인하세요.")
        for page in source:
            bounds = page.rect
            scale = min(2, 2400 / max(bounds.width, bounds.height))
            image = page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False)
            new_page = flat.new_page(width=bounds.width, height=bounds.height)
            new_page.insert_image(new_page.rect, stream=image.tobytes("png"))
        data = flat.tobytes(garbage=4, deflate=True)
    report = inspect_pdf(data)
    if report["blocked"] or report["findings"]:
        raise HTTPException(409, "열람본 구조 재검사 미통과")
    return Response(data, media_type="application/pdf")
