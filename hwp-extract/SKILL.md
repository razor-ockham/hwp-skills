---
name: hwp-extract
description: 한글 문서(hwp·hwpx·pdf·이미지)에서 텍스트를 추출(스캔·이미지는 OCR)하고, 두 문서를 비교(diff)하고, 기존 hwpx 양식에 값을 안전하게 채워 넣고, 문서의 표 서식을 추출하는 범용 스킬. "hwp 읽어줘", "hwpx 내용 추출", "이 이미지/스캔 문서 글자 읽어줘", "두 문서 비교해줘", "변경점 찾아줘", "이 양식에 채워줘", "표 서식 뽑아줘" 등 요청 시 사용. 새 문서를 백지에서 만들 때는 hwp-gen 스킬 사용.
---

# hwp-extract — 한글 문서 추출·비교·양식 채우기

hwp/hwpx 문서를 다루는 3가지 작업을 처리한다. 새 문서 생성은 이 스킬 범위 밖 — `hwp-gen` 스킬을 사용한다.

**사전 요구**: `INSTALL.md` 참조 (Node.js 18+, kordoc, Python 3, lxml). 실행 전 `kordoc --version`으로 설치 확인. 미설치면 사용자에게 INSTALL.md 안내 후 중단.

- C절(양식 편집)은 `lxml`을 요구한다. `ModuleNotFoundError: No module named 'lxml'`이 나면 `pip install lxml`(리눅스 샌드박스는 `python3 -m pip install lxml`)을 안내한다 — A·B절은 표준 라이브러리만 쓰므로 lxml 없이도 동작한다. "일부 기능만 실패" 증상의 첫 번째 의심 대상이다.
- 예시 명령은 `python`으로 적혀 있으나, `python: command not found`가 나는 환경(리눅스 샌드박스 다수)에서는 `python3`으로 바꿔 실행한다.

**PATH에 kordoc이 안 잡히면**(`kordoc: command not found` — 특히 Claude Desktop Cowork처럼 매 명령마다 환경이 초기화되는 샌드박스에서 발생):

1. **kordoc 절대경로를 한 번 찾는다**: `find / -maxdepth 6 -path '*/node_modules/.bin/kordoc' 2>/dev/null | head -1` (범위를 좁힐 수 있으면 `/` 대신 연결 폴더 경로로).
2. **찾은 경로를 `KORDOC_BIN`으로 넘겨 실행한다** — PATH 등록은 시도하지 말 것(샌드박스에선 다음 명령으로 안 이어짐):
   ```bash
   KORDOC_BIN=/찾은/경로/node_modules/.bin/kordoc python scripts/extract_text.py --input <파일> --output out.json
   ```
   `KORDOC_BIN`을 주면 입력 파일·작업 폴더 위치와 무관하게 항상 kordoc 엔진을 쓴다. **입력 파일과 작업 폴더가 둘 다 npm 설치 폴더 밖이면 이 방법 외엔 자동 탐지가 실패**한다(업로드 저장소에 있는 파일이 전형적인 사례).
   `KORDOC_BIN`이 설정된 상태에서 kordoc 실행이 실패하면 스크립트는 **다른 엔진으로 폴백하지 않고 즉시 실패**한다(엔진을 못 박은 지시를 어기지 않기 위함). 실패하면 경로·node 설치 상태를 고치고 재실행한다.
3. A절의 `kordoc <파일> -o out.md` 같은 **직접 bash 호출**도 같은 절대경로를 매 호출마다 그대로 쓴다.

`KORDOC_BIN` 없이도 `scripts/extract_text.py`는 **입력 파일 폴더 → 작업 폴더 → 스크립트 폴더** 순으로 상위 6단계까지 `node_modules/.bin/kordoc`을 자동 탐색하므로, 문서가 npm 설치 폴더 안에 있으면 별도 조치가 필요 없다.

⚠️ **폴백 전환 stderr 경고가 뜨면 그 결과를 그대로 쓰지 말 것.** kordoc과 zip+XML은 단락 분할 단위가 달라(측정: 같은 회의록 문서가 114단락 vs 528단락) 비교 작업이 전부 오탐이 된다. 경고가 보이면 위 `KORDOC_BIN` 방법으로 해결한 뒤 재실행한다.

## Step 0: 작업 판별

| 요청 | 경로 |
|---|---|
| "내용 읽어줘 / 추출해줘 / 요약해줘" | A. 추출 |
| "이 이미지/스캔 문서에서 글자 읽어줘" | A. 추출 (OCR) |
| "두 문서 비교 / 뭐가 바뀌었나" | B. 비교 |
| "이 hwpx 양식에 값 채워줘 / 문구 바꿔줘" | C. 양식 편집 |
| "이 문서 표 서식을 다른 문서에도 적용해줘" | D. 표 서식 추출 |
| "새로 만들어줘 / 초안 작성" | 범위 밖 → hwp-gen |
| "이 양식에 맞춰 보고서 작성해줘"(본문을 새로 써서 채움) | 범위 밖 → hwp-gen |

**hwp-gen과의 경계**: 양식에 **본문을 생성해 채우면** hwp-gen, 이미 있는 문구를 **부분 치환하면** hwp-extract다.

## A. 추출

```bash
python scripts/extract_text.py --input <파일.hwp|.hwpx|.pdf> --output out.json
```

- 결과: `{"paragraphs": [{"idx", "text"}, ...]}` JSON. 요약·분석용이면 이 JSON을 읽는다.
- 마크다운 형태가 필요하면(표 구조 유지) kordoc 직접 호출: `kordoc <파일> -o out.md`
- 이미지(png/jpg/webp)나 스캔 PDF는 kordoc이 OCR을 자동/옵션 적용한다: `kordoc <이미지 또는 스캔.pdf> --ocr -o out.md`. 인식 오류가 섞일 수 있으므로 결과를 원본과 대조하라고 사용자에게 안내한다.
- 추출 결과가 0단락이면 스크립트가 예외를 던진다 — 빈 결과를 정상 취급하지 말 것.
- 원본 파일은 절대 수정하지 않는다. 읽기 전용.

## B. 비교 (변경 전/후)

```bash
python scripts/extract_text.py --input before.hwpx --output before.json
python scripts/extract_text.py --input after.hwpx  --output after.json
python scripts/diff_docs.py --before before.json --after after.json --output diff.json
```

- **양쪽 파일은 같은 형식이어야 한다** (.hwpx끼리 또는 .hwp끼리). 형식이 다르면 diff_docs.py가 경고를 낸다 — 그 diff는 신뢰 불가, 사용자에게 한쪽을 같은 형식으로 저장해 달라고 요청한다.
- `change_count`는 변경 블록 수(연속 변경 1묶음 = 1블록)다. 단락 수가 아니다.
- 0건이면 "변경 없음"으로 단정하지 말고 정말 의도한 전/후 쌍인지 사용자에게 확인한다.

## C. hwpx 양식 편집 (값 채우기)

기존 hwpx 파일의 XML을 직접 조작해 값을 채운다. **작업 전 `references/hwpx-editing-safety.md`를 반드시 읽는다** — run 내 secPr/ctrl 삭제 금지, linesegarray 처리 등 파일이 깨지는 함정과 안전 절차가 정리돼 있다.

- 헬퍼: `scripts/hwpx_common.py` (`replace_text_anywhere`, `remove_own_lineseg`, `audit_runs` 등)
- 원본은 복사본을 떠서 작업하고, 편집 후 한글 프로그램에서 열리는지(또는 `kordoc validate`) 확인한다.
- .hwp(구형 바이너리) 편집은 이 스킬 범위 밖 — 사용자에게 hwpx로 변환 저장을 요청한다. 한글 COM 자동화로 .hwp를 직접 편집하는 것 자체는 기술적으로 가능하나(별도 안전규칙 필요), 이 스킬에는 포함하지 않았다.

## D. 표 서식 추출

```bash
kordoc profile <참조.hwpx> -o 서식.json
```

- 참조 문서의 표 테두리·음영·열폭·셀 글꼴을 JSON으로 뽑는다. hwp-gen 스킬의 `kordoc generate --profile 서식.json`으로 같은 표 서식을 새 문서에 재현할 때 쓴다.

## 공통 규칙

- 원본 무수정: 모든 작업은 복사본 또는 신규 출력 파일로.
- 추출·비교 결과를 보고할 때 파서 출처(kordoc/COM/XML)가 섞였다는 stderr 경고가 있었으면 반드시 사용자에게 전달한다.
- 세부 사용법·한계는 `MANUAL.md`, 비개발자 안내는 `쉬운설명서.md`.

## 파일 구성

```
hwp-extract/
├── SKILL.md                          # 이 파일 (Claude용 지침)
├── INSTALL.md                        # 설치 가이드 (사람용)
├── MANUAL.md                         # 상세 매뉴얼 + 주의점·한계점 (사람용)
├── 쉬운설명서.md                     # 비개발자용 쉬운 안내 (사람용)
├── references/
│   ├── hwpx-editing-safety.md        # hwpx(XML) 편집 안전규칙 (C절 편집 전 필독)
│   └── hwp-editing-safety.md         # hwp(COM) 편집 안전규칙 (.hwp 직접 편집 시 필독, 이 스킬 기본 범위 밖)
└── scripts/
    ├── extract_text.py               # 추출 (kordoc 우선, COM/XML 폴백)
    ├── diff_docs.py                  # 두 문서 비교
    └── hwpx_common.py                # hwpx 편집 헬퍼
```
