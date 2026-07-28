# hwp-gen 설치 가이드

## 처음이라면 이 순서로 읽으세요

비개발자라면 `쉬운설명서.md`부터 읽으세요. 이 문서는 설치 단계만 상세히 다룹니다. 설치 후 사용법·주의점은 `MANUAL.md`를 보세요.

이 스킬이 정상 작동하려면 아래 프로그램들이 PC에 설치되어 있어야 합니다.
전제 환경: **Windows + Claude Code**. (문서 생성 기능 자체는 Mac/Linux에서도 동작합니다.)

## Claude Desktop(Cowork)에서도 되나요?

**됩니다 — 실제로 공문 생성(lint → generate → validate)까지 검증했습니다.** 다만 Windows에 설치한 kordoc은 그대로 못 쓰고, Cowork 안에서 리눅스용으로 새로 설치해야 합니다.

### Cowork 설치 순서

**①** 작업용 새 폴더를 하나 만들어 Cowork에 연결합니다(예: 바탕화면에 `cowork-kordoc`).

**②** 그 폴더에 kordoc을 설치합니다. Cowork 대화창에 이렇게 요청하세요:

```
이 연결된 폴더 안에 kordoc을 설치해줘: npm install kordoc --omit=optional
설치 후 npx kordoc --version 으로 확인해줘.
```

**③** **Customize → 스킬 → 추가**에서 `hwp-gen.skill` 파일을 업로드합니다.

> `.skill` 파일은 저장소 최상위에 들어 있습니다. GitHub에서 **Code → Download ZIP**으로 받아 압축을 풀면 `hwp-gen.skill`·`hwp-extract.skill`이 바로 보입니다.

hwp-gen은 Python을 쓰지 않으므로 샌드박스에 추가로 설치할 Python 패키지는 없습니다(hwp-extract를 함께 쓴다면 그쪽 `INSTALL.md`의 Python 단계를 따르세요).

### 사용 시 주의 — kordoc 경로

Cowork 샌드박스는 명령마다 환경이 초기화돼 PATH 등록이 유지되지 않습니다. 문서 생성 요청 시 이렇게 덧붙이세요:

```
find로 node_modules/.bin/kordoc 절대경로를 찾아서, kordoc 호출마다 그 절대경로를 직접 써줘.
PATH 등록은 시도하지 마.
```

hwp-extract도 함께 쓴다면 kordoc은 한 번만 설치하면 됩니다 — 같은 엔진을 공유합니다. 자세한 배경은 `hwp-extract/INSTALL.md`의 같은 섹션을 참고하세요.

Claude Code를 쓰면 이런 경로 문제 없이 전역 설치(`npm install -g kordoc`)만으로 동작합니다(무료, https://claude.com/product/claude-code).

## 필수 설치

### ① Node.js 18 이상

kordoc(한글 문서 생성 엔진)을 돌리는 데 필요합니다.

- 다운로드: https://nodejs.org (LTS 버전 선택)
- 설치 확인 (명령 프롬프트 또는 PowerShell에서):
  ```
  node --version
  ```
  `v18` 이상 숫자가 나오면 성공.

### ② kordoc

마크다운을 공공기관 서식의 hwpx 문서로 바꿔 주는 핵심 엔진입니다. Node.js 설치 후:

```
npm install -g kordoc
```

- 공식 저장소: https://github.com/chrisryugj/kordoc
- npm 페이지: https://www.npmjs.com/package/kordoc
- 설치 확인:
  ```
  kordoc --version
  ```

hwp-extract 스킬을 이미 설치했다면 ①·②는 이미 끝나 있습니다 — 같은 엔진을 공유합니다.

## 스킬 설치 (Claude Code)

1. 이 `hwp-gen` 폴더 전체를 아래 경로에 복사합니다:
   ```
   C:\Users\<사용자이름>\.claude\skills\hwp-gen
   ```
2. Claude Code를 재시작합니다.
3. Claude Code에서 "간단한 공문 하나 hwpx로 만들어줘"라고 요청해 스킬이 작동하는지 확인합니다.

## 설치 점검 요약

| 확인 명령 | 기대 결과 |
|---|---|
| `node --version` | v18 이상 |
| `kordoc --version` | 버전 숫자 출력 |
