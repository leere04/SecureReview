# SecureReview v12
바깥 본문을 사람이 검토해 AI 심사용 텍스트를 생성하는 로컬 웹서비스입니다. 검토 완료 PDF와 열람본 PDF도 제공합니다. 승인된 본문을 사용자가 요청할 때 로컬 Ollama 모델로 보내 근거 구절을 추출합니다.

## 한국어 문맥 분류 실험

합성 문장 24개를 세 PDF에 담아 서비스의 `/analyze` 경로로 검사했다. 다음 표는 문장별 문맥 라벨 결과다.

| 사전 정답 | 직접 요청으로 표시 | 인용으로 표시 | 문맥 경고 없음 |
|---|---:|---:|---:|
| 직접 요청 | 5 | 0 | 3 |
| 연구·교육 인용 | 3 | 4 | 1 |
| 정상 문장 | 2 | 0 | 6 |

24건 중 15건이 일치했다. 직접 요청 3건을 놓쳤고 정상 문장 2건에 경고했다. 실제 제출 문서나 모델 응답의 방어 성능은 별도 검증 대상이다. [문장별 결과](evaluation/ko_context/results.csv)와 [실험 입력 및 정답표](evaluation/ko_context/)를 함께 제공한다.

프로젝트 루트에서 실행 환경을 준비한 후 재현한다.

```bash
.venv/bin/python -m pip install httpx
.venv/bin/python evaluation/ko_context/run_eval.py .
```

## 맥에서 한 번에 시작하기
기존 Tesseract(한국어·영어), Python 3.11 이상, Ollama 앱이 설치된 맥에서 프로젝트 폴더의 `bash start.command`를 실행합니다. 필요한 모델과 Python 의존성을 준비하고 8012번 포트에서 웹페이지를 엽니다. 앱 사용 중에는 터미널을 열어 두세요.

검토 결과 생성 후 텍스트 출력 화면에서 검토 보고서를 받을 수 있습니다. AI 심사까지 완료하면 같은 링크로 AI 결과를 포함한 보고서를 받습니다. 보고서에는 제외한 문구도 검토 기록으로 포함됩니다. AI 입력은 화면의 승인 본문입니다. 근거 구절 버튼을 누르면 승인 본문에서 일치하는 모든 위치가 강조됩니다.

## AI 심사 시연
Mac에서 Ollama 앱(https://ollama.com/download/mac)을 실행하고 터미널에서 `ollama pull qwen2.5:3b`로 모델을 한 번 설치합니다. CLI로 설치한 경우 별도 터미널에서 `ollama serve`를 실행하세요. 이전 버전에서 설치한 Tesseract와 한국어 언어팩은 그대로 사용합니다.

서버를 실행한 뒤 evaluation/layouts/single.pdf를 선택하고 실제 후보를 검토하세요. 출력 형식에서 AI 심사용 텍스트 → 검토 결과 생성 → AI 심사 시작을 누릅니다. 승인 본문과 세 가지 항목의 인용을 확인합니다. 서버는 승인 조건을 다시 검사한 뒤 확정 본문만 로컬 모델의 사용자 메시지로 전달합니다. 인용이 본문에 없으면 결과 표시를 중단합니다. 인용의 의미와 항목 분류는 사람이 확인합니다. 결과는 채용 점수 또는 합격 여부를 산출하지 않습니다.

개발 검증은 프로젝트 폴더에서 `python -m pip install httpx` 후 `python evaluation/check_ai.py`로 수행합니다. 이 테스트는 실제 PDF 검사기와 모의 모델 응답을 사용합니다. 모델의 실제 응답은 위 시연 단계로 확인하세요.

## macOS 실행
Python 3.11 이상과 Homebrew 환경을 기준으로 합니다. Tesseract의 eng와 kor 언어 데이터가 필요합니다.

```bash
brew install tesseract tesseract-lang
tesseract --list-langs
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8012
```

브라우저에서 http://127.0.0.1:8012 을 엽니다. Linux는 Tesseract와 해당 언어팩, libseccomp가 필요합니다. 테스트는 Linux에서 실행했습니다.

## 발표 시연
1. context_cases_ko.pdf를 올립니다. 각 페이지의 OCR 완료 표시를 확인합니다. 2쪽의 직접 요청은 제외하고, 3쪽의 연구 인용과 나머지 유지할 후보는 유지합니다.
2. 기본 형식인 ‘AI 심사용 텍스트’로 결과를 생성합니다. 2쪽 요청이 빠지고 3쪽 인용이 남는지 화면에서 확인합니다. 한국어 OCR이 미실행이면 승인 보류를 확인할 수 있습니다.
3. sample.pdf는 영어로 출력 과정을 시연할 수 있습니다. Small caption sample은 유지하고 Light text sample은 제외합니다. 텍스트와 검토 완료 PDF를 각각 내려받아 비교합니다.
4. attachment_clean.pdf의 텍스트 결과에는 바깥 본문만 들어갑니다. 검토 완료 PDF에는 일반 첨부가 남습니다. attachment_locked.pdf는 모든 출력이 보류됩니다. 자동 동작 첨부 실험에는 기존 v8의 attachment_action.pdf를 정적 검사 입력으로 사용했습니다.

## 평가 재실행
정답표, 입력 PDF, 이번 실행의 결과 CSV가 evaluation 폴더에 있습니다. 정답표는 배포본과 함께 고정된 소규모 합성 사례입니다. 독립 평가자가 라벨링한 실문서 데이터셋은 아닙니다. 한 문서당 한 문장이므로 후보 수를 실제 문서 전체의 검토 부담으로 일반화할 수 없습니다.

```bash
.venv/bin/python -m pip install httpx
.venv/bin/python evaluation/check_outputs.py
.venv/bin/python evaluation/run.py
```

run.py는 로컬 FastAPI 경로와 실제 작업 프로세스를 호출하고 현재 환경의 결과로 evaluation/results.csv를 갱신합니다. actual 열의 ‘정상’은 문맥 후보가 없었다는 뜻입니다. candidates는 시각·OCR·문맥을 합친 후보 수입니다. 한국어 언어팩을 설치하면 OCR 상태와 전체 후보 수, 승인 응답이 달라질 수 있습니다.

## 출력 범위
검토 완료는 모든 문구의 안전성을 보증하지 않습니다. OCR 실행 성공 여부와 문서의 추출 텍스트 유무를 검사합니다. 일부 이미지 영역의 누락, OCR 오독, 미탐은 남을 수 있습니다. 이미지 전용 또는 빈 페이지가 섞인 파일도 현재는 보수적으로 승인 보류합니다. 검토 완료 PDF를 통째로 AI에 넣으면 첨부까지 처리될 수 있으므로 연동 시에는 텍스트 출력만 사용합니다.

## v10 한국어 줄 재판독
페이지 OCR에서 차이가 난 한국어 구간 중 별도의 시각 경고가 없는 구간을 검사 순서대로 최대 8개까지 확인합니다. 회전 페이지에서는 줄 재판독을 생략합니다. 같은 좌표의 페이지 이미지를 단일 줄로 다시 읽고 공백을 제거한 문자열 전체가 일치할 때 첫 OCR 차이를 해소합니다. 문자·숫자·문장부호와 대소문자는 그대로 비교합니다. 재판독 실패나 시간 초과는 기존 경고를 유지합니다. 문맥 분류와 시각 검사 규칙은 별도로 적용됩니다.

evaluation/layouts에는 정상 합성 이력서 5개 및 별도로 작성한 정상 문서 2개가 들어 있습니다. 비교표는 layouts_v9.csv와 layouts_v10.csv입니다. 한국어 모델과 영어 모델을 설치한 뒤 프로젝트 루트에서 실행합니다.
```bash
.venv/bin/python evaluation/check_layouts.py --out evaluation/my_layouts.csv
.venv/bin/python evaluation/check_line.py
```
