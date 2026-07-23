# hwp-extract 설치 가이드

이 스킬이 정상 작동하려면 아래 프로그램들이 PC에 설치되어 있어야 합니다.
전제 환경: **Windows + Claude Code**. (핵심 기능은 Mac/Linux에서도 동작하지만, 아래 ④ 예비 경로는 Windows 전용입니다.)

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

## 선택 설치 (예비 경로용)

### ④ 한/글(HWP) 프로그램 + pywin32 — .hwp 예비 추출용

kordoc이 어떤 이유로 .hwp 파일을 못 읽을 때만 쓰는 예비 경로입니다.
**Windows + 한/글이 설치된 PC에서만 동작합니다.** 한/글이 이미 있다면:

```
pip install pywin32
```

### ⑤ pdfplumber — PDF 추출용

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

| 확인 명령 | 기대 결과 |
|---|---|
| `node --version` | v18 이상 |
| `kordoc --version` | 버전 숫자 출력 |
| `python --version` | Python 3.x |
