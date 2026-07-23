# hwp-extract 매뉴얼 — 사용법·주의점·한계점

설치가 끝났다는 전제입니다. 설치는 `INSTALL.md`, 처음이라면 `쉬운설명서.md`부터 보세요.

## 1. 기능 요약

| 기능 | 하는 일 | 사용 도구 |
|---|---|---|
| 추출 | hwp·hwpx·pdf 내용을 텍스트/JSON으로 꺼냄 | `scripts/extract_text.py` 또는 `kordoc` 직접 |
| 비교 | 변경 전/후 두 문서의 달라진 부분 찾기 | `scripts/diff_docs.py` |
| 양식 편집 | 기존 hwpx 양식의 빈칸·문구를 채우거나 교체 | `scripts/hwpx_common.py` + 안전규칙 문서 |

Claude Code에서는 명령어를 직접 칠 필요 없이 자연어로 요청하면 됩니다:
- "이 hwpx 파일 내용 요약해줘"
- "변경 전후 계획서 두 개 비교해서 바뀐 부분 알려줘"
- "이 양식의 기관명 칸을 ○○으로 바꿔줘"

## 2. 직접 실행 시 명령어

```
# 추출
python scripts/extract_text.py --input 문서.hwpx --output out.json

# 마크다운으로 추출 (표 구조 보기 좋게)
kordoc 문서.hwpx -o out.md

# 비교
python scripts/extract_text.py --input before.hwpx --output before.json
python scripts/extract_text.py --input after.hwpx  --output after.json
python scripts/diff_docs.py --before before.json --after after.json --output diff.json
```

## 3. 주의점 (실제 사고 사례 기반)

### ⚠️ 서로 다른 방식으로 추출한 문서끼리 비교 금지

같은 문서라도 추출 엔진(kordoc / 한글 COM / XML)마다 단락을 나누는 단위가 다릅니다.
실측: 동일 내용 문서를 서로 다른 엔진으로 추출해 비교하자 **약 1,250개 단락 전부가 "변경됨"으로 오탐**됐습니다.
→ 비교할 두 파일은 반드시 **같은 형식**(.hwpx끼리 / .hwp끼리)으로 준비하세요. 형식이 다르면 스크립트가 경고를 출력하며, 그 결과는 신뢰할 수 없습니다.

### ⚠️ .hwp와 .hwpx는 같은 kordoc이라도 표 표현이 다름

kordoc은 같은 표를 .hwpx에선 마크다운 표로, .hwp에선 HTML 표로 바꿉니다. 이 역시 형식 혼합 비교를 망치는 원인입니다.

### ⚠️ hwpx 편집은 안전규칙 필독

hwpx 내부 XML을 잘못 건드리면 **한글에서 파일이 아예 안 열립니다**.
`references/hwpx-editing-safety.md`의 규칙(run 안의 secPr/ctrl 요소 삭제 금지, linesegarray 갱신 처리 등)을 지키지 않은 편집은 파일 파손으로 이어집니다. 편집 전 반드시 복사본을 만드세요.

### ⚠️ 원본은 항상 읽기 전용

이 스킬의 모든 작업은 복사본이나 새 출력 파일에만 씁니다. 원본을 덮어쓰는 요청은 거부하도록 설계돼 있습니다.

## 4. 한계점

| 한계 | 내용 |
|---|---|
| .hwp 편집 불가 | 구형 .hwp 파일은 읽기만 가능. 편집하려면 한글에서 .hwpx로 저장 후 작업 |
| 예비 경로는 Windows 전용 | kordoc 실패 시의 한/글 COM 예비 추출은 Windows + 한/글 설치 PC에서만 동작 |
| 예비 경로 특수문자 | COM 추출은 일부 특수문자가 HTML 엔티티로 나올 수 있어 스크립트가 자동 보정하지만, kordoc 경로 대비 품질이 낮음 |
| OCR·lint·profile 미검증 | kordoc에는 이미지 OCR, 문서 lint, profile 기능도 있으나 이 스킬 제작 과정에서 **검증하지 않았습니다**. 동작을 보장하지 않으며, 필요 시 kordoc 공식 문서(https://github.com/chrisryugj/kordoc)를 직접 참조하세요 |
| 복잡한 병합표 | 셀 병합이 많은 표는 추출 시 구조가 단순화될 수 있음. 표 구조가 중요하면 `kordoc <파일> -o out.md`로 뽑아 육안 대조 권장 |
| 암호 문서 | 암호 걸린 hwp/hwpx는 지원하지 않음 |

## 5. 문제 해결

| 증상 | 조치 |
|---|---|
| `kordoc executable not found` | INSTALL.md ②를 다시 — `npm install -g kordoc` 후 새 터미널에서 재시도 |
| 추출 결과 0단락 오류 | 파일 경로 확인(한글·공백 포함 경로는 따옴표), 파일이 다른 프로그램에서 열려 있으면 닫기 |
| 비교 결과가 수백 건 | 두 파일 형식이 다른지 확인 — 경고 메시지 참조 |
| 편집한 hwpx가 안 열림 | 백업 복사본으로 복구 후, 안전규칙 문서를 지켜 재작업 |
