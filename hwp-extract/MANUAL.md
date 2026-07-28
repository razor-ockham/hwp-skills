# hwp-extract 매뉴얼 — 사용법·주의점·한계점

## 처음이라면 이 순서로 읽으세요

1. `쉬운설명서.md` — 이게 뭔지, 왜 필요한지 (비개발자용)
2. `INSTALL.md` — 설치
3. 이 문서(`MANUAL.md`) — 기능별 자세한 사용법·주의점·한계점
4. `SKILL.md` — Claude가 내부적으로 따르는 작업 지침(사람이 직접 읽을 필요는 없음, 참고용)

## 0. 실행 환경 — Claude Code / Cowork 둘 다 검증됨

이 스킬은 두 환경에서 동작을 확인했습니다. **설치 방법이 다르므로** `INSTALL.md`에서 본인 환경에 맞는 절차를 따르세요.

| 환경 | kordoc 설치 | Python 준비 | 스킬 등록 | 사용 시 유의 |
|---|---|---|---|---|
| **Claude Code** | `npm install -g kordoc` (전역) | Python 3 + `pip install lxml` | 스킬 폴더를 `~/.claude/skills/`에 복사 | 없음 — 그대로 동작 |
| **Claude Desktop (Cowork)** | Cowork에 연결한 폴더 안에 `npm install kordoc --omit=optional` | 샌드박스 안에서 `python3 -m pip install lxml` | Customize → 스킬 → 추가에서 `.skill` 업로드 | 아래 참조 |

`.skill` 번들은 저장소 최상위(`hwp-extract.skill`·`hwp-gen.skill`)에 들어 있습니다. GitHub에서 **Code → Download ZIP**으로 받으면 함께 내려옵니다.

**Cowork 유의사항**: Cowork는 리눅스 샌드박스에서 실행되고 **명령마다 환경이 초기화**되어 PATH 등록이 유지되지 않습니다.

- 다룰 문서가 **연결 폴더 안**에 있으면 스킬이 `node_modules/.bin/kordoc`을 자동으로 찾습니다 — 조치 불필요.
- 문서가 연결 폴더 **밖**(대화창 업로드 파일 등)에 있으면 자동 탐지가 실패합니다. 이때는 Claude에게 이렇게 요청하세요:
  ```
  find로 node_modules/.bin/kordoc 절대경로를 찾아서, KORDOC_BIN 환경변수로 넘겨 실행해줘.
  ```
  `KORDOC_BIN`을 지정하면 파일·작업 폴더 위치와 무관하게 항상 동작합니다.
- 샌드박스에는 `python` 별칭 없이 `python3`만 있는 경우가 많습니다. `python: command not found`가 보이면 Claude에게 "`python3`으로 실행해줘"라고 알려 주세요.
- Cowork 기본 설치 명령의 `--omit=optional`은 OCR·PDF 렌더링 의존성을 함께 제외합니다. **이미지·스캔 OCR을 쓰려면 옵션 없이 `npm install kordoc`으로 설치**해야 합니다.

## 1. 사용법 — 우선 이렇게 쓰세요

명령어를 외울 필요 없습니다. Claude에게 **파일(또는 폴더) 경로를 주고 자연어로 요청**하면 됩니다:

- "이 hwpx 파일 내용 요약해줘"
- "변경 전후 계획서 두 개 비교해서 바뀐 부분 알려줘"
- "이 양식의 기관명 칸을 ○○으로 바꿔줘"
- "이 스캔된 이미지에서 글자 읽어줘"

Claude가 알아서 아래 스크립트·kordoc 명령을 실행합니다. **아래 3번(직접 실행)은 스킬 없이 터미널에서 직접 쓰고 싶을 때만 참고하는 부분**입니다.

## 2. 기능 요약

| 기능 | 하는 일 | 사용 도구 |
|---|---|---|
| 추출 | hwp·hwpx·pdf·이미지 내용을 텍스트/JSON으로 꺼냄 (이미지·스캔 문서는 OCR 자동 적용) | `scripts/extract_text.py` 또는 `kordoc` 직접 |
| 비교 | 변경 전/후 두 문서의 달라진 부분 찾기 | `scripts/diff_docs.py` |
| 양식 편집 | 기존 hwpx 양식의 빈칸·문구를 채우거나 교체 | `scripts/hwpx_common.py` + 안전규칙 문서 |
| 표 서식 추출 | 기존 hwpx 문서의 표 테두리·음영·열폭·글꼴을 JSON으로 뽑아냄 (hwp-gen 문서 생성 시 같은 서식 재현용) | `kordoc profile` |

## 3. (참고) 직접 실행 시 명령어

```
# 추출
python scripts/extract_text.py --input 문서.hwpx --output out.json

# 마크다운으로 추출 (표 구조 보기 좋게)
kordoc 문서.hwpx -o out.md

# 이미지·스캔 문서 OCR 추출
kordoc 스캔이미지.png -o out.md
kordoc 스캔문서.pdf --ocr -o out.md

# 비교
python scripts/extract_text.py --input before.hwpx --output before.json
python scripts/extract_text.py --input after.hwpx  --output after.json
python scripts/diff_docs.py --before before.json --after after.json --output diff.json

# 표 서식 추출
kordoc profile 참조문서.hwpx -o 서식.json
```

## 4. 주의점

### ⚠️ 서로 다른 방식으로 추출한 문서끼리 비교 금지

같은 문서라도 추출 엔진(kordoc / 한글 COM / XML)마다 단락을 나누는 단위가 다릅니다. 서로 다른 엔진으로 추출한 결과를 비교하면 실제로는 바뀌지 않은 부분까지 대량으로 "변경됨"으로 오탐될 수 있습니다.
→ 비교할 두 파일은 반드시 **같은 형식**(.hwpx끼리 / .hwp끼리)으로 준비하세요. 형식이 다르면 스크립트가 경고를 출력하며, 그 결과는 신뢰할 수 없습니다.

### ⚠️ .hwp와 .hwpx는 같은 kordoc이라도 표 표현이 다름

kordoc은 같은 표를 .hwpx에선 마크다운 표로, .hwp에선 HTML 표로 바꿉니다. 이 역시 형식 혼합 비교를 망치는 원인입니다.

### ⚠️ hwpx 편집은 안전규칙 필독

hwpx 내부 XML을 잘못 건드리면 **한글에서 파일이 아예 안 열립니다**.
`references/hwpx-editing-safety.md`의 규칙(run 안의 secPr/ctrl 요소 삭제 금지, linesegarray 갱신 처리 등)을 지키지 않은 편집은 파일 파손으로 이어집니다. 편집 전 반드시 복사본을 만드세요.

### ⚠️ 원본은 항상 읽기 전용

이 스킬의 모든 작업은 복사본이나 새 출력 파일에만 씁니다. 원본을 덮어쓰는 요청은 거부하도록 설계돼 있습니다.

### ⚠️ 이미지 OCR 인식은 완벽하지 않음

이미지·스캔 문서 OCR은 실제로 동작하지만(이 스킬 제작 과정에서 실행 검증함), 글자 인식 오류(띄어쓰기·오탈자 등)가 섞여 나올 수 있습니다. 특히 화질이 낮거나 손글씨가 섞인 문서는 결과를 반드시 원본과 대조하세요.

## 5. 한계점

| 한계 | 내용 |
|---|---|
| .hwp 직접 편집은 이 스킬 범위 밖 | 이 스킬은 .hwp를 읽기만 지원합니다. **기술적으로는 한글 COM 자동화로 .hwp 직접 편집이 가능**하며, 정말 필요하다면 아래 "hwp 직접 편집이 꼭 필요하다면" 항목을 참고하세요. 일반적인 경우 한글에서 .hwpx로 저장 후 이 스킬의 양식 편집(C절)을 쓰는 편이 더 안전합니다. |
| 예비 경로는 Windows 전용 | kordoc 실패 시의 한/글 COM 예비 추출은 Windows + 한/글 설치 PC에서만 동작 |
| 예비 경로 특수문자 | COM 추출은 일부 특수문자가 HTML 엔티티로 나올 수 있어 스크립트가 자동 보정하지만, kordoc 경로 대비 품질이 낮음 |
| 복잡한 병합표 | 셀 병합이 많은 표는 추출 시 구조가 단순화될 수 있음. 표 구조가 중요하면 `kordoc <파일> -o out.md`로 뽑아 육안 대조 권장 |
| 암호 문서 | 암호 걸린 hwp/hwpx는 지원하지 않음 |

### hwp 직접 편집이 꼭 필요하다면

이 스킬에는 포함돼 있지 않지만, 아래 두 가지가 있으면 Claude에게 "한글 COM으로 이 .hwp 파일 편집해줘"라고 요청할 수 있습니다.

1. Windows + 한/글(HWP) 프로그램 설치
2. `pip install pywin32` (`pyhwpx` 자동화용)

이때는 `find_replace_all`의 중복삽입 버그 등 hwp COM 자동화 특유의 함정을 반드시 지켜야 안전합니다 — `references/hwp-editing-safety.md`에 정리해 뒀으니 편집 전 반드시 읽으세요.

## 6. 문제 해결

| 증상 | 조치 |
|---|---|
| `ModuleNotFoundError: No module named 'lxml'` | 양식 편집에 필요한 lxml이 없습니다. `pip install lxml`(Cowork에서는 `python3 -m pip install lxml`) 후 재시도. 읽기·비교는 lxml 없이도 되기 때문에 "일부만 되는" 증상으로 나타납니다 |
| `ModuleNotFoundError: No module named 'pdfplumber'` | PDF 추출용 선택 패키지입니다. `pip install pdfplumber` 후 재시도 |
| `python: command not found` (Cowork) | 샌드박스에 `python3`만 있는 경우입니다. Claude에게 `python3`으로 실행해 달라고 요청 |
| 이미지·스캔 OCR이 안 됨 (Cowork) | `--omit=optional`로 설치하면 OCR 의존성이 빠집니다. 옵션 없이 `npm install kordoc`으로 재설치 |
| `kordoc executable not found` | INSTALL.md ②를 다시 — `npm install -g kordoc` 후 새 터미널에서 재시도. 전역 설치가 아니라 특정 폴더에만 설치한 경우(Claude Desktop Cowork 등)에는 환경변수 `KORDOC_BIN`에 `node_modules/.bin/kordoc` 절대경로를 지정하면 위치와 무관하게 인식됩니다 |
| 추출 결과 0단락 오류 | 파일 경로 확인(한글·공백 포함 경로는 따옴표), 파일이 다른 프로그램에서 열려 있으면 닫기 |
| 비교 결과가 수백 건 | 두 파일 형식이 다른지 확인 — 경고 메시지 참조 |
| 편집한 hwpx가 안 열림 | 백업 복사본으로 복구 후, 안전규칙 문서를 지켜 재작업 |
| OCR 결과에 오탈자가 많음 | 화질 문제일 가능성이 큼. 가능하면 더 선명한 스캔본으로 재시도 |
