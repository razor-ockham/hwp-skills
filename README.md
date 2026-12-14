# hwp-skills

한글 문서(hwp·hwpx) 처리 스킬 모음입니다. 스킬 2개가 들어 있습니다. **Claude Code와 Claude Desktop(Cowork) 양쪽에서 동작을 검증**했습니다 — Cowork는 설치 방법이 다르니 "환경 전제" 절을 참고하세요.

| 스킬 | 유형 | 하는 일 |
|---|---|---|
| [hwp-extract](hwp-extract/) | 추출·정합형 | 기존 문서 읽기(hwp·hwpx·pdf·이미지, OCR 포함), 두 문서 비교(diff), hwpx 양식에 값 채우기, 표 서식 추출 |
| [hwp-gen](hwp-gen/) | 생성형 | 공문·보고서·계획서·회의록 등 공공기관 스타일 hwpx 문서 생성 — 원내 서식 4종(기안문, 보고서 1쪽형·표지형, 보도자료)·지정 양식·백지 3가지 경로, 표기법 검수 |

## 0. 파일 받기

GitHub 저장소 페이지에서 초록색 **Code** 버튼 → **Download ZIP** → 압축을 풉니다. 풀린 폴더(`hwp-skills-main`) 안에 아래가 모두 들어 있습니다.

```
hwp-skills-main/
├── hwp-extract/          # Claude Code용 스킬 폴더
├── hwp-gen/              # Claude Code용 스킬 폴더 (원내 서식 4종 assets/ 포함)
├── hwp-extract.skill     # Cowork 업로드용 번들
└── hwp-gen.skill         # Cowork 업로드용 번들
```

git을 쓴다면 `git clone https://github.com/razor-ockham/hwp-skills.git` 도 됩니다. git 설치는 필수가 아닙니다.

## 시작하기 — 먼저 본인 환경을 고르세요

Claude를 쓰는 방법이 두 가지고 **설치 방법이 서로 다릅니다.** 해당하는 쪽만 따라 하세요(둘 다 실제로 동작을 검증했습니다).

| 내가 쓰는 것 | 어떻게 생겼나 | 설치 방법 |
|---|---|---|
| **Claude Desktop — Cowork** | 데스크톱 앱, 왼쪽에 "Cowork" 메뉴 | 아래 **[A]** |
| **Claude Code** | 검은 명령창(터미널)에 명령을 쳐서 사용 | 아래 **[B]** |

둘 다 쓴다면 A·B를 각각 한 번씩 하면 됩니다. 서로 간섭하지 않습니다.

### [A] Claude Desktop — Cowork

Cowork는 내 PC가 아니라 **별도 리눅스 샌드박스**에서 실행됩니다. 
Windows에 설치한 kordoc은 그쪽에서 실행되지 않으므로, Cowork 안에서 따로 설치해야 합니다
(내 PC의 기존 전역 설치와 간섭 없음).

1. **작업용 새 폴더**를 하나 만들어 Cowork에 연결 (기존 npm 전역 설치 폴더는 연결하지 말 것)
2. Cowork 대화창에 요청:
   ```
   이 연결된 폴더 안에 kordoc을 설치해줘: npm install kordoc --omit=optional
   설치 후 npx kordoc --version 으로 확인해줘.
   ```
   `--omit=optional`은 OCR·PDF 렌더링 의존성을 제외합니다. **이미지·스캔 문서 OCR이 필요하면 옵션 없이 `npm install kordoc`으로 설치**하세요(용량·시간이 크게 늘어납니다).
3. 샌드박스 안에 Python 패키지를 설치:
   ```
   python3 -m pip install lxml
   설치 후 python3 -c "import lxml; print('ok')" 로 확인해줘.
   PDF도 다룰 거면 pdfplumber도 같이 설치해줘.
   ```
   `lxml`은 **두 스킬 모두** 필요합니다 — hwp-extract의 양식 편집, hwp-gen의 양식 채우기가 이걸 씁니다. 없으면 그 기능만 실패하고 읽기·비교·백지 생성은 그대로 되기 때문에 원인을 찾기 어렵습니다. `pdfplumber`는 hwp-extract의 PDF 예비 경로에만 씁니다.
4. **Customize(사용자 지정) → 스킬 → 추가**에서 `hwp-extract.skill` / `hwp-gen.skill` 업로드 (0절에서 받은 ZIP 최상위에 있습니다)
5. 확인 — 문서를 올리고 "이 hwpx 요약해줘" 또는 "공문 하나 만들어줘"라고 요청

> 샌드박스에는 `python` 별칭 없이 `python3`만 있는 경우가 많습니다. `python: command not found`가 보이면 "`python3`으로 실행해줘"라고 알려 주세요.

**kordoc 경로 주의**: Cowork 샌드박스는 명령마다 환경이 초기화돼 PATH 등록이 유지되지 않습니다.

| 상황 | 결과 |
|---|---|
| 다룰 문서가 연결 폴더 **안**에 있음 | 스킬이 `node_modules/.bin/kordoc`을 자동 탐지 — 조치 불필요 |
| 문서가 연결 폴더 **밖**(대화창 업로드 파일 등) | Cowork에 `find로 node_modules/.bin/kordoc 절대경로를 찾아서, KORDOC_BIN 환경변수로 넘겨 실행해줘` 라고 요청 |

> ⚠️ "zip+XML 방식으로 전환합니다" 경고가 뜨면 **그 결과를 쓰지 마세요.** 다른 엔진이라 단락 수가 크게 달라지고(같은 문서가 114단락 vs 528단락) 문서 비교가 전부 오탐이 됩니다. `KORDOC_BIN`으로 해결한 뒤 재실행하세요.

### [B] Claude Code

1. **사전 설치** (각 스킬 폴더 `INSTALL.md`에 상세)
   - Node.js 18+ — https://nodejs.org
   - kordoc — `npm install -g kordoc` (https://github.com/chrisryugj/kordoc)
   - Python 3 — https://www.python.org/downloads/ (설치 시 "Add python.exe to PATH" 체크)
   - lxml (양식 편집·양식 채우기 필수) — `pip install lxml` 또는 `pip install -r hwp-extract/requirements.txt`
2. **스킬 설치** — 스킬 폴더(`hwp-extract`, `hwp-gen`)를 통째로 `C:\Users\<사용자>\.claude\skills\`에 복사 후 Claude Code 재시작
3. **확인** — "hwpx 파일 읽어줘" 또는 "공문 하나 hwpx로 만들어줘"처럼 자연어로 요청

설치 점검 (넷 다 값이 나와야 두 스킬의 기능이 전부 동작합니다):

```
node --version
kordoc --version
python --version
python -c "import lxml; print('ok')"
```

앞의 두 줄만 있어도 문서 읽기·비교와 백지 문서 생성은 됩니다. 양식에 채우는 기능만 뒤의 두 줄을 요구합니다.

개인정보·비공개 자료는 넣지 않습니다.

## 처음이라면 이 순서로

각 스킬 폴더 안 문서를 아래 순서로 읽으세요 (두 스킬 모두 동일 구성):

1. `쉬운설명서.md` — 비개발자용. 이 스킬이 뭘 하는지, 왜 필요한지.
2. `INSTALL.md` — 환경별 설치 절차(Cowork / Claude Code)와 링크.
3. `MANUAL.md` — 상세 사용법 + 주의점·한계점. **여기서도 자연어 요청("~해줘")이 1순위**이고, 명령어 직접 실행은 스킬 없이 터미널에서 쓸 때만 참고하는 부분입니다.
4. `SKILL.md` — Claude가 내부적으로 따르는 작업 지침. 사람이 읽을 필요는 없습니다.

## 그 밖의 전제

- Windows 기준으로 작성됨. 핵심 기능(kordoc 경로)은 Mac/Linux에서도 동작하나, hwp-extract의 예비 추출·hwp 직접 편집 경로(한/글 COM)는 Windows + 한/글 설치 PC 전용.
- hwp-gen의 백지 생성 경로는 Node.js와 kordoc만 있으면 동작합니다. 양식에 채우는 경로는 Python 3 + lxml이 추가로 필요합니다.
- hwp-gen에는 원내 서식 4종이 들어 있습니다: 기안문(`assets/기안문.hwpx`), 보고서 1쪽형·표지형(`assets/원내업무용.hwpx`, 표지 유무만 다름), 보도자료(`assets/보도자료.hwpx`). 양식을 따로 지정하지 않으면 이 4종 중 문서에 맞는 것으로 작성되고, 다른 양식을 주면 그 양식의 서식을 그대로 씁니다.
- 자세한 한계는 각 스킬의 `MANUAL.md` "한계점" 절 참조.

## 의존 오픈소스

- [kordoc](https://github.com/chrisryugj/kordoc) (MIT) — hwp/hwpx 파싱·생성 엔진. 이 저장소에 포함되지 않으며 npm으로 별도 설치.

## 저장소 관리 규칙

이 저장소는 배포 스냅샷입니다. 원본 소스는 관리자 로컬(`skills-src\`)에 있으며, 갱신 시 원본에서 재복사 후 커밋합니다.
`.skill` 번들은 `skills-src\tools\pack.ps1`로 만들어 저장소 최상위에 함께 커밋합니다(Cowork 사용자가 ZIP 하나로 끝낼 수 있도록).
