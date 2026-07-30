---
name: hwp-gen
description: 공문·기안문·보고서·계획서·회의록 등 공공기관 스타일 한글 문서(hwpx)를 생성하는 범용 스킬. 기본 업무용 양식에 맞춰 작성하거나, 사용자가 지정한 hwpx 양식에 맞춰 작성하거나, 양식 없이 백지에서 새로 만든다. 초안 표기법 검수와 참고 문서 표 서식 재현도 담당한다. "보고서 작성해줘", "공문 만들어줘", "이 양식에 맞춰 작성해줘", "기안문 생성", "이 초안 표기법 맞는지 검수해줘" 등 요청 시 사용. 기존 문서를 읽거나 비교하거나 문구만 부분 치환하는 작업은 hwp-extract 스킬 사용.
---

# hwp-gen — 한글 공문서 생성

세 가지 경로로 hwpx를 만든다. **어느 경로든 산출물은 항상 새 파일이며, 원본 양식은 수정하지 않는다.**

**사전 요구**: `INSTALL.md` 참조 (Node.js 18+, kordoc, Python 3, lxml). 실행 전 `kordoc --version`으로 확인. 미설치면 사용자에게 INSTALL.md 안내 후 중단.

- 양식 채우기 경로는 `lxml`을 요구한다. `ModuleNotFoundError: No module named 'lxml'`이 나면 `pip install lxml`(리눅스 샌드박스는 `python3 -m pip install lxml`)을 안내한다. 백지 생성 경로는 kordoc만 쓰므로 lxml 없이도 동작한다.
- 예시 명령은 `python`으로 적혀 있으나, `python: command not found`가 나는 환경에서는 `python3`으로 바꿔 실행한다.

**PATH에 kordoc이 안 잡히면**(`kordoc: command not found` 등 — 특히 Claude Desktop Cowork처럼 매 명령마다 환경이 초기화되는 샌드박스에서 발생): 작업 폴더 및 그 상위를 거슬러 올라가며 `node_modules/.bin/kordoc`을 찾아 그 절대경로로 직접 실행한다(예: `find . -maxdepth 4 -path '*/node_modules/.bin/kordoc'`). **PATH 등록을 시도하지 말고**(샌드박스에선 다음 명령으로 안 이어짐) `lint`·`generate`·`validate`·역추출 등 매 `kordoc` 호출마다 찾은 절대경로를 그대로 쓴다.

## Step 0: 경로 판별 (반드시 가장 먼저)

| 사용자 요청 | 경로 |
|---|---|
| 채울 hwpx 양식을 지정함 | **A. 지정 양식** — 그 파일을 양식으로 쓴다 |
| 양식 언급 없이 "보고서/자료 작성해줘" | **B. 기본 양식** — `assets/원내업무용.hwpx`를 쓴다 |
| "백지에서", "양식 없이", "기안문/보도자료로" 등 서식을 새로 뽑으라고 명시 | **C. 백지 생성** — kordoc 프리셋 |
| 기존 문서 읽기·비교·문구 부분 치환 | 범위 밖 → `hwp-extract` |

B와 C가 헷갈리면 **B를 기본으로 하되 한 번 확인한다**: "기본 업무용 양식으로 작성할까요, 아니면 기안문 같은 표준 서식으로 새로 만들까요?"

## A·B. 양식 채우기

절차와 지시(spec) 작성법은 `references/form-fill.md`를 읽고 그대로 따른다. 요약하면 이렇다.

```bash
python scripts/form_filler.py inspect --form <양식.hwpx> --output 맵.json
python scripts/form_filler.py fill --form <양식.hwpx> --spec 지시.json --output 결과.hwpx
kordoc validate 결과.hwpx
```

- `inspect` 결과의 `missing_prototypes`에 있는 계층은 그 양식이 지원하지 않는다. **비슷한 계층으로 대체하지 말고** 사용자에게 알린다.
- 슬롯 값에는 라벨 자리에 들어갈 값만 적는다(`대상: `·`❖` 같은 고정 문구는 양식이 갖고 있다).
- 안 쓰는 참고·붙임 블록은 `drop_blocks`로 없앤다. 그냥 두면 빈 껍데기가 남는다.
- 내용 설계(분량·문체·섹션 배분)가 필요하면 아래 C경로의 1~3단계를 먼저 거친 뒤 그 결과를 spec의 `body`로 옮긴다.

## C. 백지 생성 — kordoc 프리셋 (6단계)

### 1. 사전 질문 — `references/freeform-generation.md` §1

목표 분량 / 문체(개조식·서술식) / 내용 중점 3가지를 순서대로, 한 번에 하나씩 확정한다. 사용자가 이미 밝힌 항목은 생략.

### 2. 분량 설계 — §2·§3

페이지 → 문단 수 환산(페이지당 약 11문단) 후, 본문 작성 전에 섹션별 문단 배분표를 만들어 사용자에게 보여준다. 중점 섹션에 35~45% 배분.

### 3. 마크다운 초안 작성 — §4·§5

- 제목 15자 내외, 두괄식, 공문 관용 표현 준수.
- 구조: `#` 제목, `##` 장(Ⅰ. Ⅱ. …), `###` 절, `-` 항목, 표는 마크다운 표.
- 개조식/서술식은 1단계에서 확정한 값을 전체에 일관 적용.

### 3.5. 표기법 검수 (권장)

```bash
kordoc lint 초안.md
```

날짜·시간·금액·붙임 등 행정업무운영 편람 표기법 위반을 초안 단계에서 잡는다. error가 있으면 지적된 표기로 고친 뒤 다음 단계로.

### 4. hwpx 생성

```bash
kordoc generate 초안.md -o 결과.hwpx --preset <프리셋> --org "<기관명>"
```

프리셋 7종: `기안문` `보고서` `계획서` `통지` `회의록` `개조식` `보도자료` — 문서 성격에 맞는 것을 고르고, 애매하면 사용자에게 묻는다.
참고 문서와 같은 표 서식을 재현하고 싶으면 hwp-extract 스킬의 `kordoc profile 참조.hwpx -o 서식.json`으로 먼저 추출한 뒤 `--profile 서식.json`을 붙인다.

### 5. 검증 (생략 금지)

```bash
kordoc validate 결과.hwpx
```

- validate 실패 시 결과물을 전달하지 않는다 — 초안을 수정해 재생성.
- 추가 확인: `kordoc 결과.hwpx -o 확인.md`로 역추출해 내용 손실 여부를 대조한다.

### 6. 분량 검증 — §6

역추출본의 문단 수를 2단계 목표와 대조한다. 85% 미만이면 §6의 보강 순서(소제목 세분화 → 세부 근거 확장 → 참고 추가)로 보강 후 재생성. 미사여구로 채우기 금지.

## 공통 규칙

- 파일명·기관명 등 문서에 들어갈 고유 정보는 추측하지 말고 사용자에게 확인한다.
- 생성 산출물은 항상 새 파일 — 기존 파일 덮어쓰기 금지.
- 세부 사용법·한계는 `MANUAL.md`, 비개발자 안내는 `쉬운설명서.md`.

## 파일 구성

```
hwp-gen/
├── SKILL.md                          # 이 파일 (Claude용 지침)
├── INSTALL.md                        # 설치 가이드 (사람용)
├── MANUAL.md                         # 상세 매뉴얼 + 주의점·한계점 (사람용)
├── 쉬운설명서.md                     # 비개발자용 쉬운 안내 (사람용)
├── requirements.txt                  # Python 의존성 (lxml)
├── assets/
│   └── 원내업무용.hwpx               # 기본 양식 (B경로, 수정 금지)
├── scripts/
│   ├── form_filler.py                # 양식 채우기 엔진 (A·B경로)
│   └── hwpx_common.py                # hwpx 편집 헬퍼 (자동 복사본 — 직접 수정 금지)
└── references/
    ├── form-fill.md                  # 양식 채우기 지침 (A·B경로 필독)
    └── freeform-generation.md        # 내용 설계 지침 (분량·문체·배분·보강)
```
