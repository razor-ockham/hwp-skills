# hwp-skills

Claude Code용 한글 문서(hwp·hwpx) 처리 스킬 모음입니다. 스킬 2개가 들어 있습니다.

| 스킬 | 유형 | 하는 일 |
|---|---|---|
| [hwp-extract](hwp-extract/) | 추출·정합형 | 기존 문서 읽기(hwp·hwpx·pdf), 두 문서 비교(diff), hwpx 양식에 값 채우기 |
| [hwp-gen](hwp-gen/) | 생성형 | 공문·보고서·계획서·회의록 등 공공기관 스타일 hwpx 문서를 백지에서 생성 |

## 빠른 시작

1. **사전 설치** — 각 스킬 폴더의 `INSTALL.md` 참조. 공통 필수:
   - Node.js 18+ — https://nodejs.org
   - kordoc — `npm install -g kordoc` (https://github.com/chrisryugj/kordoc)
   - Python 3 (hwp-extract만) — https://www.python.org/downloads/
2. **스킬 설치** — 스킬 폴더(`hwp-extract`, `hwp-gen`)를 통째로 `C:\Users\<사용자>\.claude\skills\`에 복사 후 Claude Code 재시작.
3. **확인** — Claude Code에서 "hwpx 파일 읽어줘" 또는 "공문 하나 hwpx로 만들어줘" 요청.

## 문서 안내

각 스킬 폴더에 같은 구성의 문서가 들어 있습니다:

- `쉬운설명서.md` — 비개발자용. 처음이면 여기부터.
- `INSTALL.md` — 사전 설치 환경과 링크.
- `MANUAL.md` — 상세 사용법 + 주의점·한계점.
- `SKILL.md` — Claude가 읽는 작업 지침(사람이 읽을 필요는 없음).

## 환경 전제

- Windows + Claude Code 기준으로 작성됨. 핵심 기능(kordoc 경로)은 Mac/Linux에서도 동작하나, hwp-extract의 예비 추출 경로(한/글 COM)는 Windows + 한/글 설치 PC 전용.
- 자세한 한계는 각 스킬의 `MANUAL.md` "한계점" 절 참조.

## 의존 오픈소스

- [kordoc](https://github.com/chrisryugj/kordoc) (MIT) — hwp/hwpx 파싱·생성 엔진. 이 저장소에 포함되지 않으며 npm으로 별도 설치.

## 저장소 관리 규칙

이 저장소는 배포 스냅샷입니다. 원본 소스는 관리자 로컬(`skills-src\`)에 있으며, 갱신 시 원본에서 재복사 후 커밋합니다.
