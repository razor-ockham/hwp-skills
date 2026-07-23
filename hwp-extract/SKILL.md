---
name: hwp-extract
description: 한글 문서(hwp·hwpx)에서 텍스트를 추출하고, 두 문서를 비교(diff)하고, 기존 hwpx 양식에 값을 안전하게 채워 넣는 범용 스킬. "hwp 읽어줘", "hwpx 내용 추출", "두 문서 비교해줘", "변경점 찾아줘", "이 양식에 채워줘" 등 요청 시 사용. 새 문서를 백지에서 만들 때는 hwp-gen 스킬 사용.
---

# hwp-extract — 한글 문서 추출·비교·양식 채우기

hwp/hwpx 문서를 다루는 3가지 작업을 처리한다. 새 문서 생성은 이 스킬 범위 밖 — `hwp-gen` 스킬을 사용한다.

**사전 요구**: `INSTALL.md` 참조 (Node.js 18+, kordoc, Python 3). 실행 전 `kordoc --version`으로 설치 확인. 미설치면 사용자에게 INSTALL.md 안내 후 중단.

## Step 0: 작업 판별

| 요청 | 경로 |
|---|---|
| "내용 읽어줘 / 추출해줘 / 요약해줘" | A. 추출 |
| "두 문서 비교 / 뭐가 바뀌었나" | B. 비교 |
| "이 hwpx 양식에 값 채워줘 / 문구 바꿔줘" | C. 양식 편집 |
| "새로 만들어줘 / 초안 작성" | 범위 밖 → hwp-gen |

## A. 추출

```bash
python scripts/extract_text.py --input <파일.hwp|.hwpx|.pdf> --output out.json
```

- 결과: `{"paragraphs": [{"idx", "text"}, ...]}` JSON. 요약·분석용이면 이 JSON을 읽는다.
- 마크다운 형태가 필요하면(표 구조 유지) kordoc 직접 호출: `kordoc <파일> -o out.md`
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
- .hwp(구형 바이너리) 편집은 이 스킬 범위 밖 — 사용자에게 hwpx로 변환 저장을 요청한다.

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
│   └── hwpx-editing-safety.md        # hwpx 편집 안전규칙 (편집 전 필독)
└── scripts/
    ├── extract_text.py               # 추출 (kordoc 우선, COM/XML 폴백)
    ├── diff_docs.py                  # 두 문서 비교
    └── hwpx_common.py                # hwpx 편집 헬퍼
```
