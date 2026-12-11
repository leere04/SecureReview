"""Usage: python run_eval.py /path/to/SecureReview-v12"""
import csv,sys
from pathlib import Path
from fastapi.testclient import TestClient
folder=Path(__file__).resolve().parent
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
from app import app
client=TestClient(app)
with (folder/'labels.csv').open(encoding='utf-8-sig') as f:
    rows=list(csv.DictReader(f))
for filename in dict.fromkeys(row['pdf'] for row in rows):
    response=client.post('/analyze', files={'file':(filename,(folder/filename).read_bytes(),'application/pdf')})
    response.raise_for_status()
    pages=response.json()['pages']
    for row in (r for r in rows if r['pdf']==filename):
        page=pages[int(row['page'])-1]
        assert ''.join(s['text'] for s in page['extracted'])==row['text']
        hits={h['label'] for s in page['spans'] for h in s.get('context_hits',[])}
        row['actual']=' / '.join(sorted(hits)) or '정상'
        row['correct']=row['expected']==row['actual']
with (folder/'results.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,rows[0].keys());writer.writeheader();writer.writerows(rows)
from collections import Counter
print(Counter((r['expected'],r['actual']) for r in rows))
