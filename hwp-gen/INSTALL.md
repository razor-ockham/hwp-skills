# hwp-gen 설치 가이드

이 스킬이 정상 작동하려면 아래 프로그램들이 PC에 설치되어 있어야 합니다.
전제 환경: **Windows + Claude Code**. (문서 생성 기능 자체는 Mac/Linux에서도 동작합니다.)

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
