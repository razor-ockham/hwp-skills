# hwp-extract 설치 가이드

## 처음이라면 이 순서로 읽으세요

비개발자라면 `쉬운설명서.md`부터 읽으세요. 이 문서는 설치 단계만 상세히 다룹니다. 설치 후 사용법·주의점은 `MANUAL.md`를 보세요.

이 스킬이 정상 작동하려면 아래 프로그램들이 PC에 설치되어 있어야 합니다.
전제 환경: **Windows + Claude Code**. (핵심 기능은 Mac/Linux에서도 동작하지만, 아래 ⑤ 예비 경로는 Windows 전용입니다.)

**한눈에 보기 — 무엇이 왜 필요한가**

| 항목 | 필수/선택 | 없으면 안 되는 기능 |
|---|---|---|
| Node.js 18+ | 필수 | 전부 |
| kordoc | 필수 | 전부 |
| Python 3 | 필수 | 추출·비교 |
| **lxml** | **필수** | **양식 편집(값 채우기)** |
| pdfplumber | 선택 | PDF 추출 |
| 한/글 + pywin32 | 선택 | .hwp 예비 추출·직접 편집 |

## Claude Desktop(Cowork)에서도 되나요?

**됩니다 — 실제로 설치·실행까지 검증했습니다.** 다만 Windows에 설치한 kordoc을 그대로 쓰는 방식은 안 되고, 아래 순서를 따라야 합니다.

**왜 Windows 설치본을 못 쓰나**: Cowork는 리눅스 샌드박스에서 실행됩니다. Windows용으로 설치한 kordoc은 OS별 바이너리가 달라 그 폴더를 연결해도 실행되지 않습니다. Cowork 안에서 리눅스용으로 새로 설치해야 합니다(본인 PC의 기존 전역 설치와는 별개이며 서로 간섭하지 않습니다).

### Cowork 설치 순서

**① 작업용 새 폴더를 하나 만들어 Cowork에 연결합니다** (예: 바탕화면에 `cowork-kordoc`). 기존 npm 전역 설치 폴더는 연결하지 마세요.

**② 그 폴더에 kordoc을 설치합니다.** Cowork 대화창에 이렇게 요청하세요:

```
이 연결된 폴더 안에 kordoc을 설치해줘: npm install kordoc --omit=optional
설치 후 npx kordoc --version 으로 확인해줘.
```

`--omit=optional`은 OCR·PDF 렌더링용 대용량 의존성을 빼서 가볍게 설치하는 옵션입니다. hwp·hwpx 추출과 비교에는 영향이 없지만, **이 옵션으로 설치하면 이미지·스캔 문서 OCR은 쓸 수 없습니다.**

> **OCR(이미지·스캔 문서 글자 읽기)이 필요하면** 옵션 없이 설치하세요:
> ```
> 이 연결된 폴더 안에 kordoc을 설치해줘: npm install kordoc
> ```
> 설치 용량과 시간이 크게 늘어나는 대신 `kordoc <이미지> -o out.md` OCR 경로가 열립니다.

**③ 샌드박스 안에 Python 패키지를 설치합니다.** 추출·비교 스크립트가 Python으로 동작하고, 양식 편집은 `lxml`을 씁니다. Cowork 대화창에 이렇게 요청하세요:

```
python3 -m pip install lxml
설치 후 python3 -c "import lxml; print('ok')" 로 확인해줘.
PDF도 다룰 거면 pdfplumber도 같이 설치해줘.
```

> 샌드박스에는 `python` 별칭이 없고 `python3`만 있는 경우가 많습니다. Claude가 `python: command not found`를 만나면 "`python` 대신 `python3`으로 실행해줘"라고 알려 주세요.

**④ 스킬을 업로드합니다.** Cowork 왼쪽 사이드바 **Customize → 스킬 → 추가**에서 `hwp-extract.skill` 파일을 업로드합니다(hwp-gen도 쓰려면 함께).

> `.skill` 파일은 저장소 최상위에 들어 있습니다. GitHub에서 **Code → Download ZIP**으로 받아 압축을 풀면 `hwp-extract.skill`·`hwp-gen.skill`이 바로 보입니다.

### 사용 시 주의 — kordoc 경로

Cowork 샌드박스는 **명령마다 환경이 초기화**돼서 PATH 등록이 다음 명령으로 이어지지 않습니다. 그래서 상황에 따라 다음과 같이 동작합니다.

| 상황 | 결과 |
|---|---|
| 문서가 **연결 폴더 안**에 있음 | 스킬이 `node_modules/.bin/kordoc`을 자동으로 찾아 씀 — 별도 조치 불필요 |
| 문서가 연결 폴더 **밖**(업로드 파일 등)에 있음 | 자동 탐지 실패 → 아래 `KORDOC_BIN` 방법 필요 |

문서가 연결 폴더 밖에 있으면 Cowork에 이렇게 요청하세요:

```
find로 node_modules/.bin/kordoc 절대경로를 찾아서, KORDOC_BIN 환경변수로 넘겨 실행해줘.
PATH 등록은 시도하지 마.
```

이 방법은 파일·작업 폴더 위치와 무관하게 항상 동작합니다(검증 완료).

> ⚠️ 만약 "kordoc 추출 실패 — zip+XML 방식으로 전환합니다" 경고가 뜨면 **그 결과를 쓰지 마세요.** 다른 엔진으로 추출된 것이라 단락 수가 크게 달라지고(같은 문서가 114단락 vs 528단락), 두 문서 비교 작업이 전부 오탐이 됩니다. 위 `KORDOC_BIN` 방법으로 해결한 뒤 다시 실행하세요.

Claude Code를 쓰면 이런 경로 문제 없이 전역 설치(`npm install -g kordoc`)만으로 동작합니다(무료, https://claude.com/product/claude-code).

## 필수 설치

### ① Node.js 18 이상

kordoc(한글 문서 변환 엔진)을 돌리는 데 필요합니다.

- 다운로드: https://nodejs.org (LTS 버전 선택)
- 설치 확인 (명령 프롬프트 또는 PowerShell에서):
  ```
  node --version
  ```
  `v18` 이상 숫자가 나오면 성공.

### ② kordoc

한글 문서(hwp·hwpx)를 읽는 핵심 엔진입니다. Node.js 설치 후:

```
npm install -g kordoc
```

- 공식 저장소: https://github.com/chrisryugj/kordoc
- npm 페이지: https://www.npmjs.com/package/kordoc
- 설치 확인:
  ```
  kordoc --version
  ```

### ③ Python 3

추출·비교 스크립트(extract_text.py, diff_docs.py) 실행용입니다.

- 다운로드: https://www.python.org/downloads/ (설치 시 "Add python.exe to PATH" 체크 필수)
- 설치 확인:
  ```
  python --version
  ```
  `python`을 쳤는데 Microsoft Store 페이지가 열리면 PATH 체크를 놓친 것입니다. 재설치하면서 "Add python.exe to PATH"를 체크하세요.

### ④ lxml

hwpx 양식에 값을 채우는 편집 기능(`scripts/hwpx_common.py`)이 쓰는 XML 처리 라이브러리입니다. **없으면 "양식에 값 채워줘" 요청이 `ModuleNotFoundError: No module named 'lxml'`로 실패합니다.** 읽기·비교는 이것 없이도 동작하기 때문에, 빠뜨리면 "일부만 되는" 상태가 되어 원인을 찾기 어렵습니다.

```
pip install lxml
```

- 설치 확인:
  ```
  python -c "import lxml; print('ok')"
  ```

필수 Python 패키지는 `requirements.txt`로도 한 번에 설치할 수 있습니다:

```
pip install -r requirements.txt
```

## 선택 설치 (예비 경로용)

### ⑤ 한/글(HWP) 프로그램 + pywin32 — .hwp 예비 추출·직접 편집용

kordoc이 어떤 이유로 .hwp 파일을 못 읽을 때 쓰는 예비 추출 경로이며, .hwp를 직접 편집(이 스킬 기본 범위 밖, `MANUAL.md` "hwp 직접 편집이 꼭 필요하다면" 참고)하려면 동일하게 필요합니다.
**Windows + 한/글(HWP)이 설치된 PC에서만 동작합니다.** 한/글이 이미 있다면:

```
pip install pywin32
```

### ⑥ pdfplumber — PDF 추출용

PDF 파일도 추출하려면:

```
pip install pdfplumber
```

## 스킬 설치 (Claude Code)

1. 이 `hwp-extract` 폴더 전체를 아래 경로에 복사합니다:
   ```
   C:\Users\<사용자이름>\.claude\skills\hwp-extract
   ```
2. Claude Code를 재시작합니다.
3. Claude Code에서 "hwpx 파일 읽어줘"라고 요청해 스킬이 작동하는지 확인합니다.

## 설치 점검 요약

| 확인 명령 | 기대 결과 | 필수 여부 |
|---|---|---|
| `node --version` | v18 이상 | 필수 |
| `kordoc --version` | 버전 숫자 출력 | 필수 |
| `python --version` | Python 3.x | 필수 |
| `python -c "import lxml; print('ok')"` | `ok` 출력 | 필수 (양식 편집) |
| `python -c "import pdfplumber; print('ok')"` | `ok` 출력 | 선택 (PDF 추출) |

4줄까지 모두 통과해야 3대 기능(읽기·비교·채우기)이 전부 동작합니다. lxml 줄에서 실패하면 읽기·비교는 되지만 양식 편집만 실패합니다.
