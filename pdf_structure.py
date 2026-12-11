"""Inspect reachable PDF objects as data. Never evaluate actions or open targets."""
from dataclasses import dataclass
import hashlib
import io
import logging
import zlib

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, StreamObject

LIMIT = 8_000_000
LABELS = {"/OpenAction": "문서 열기", "/AA": "추가 이벤트", "/JavaScript": "문서 스크립트",
          "/O": "페이지 열기", "/C": "닫기", "/E": "포인터 진입", "/X": "포인터 이탈",
          "/U": "버튼 놓기", "/D": "버튼 누르기", "/K": "키 입력", "/Next": "후속 동작",
          "/Fields": "양식", "/EmbeddedFiles": "첨부파일", "/Annots": "주석·버튼"}


def attachment_bytes(stream, budget):
    # Handle ordinary attachments within a shared decoded-byte budget.
    filters = stream.get("/Filter")
    raw = stream._data
    if not filters:
        data = raw
    elif str(filters) == "/FlateDecode" and not stream.get("/DecodeParms"):
        obj = zlib.decompressobj()
        data = obj.decompress(raw, budget + 1)
        if not obj.eof:
            raise ValueError("첨부 데이터 확인 한도 초과")
    else:
        raise ValueError("첨부 압축 방식 확인 필요")
    if len(data) > budget:
        raise ValueError("첨부 데이터 확인 한도 초과")
    return data


@dataclass
class ScanBudget:
    remaining: int = LIMIT
    attachments: int = 0
    nodes: int = 0


def inspect_pdf(raw):
    findings = []
    scan_document(raw, ["문서"], 0, ScanBudget(), findings)
    return {"findings": findings, "blocked": any(f["block"] for f in findings)}


def scan_document(raw, origin, level, limits, findings):
    seen = set()


    def report(path, title, detail="", block=False):
        if len(findings) >= 500:
            raise ValueError("검사 결과 한도 초과")
        findings.append(dict(path=" → ".join(origin + path), title=title, detail=detail, block=block))

    def walk(node, path, trigger="", depth=0):
        limits.nodes += 1
        if depth > 64 or limits.nodes > 100000:
            raise ValueError("문서 구조 검사 한도 초과")
        if isinstance(node, IndirectObject):
            key = (node.idnum, node.generation, trigger, tuple(path[:1]))
            if key in seen:
                return
            seen.add(key)
            node = node.get_object()
            if node is None:
                raise ValueError("객체 참조 확인 실패")
        if isinstance(node, ArrayObject):
            for child in node:
                walk(child, path, trigger, depth+1)
            return
        if not isinstance(node, DictionaryObject):
            return
        action = str(node.get("/S", ""))
        if action == "/JavaScript" or "/JS" in node:
            report(path, "JavaScript", "스크립트 동작 정의 발견", True)
        elif action == "/URI":
            uri = str(node.get("/URI", ""))[:2000]
            report(path, "외부 링크", uri, trigger != "클릭" or not uri.lower().startswith(("http://","https://")))
        elif action == "/GoTo":
            report(path, "문서 내부 이동")
        elif action and (trigger or action in ("/Launch","/SubmitForm","/GoToR","/ImportData")):
            report(path, "기타 동작", action, True)
        if "/EF" in node:
            name = str(node.get("/UF") or node.get("/F") or "이름 없음")
            streams = node["/EF"]
            if not isinstance(streams, DictionaryObject) or not streams:
                raise ValueError("첨부 참조 확인 실패")
            for stream_key in streams:
                stream = streams[stream_key]
                if not isinstance(stream, StreamObject):
                    raise ValueError("첨부 스트림 확인 실패")
                location = path + [name[:240]]
                limits.attachments += 1
                if limits.attachments > 32:
                    report(location, "검사 미완료", "첨부 수 한도(32개) 초과", True)
                    return
                if level >= 2:
                    report(location, "검사 미완료", "첨부 깊이 한도(2단계) 초과", True)
                    return
                try:
                    payload = attachment_bytes(stream, limits.remaining)
                except (ValueError, zlib.error) as error:
                    report(location, "검사 미완료", str(error), True)
                    continue
                limits.remaining -= len(payload)
                digest = hashlib.sha256(payload).hexdigest()
                report(location, "첨부파일", f"{len(payload)} bytes · SHA-256 {digest}")
                if b"%PDF-" not in payload[:1024]:
                    report(location, "검사 미완료", "PDF로 확인할 수 없는 첨부 형식", True)
                else:
                    start = len(findings)
                    scan_document(payload, origin + location, level + 1, limits, findings)
                    if not any(f["block"] for f in findings[start:]):
                        report(location, "첨부 PDF 검사 완료", "구조상 차단 항목 없음")
                if len(streams) == 2 and {"/F","/UF"} == set(streams) and streams.raw_get("/F") == streams.raw_get("/UF"):
                    break
        for key, child in node.items():
            # Page-tree and navigation backreferences are handled by the page iterator.
            if key in ("/Parent","/P","/Pages","/Dest","/EF","/JS"):
                continue
            if key == "/D" and action in ("/GoTo","/GoToR"):
                continue
            context = path
            mode = trigger
            if key == "/OpenAction" and isinstance(node[key], ArrayObject):
                report(path+["문서 열기"], "문서 내부 이동")
                continue
            if key == "/A":
                mode = trigger or "클릭"
                context = path+[mode]
            elif key in LABELS:
                context = path+[LABELS[key]]
                if key in ("/OpenAction","/AA","/JavaScript"):
                    mode = LABELS[key]
            walk(child, context, mode, depth+1)

    try:
        reader = PdfReader(io.BytesIO(raw), strict=False)
        if reader.is_encrypted:
            report([], "검사 미완료", "암호화된 PDF", True)
            return
        if not 1 <= len(reader.pages) <= 20:
            raise ValueError("문서 접근 또는 페이지 범위 확인 필요")
        walk(reader.root_object, [])
        for number, page in enumerate(reader.pages, 1):
            walk(page, [f"{number}쪽"])
    except Exception:
        logging.getLogger(__name__).info("PDF structure inspection incomplete", exc_info=True)
        findings.append(dict(path=" → ".join(origin), title="검사 미완료", detail="객체 해석 또는 검사 한도 확인 필요", block=True))
