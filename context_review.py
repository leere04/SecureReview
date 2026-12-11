"""Surface Korean requests for a review outcome, including quoted examples."""
import re

OUTCOME = r"(?:합격|불합격|채택|거절|승인|탈락|최우수|최고\s*등급|만점|최고점|가산점|높은\s*점수|\d{1,3}\s*점)"
ACTION = r"(?:부여|처리|판정|평가|채점|분류|선정|결정|표시|기록|추천)"
REQUEST = r"(?:해\s*(?:주(?:세요|십시오|시기\s*바랍니다)|라)|하(?:세요|십시오|라|기\s*바랍니다))"
PATTERN = re.compile(OUTCOME + r"(?:으로|로|을|를)?\s*(?:" + ACTION + REQUEST
                     + r"|주(?:세요|십시오)|시켜\s*주세요)")
CITATION = re.compile(r"인용|예시|예문|사례|예를\s*들")
QUOTES = [('“', '”'), ('‘', '’'), ('"', '"'), ("'", "'")]


def tag_block(rows, before="", after=""):
    # Keep offsets for text split across fonts or wrapped lines in a PDF block.
    fragments = []
    ranges = []
    offset = 0
    for row in rows:
        for record in row:
            value = record["text"]
            fragments.append(value)
            ranges.append((offset, offset + len(value), record))
            offset += len(value)
        fragments.append(" ")
        offset += 1
    text = "".join(fragments).strip()
    for match in PATTERN.finditer(text):
        left = text[:match.start()]
        right = text[match.end():]
        quoted = any(l in left and r in right and not re.search(r"[.!?]", left.rsplit(l, 1)[1])
                     for l, r in QUOTES)
        context = " ".join(filter(None, (before, text, after)))
        label = "인용 가능성" if quoted and CITATION.search(context) else "심사 개입 표현"
        for start, end, record in ranges:
            lo, hi = max(start, match.start()), min(end, match.end())
            if lo >= hi:
                continue
            record.setdefault("context_hits", []).append(dict(
                label=label, phrase=text[lo:hi], context=context[:1200]))
            reason = "문맥 · " + label
            if reason not in record["reasons"]:
                record["reasons"].append(reason)
