# HWP(구버전 바이너리) COM 편집 안전 원칙

> 이 문서는 `.hwp`(구버전 바이너리)를 **한글(HWP) COM 자동화**(`pyhwpx`)로 직접 편집할 때의 안전규칙이다.
> hwpx(zip+XML)를 lxml로 직접 조작할 때는 `hwpx-editing-safety.md`를 대신 참고한다.
> hwp-extract 스킬은 기본적으로 .hwp를 읽기 전용으로만 다루며, 이 문서는 그럼에도 .hwp를 직접 편집해야 하는 경우를 위한 참고 자료다.

`.hwp`는 hwpx처럼 XML을 직접 조작할 수 없다. 반드시 한글(HWP) COM 자동화(`pyhwpx`)로 열어서 편집해야 하며, 아래 3가지 함정을 실제 작업 세션에서 겪었다.

## 함정 1: `find_replace_all`(HWP "AllReplace" 액션)의 간헐적 중복삽입 버그

`hwp.find_replace_all(old, new)`를 순차 호출하면 **간헐적으로(대략 절반 확률)** 텍스트가 `new,new` 또는 `new,new,new,new`처럼 2~4중으로 겹쳐 삽입된다. 재현 조건은 명확하지 않으며(HWP/pyhwpx 버전 이슈로 추정), 리턴값(`True`/`False`)도 성공 여부를 신뢰성 있게 반영하지 않는다.

**→ 절대 `find_replace_all`을 쓰지 않는다.** 대신 아래 3단계 조합을 쓴다:

```python
found = hwp.find(old, direction="Forward")   # 단일 매치로 이동, 선택 상태가 됨
hwp.Delete()                                  # 선택된 old 텍스트 삭제
hwp.insert_text(new)                          # 커서 위치에 new 삽입
```

주의: `find()`와 `Delete()` 사이에 `hwp.get_selected_text()`를 호출하면 안 된다 — 이 함수는 내부적으로 `self.Cancel()`을 호출해 선택을 취소시키는 부작용이 있다(디버깅 목적으로 선택 텍스트를 확인하고 싶으면 `keep_select=True` 인자를 반드시 넘긴다).

## 함정 2: 삽입 직후 Forward 방향 검색 실패

새 문단을 하나 추가한 직후, "방금 삽입한 텍스트"를 다음 삽입의 앵커(기준점)로 삼아 `find(text, direction="Forward")`를 호출하면 **찾지 못한다.** 커서가 이미 그 텍스트를 지나쳐 있어서, Forward 검색은 커서 이후 영역만 스캔하기 때문이다.

**→ "직전에 내가 만든 텍스트"를 다시 찾을 때는 반드시 `direction="AllDoc"`을 쓴다** (문서 처음부터 다시 스캔). 일반적인 순차 치환(옛 텍스트를 찾아 바꾸는 경우)은 `Forward`로 충분하다 — AllDoc이 필요한 건 오직 "이번 세션에서 방금 삽입/치환한 새 텍스트를 다시 앵커로 쓰는 경우"뿐이다.

```python
def insert_paragraph_after(hwp, prev_para_text, new_text, direction="AllDoc"):
    hwp.find(prev_para_text, direction=direction)
    hwp.Run("MoveParaEnd")
    hwp.Run("BreakPara")
    hwp.insert_text(new_text)
```

## 함정 3: 표 셀 경계를 넘는 `SelectText`의 치명적 삭제 위험

문단/셀 여러 개를 한 번에 교체하고 싶어서, 시작 앵커와 끝 앵커를 각각 `find()` + `get_pos()`로 좌표를 얻은 뒤 `hwp.SelectText(spara=.., spos=.., epara=.., epos=..)`로 그 사이 전체를 선택하려 시도하면 위험하다.

`get_pos()`가 반환하는 첫 번째 값(list id)이 시작/끝 앵커에서 **다르면**(즉 서로 다른 표 셀에 속하면), `SelectText`가 의도와 무관한 범위를 선택하고, 그 상태에서 `Delete()`를 호출하면 **문서의 전혀 무관한 광범위한 영역이 통째로 삭제된다.** 실제로 재현했을 때 편집 대상과 전혀 다른, 문서 앞부분의 큰 블록이 사라졌다.

**→ 삭제/삽입은 항상 단일 `find()` 매치가 위치한 하나의 문단 또는 하나의 셀 안에서만 수행한다.** 여러 셀에 걸친 범위 선택은 시도하지 않는다. 문단 전체를 지우고 싶을 때는:

```python
def delete_paragraph_containing(hwp, anchor_text, direction="Forward"):
    hwp.find(anchor_text, direction=direction)
    hwp.Run("MoveParaBegin")
    hwp.Run("MoveSelParaEnd")
    hwp.Delete()
```

셀 안에 있던 항목 수(예: 5개)를 더 적거나(3개) 더 많은(7개) 새 항목 수로 바꿔야 할 때는:
- 새 항목 수가 old보다 적으면 → 필요한 만큼만 치환하고 나머지는 `delete_paragraph_containing`으로 삭제
- 새 항목 수가 old보다 많으면 → old를 다 치환한 뒤 `insert_paragraph_after`로 부족한 만큼 추가

## 부수 효과: 서식(볼드 등) 무의식 상속

위 방법으로 텍스트만 교체하면 기존 문단의 글자서식(폰트·크기·볼드 등)이 자동 유지된다. 이는 대개 바람직하지만, **옛 텍스트의 우연한 볼드가 새 텍스트에도 그대로 남아** 마치 "이 부분이 근거로 강조된 것"처럼 오인될 수 있다. 편집 후 hwpx로 변환(`hwp.save_as(path, format="HWPX")`)해서 `Contents/header.xml`의 `<hh:charPr>` 중 `<hh:bold/>`가 있는 id를 모아, `Contents/section0.xml`의 `<hp:run charPrIDRef="...">` 텍스트와 대조하면 어디가 볼드인지 확인할 수 있다. 의미 없는 볼드가 섞여 있으면 사용자에게 반드시 고지한다.

## 검증 방법 (모든 편집 후 필수)

1. `scripts/extract_text.py`(또는 동등한 COM `GetTextFile("TEXT")` 추출)로 재추출해 의도한 텍스트가 정확히 들어갔는지 확인
2. 편집 전 원본을 별도로 백업 복사해두고, 편집 후 전체 텍스트 diff로 **의도한 부분 외 무변경**을 확인
3. 원본 파일을 직접 덮어쓰지 않고 **스크래치 사본에서 먼저 작업 → 검증 → 사용자 승인 후 원본 반영** 순서를 지킨다
