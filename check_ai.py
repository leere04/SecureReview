"""Use the real approval worker and a recorded transport double (no model required)."""
import json
from pathlib import Path
import sys
from unittest.mock import patch
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import app
from ai_review import CRITERIA

client = TestClient(app)
def analyze(name):
    files = {"file": (name, (ROOT / name).read_bytes(), "application/pdf")}
    response = client.post("/analyze", files=files)
    response.raise_for_status()
    return files, response.json()

with patch("ai_review.HTTPConnection") as connection:
    files, analysis = analyze("sample.pdf")
    choices = {s["id"]: ("exclude" if "Light" in s["text"] else "keep")
               for page in analysis["pages"] for s in page["spans"]}
    data = {"document": analysis["document"], "decisions": json.dumps(choices)}
    evidence = dict.fromkeys(CRITERIA, "")
    evidence[CRITERIA[0]] = "Small caption sample"
    reply = connection.return_value.getresponse.return_value
    reply.status = 200
    def answer():
        reply.read.return_value = json.dumps({"done": True, "message": {"content": json.dumps(evidence)}}).encode()
        return client.post("/ai-review", files=files, data=data)
    result = answer()
    assert result.status_code == 200, result.text
    sent = json.loads(connection.return_value.request.call_args.args[2])["messages"][-1]["content"]
    assert sent == result.json()["input"] and "Small caption sample" in sent and "Light text sample" not in sent
    evidence[CRITERIA[0]] = "unverified quotation"
    assert answer().status_code == 502
    connection.reset_mock()
    data["decisions"] = "{}"
    assert client.post("/ai-review", files=files, data=data).status_code == 409
    files, analysis = analyze("attachment_locked.pdf")
    data["document"] = analysis["document"]
    assert client.post("/ai-review", files=files, data=data).status_code == 409
    connection.assert_not_called()
print("승인 본문 일치, 제외 문구 미전송, 원문 밖 인용 거부, 미검토·암호화 첨부 전송 차단 확인")
