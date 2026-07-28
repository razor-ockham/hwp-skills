# HWPX(XML) 직접 편집 안전 원칙

> **이 문서의 원본은 `skills-src\_shared\hwpx-editing-safety.md` 하나뿐이다.**
> 각 스킬 `references\` 아래 사본은 `tools\pack.ps1`이 패키징 시 자동 복사한 것 — 사본을 직접 수정하지 말 것.
>
> `.hwp`(구버전 바이너리) COM 편집 안전규칙은 별도 문서(`hwp-editing-safety.md`)에 있다.
> 이 문서는 **hwpx(zip+XML)를 lxml로 직접 조작**할 때의 규칙이다.
>
> 출처: 외부 스킬 new-hwpx-master v5.1(2026-07-20)의 실사고 기반 규칙을 이 스킬군에 맞게 이식(2026-07-23).

## 공통 전제

- 절대로 XML을 문자열(f-string/concat/`.replace()`/`re.sub()`)로 조합하지 않는다 — 반드시 lxml 트리 조작.
- 절대로 section XML 전체를 새로 작성하지 않는다 — 기존 트리에서 최소 변경.
- 텍스트 내용으로 위치를 추측하지 말고, 먼저 구조(부모-자식 인덱스)를 출력해 확인한 뒤 조작한다.
- 원본을 직접 덮어쓰지 않는다: 스크래치 사본에서 작업 → 검증 → 승인 후 반영.
- **참고(원본) 텍스트를 다른 위치로 옮겨 적을 때는 요약·재구성·생략 금지 — 원문 그대로.** 상세는 규칙 7.

## 규칙 1: lineseg 캐시는 "수정한 최소 단위 p의 직계만" 삭제 (targeted)

`<linesegarray>`는 편집기가 저장한 줄 배치 캐시다. 텍스트를 바꾼 `<hp:p>`에서 삭제하지 않으면 글자가 겹쳐 보인다. 삭제하면 한컴오피스가 열 때 재계산한다.

**단, 문서 전체(또는 p 하위 전체)를 재귀 일괄 삭제하면 안 된다.** 미수정 문단의 **음수 spacing lineseg 캐시**(예: `spacing="-240"` — 얇은 셀, 장식용 빨간 줄 등)까지 지워지면 줄 높이가 재계산되며 양식이 깨지는 치명 오류가 실제 발생했다.

```python
def remove_own_lineseg(p):
    """해당 p의 '직계' linesegarray만 삭제 (하위 표 내부 문단은 건드리지 않음)"""
    for c in list(p):
        if etree.QName(c.tag).localname == 'linesegarray':
            p.remove(c)
```

> `hwpx_common.py`의 기존 `strip_line_seg_arrays()`(문서 전체 일괄 삭제)는 수탁·위탁 회의자료 양식에서 실운영 무사고가 실증된 기존 스크립트 전용이다. **신규 편집 코드는 targeted 방식(`remove_own_lineseg`)을 기본으로 쓴다.** 특히 음수 spacing lineseg가 존재하는 양식(장식 줄·얇은 셀)에서는 targeted가 필수다. 판단 기준: 편집 전 `grep`으로 `spacing="-` 존재 여부를 확인하고, 있으면 절대 전체 삭제를 쓰지 않는다.

## 규칙 2: run 구조 보호 — run 안에 secPr/ctrl/tbl이 있으면 그 run 삭제 절대 금지

표지·제목 문단은 흔히 다음 복합 구조다:

```
p
 ├─ run: secPr(페이지 설정) + ctrl(colPr)   ← 삭제 시 페이지 레이아웃 파괴
 ├─ run: ctrl(pageNum)                      ← 삭제 시 쪽번호 소실
 └─ run: tbl(테두리 박스 표)                 ← 삭제 시 제목 박스 통째 소실 (실사고)
```

run 삭제가 필요해 보이면 먼저 run 구성을 감사한다:

```python
def audit_runs(p_elem):
    """각 run에 t 외의 구조 요소(secPr/ctrl/tbl 등)가 있는지 보고.
    구조 요소가 하나라도 있으면 그 run은 절대 삭제 금지."""
    for i, r in enumerate(c for c in p_elem if etree.QName(c.tag).localname == 'run'):
        kinds = sorted({etree.QName(c.tag).localname for c in r})
        protected = bool(set(kinds) - {'t'})
        print(f"run[{i}] children={kinds} {'★삭제금지' if protected else ''}")
```

보호 대상 run이 있는 문단은 텍스트 교체를 규칙 4(`replace_text_anywhere`)로만 수행하고, run·tbl·secPr·ctrl 등 구조 요소는 어떤 경우에도 추가·삭제하지 않는다.

## 규칙 3: 교체 전 위치 판별 — 직계 run인가, 표 내부인가

제목·헤더류 텍스트는 문단 직계 run이 아니라 `tbl > tr > tc > subList > p` 내부에 있는 양식이 흔하다. 직계 run만 수정하는 방식을 쓰면 ① 표 안의 원래 텍스트는 그대로 남고 ② 새 텍스트가 표 바깥에 이중 삽입된다.

> **⚠ `get_leaves()`/`get_leaf_texts()` 맹점(실사고, 2026-07-24)**: 이 두 헬퍼는 "자손에 hp:p가 없는 문단"만 leaf로 반환한다. **표(hp:tbl)를 포함한 문단은 그 표 안에 hp:p가 있으므로 leaf가 아니라서 통째로 빠진다.** "2. 세부 내용: ①…" 처럼 표 바로 앞뒤에 붙은 헤더/캡션 텍스트가 표를 포함한 상위 문단의 run에 있는 경우, leaf 목록만 훑고 편집하면 이 텍스트를 놓치고 옛 내용이 그대로 남는다(실제로 항목 하나가 이렇게 누락됐다). leaf 기반으로 본문 박스를 통째로 재작성할 때는 편집 후 **`box.iter(HP_T)`로 전체 run을 다시 훑어 leaf 목록에 없던 텍스트가 없는지** 반드시 재확인한다.

```python
def locate_text(p_elem, needle):
    """needle이 직계 run에 있는지, tbl 내부에 있는지 판별"""
    for r in p_elem:
        if etree.QName(r.tag).localname != 'run':
            continue
        for c in r:
            local = etree.QName(c.tag).localname
            if local == 't' and c.text and needle in c.text:
                return 'direct'       # 직계 run → 해당 t만 교체
            if local == 'tbl':
                for t in c.iter():
                    if etree.QName(t.tag).localname == 't' and t.text and needle in t.text:
                        return 'nested_tbl'   # 표 내부 → replace_text_anywhere 사용
    return None
```

## 규칙 4: replace_text_anywhere — t 노드만 교체 + 교체 0건이면 실패 처리

```python
def nearest_p(elem):
    cur = elem.getparent()
    while cur is not None and etree.QName(cur.tag).localname != 'p':
        cur = cur.getparent()
    return cur

def replace_text_anywhere(scope_elem, old_text, new_text):
    """scope_elem 하위 전체(표 내부 포함)에서 old_text와 일치하는 t 노드만 교체.
    lineseg 캐시는 '그 t가 속한 최소 단위 p'의 직계만 삭제(규칙 1),
    미수정 문단(빈 셀·장식 셀 등)의 캐시는 반드시 보존한다."""
    replaced = 0
    for t in scope_elem.iter():
        if etree.QName(t.tag).localname == 't' and t.text and old_text in t.text:
            t.text = t.text.replace(old_text, new_text)
            replaced += 1
            host = nearest_p(t)
            if host is not None:
                remove_own_lineseg(host)
    assert replaced > 0, f"'{old_text}' 를 찾지 못함 — 대상 텍스트를 구조 분석 출력에서 재확인할 것"
    return replaced
```

## 규칙 5: 저장 직전 전체 검증 — 잔존 텍스트 스캔 + 이중 삽입 확인 + 누락 스캔

개별 문단 검증에 더해, 저장 직전 문서 전체를 스캔한다:

```python
# (a) 교체했어야 할 옛 텍스트·플레이스홀더가 하나라도 남아 있으면 실패
LEFTOVER_TARGETS = ["교체 전 텍스트1", "다른 과제의 잔여 문구", ...]
leftover = []
for t in root.iter():
    if etree.QName(t.tag).localname == 't' and t.text:
        for ph in LEFTOVER_TARGETS:
            if ph in t.text:
                leftover.append((ph, t.text[:50]))
assert not leftover, f"잔존 텍스트: {leftover} — 교체 누락"

# (b) 새로 넣은 텍스트가 이중 삽입되지 않았는지 (표 안+표 밖 중복이 전형)
texts = [t.text for t in target_block.iter()
         if etree.QName(t.tag).localname == 't' and t.text and t.text.strip()]
assert texts.count(NEW_TEXT) == 1, "새 텍스트가 없거나 중복 삽입됨"
```

구조를 건드린 문단은 구조 보존도 확인한다(예: 제목 문단의 tbl 존재, run 수 원본 대비 무변동).

```python
# (c) 누락 스캔: 참고(원본) 쪽에만 있고 옮긴 쪽에는 없는 문장/표/체크박스가 없는지
# "잔존 텍스트 0건"만으로는 부족하다 — 옛 텍스트가 안 남아있어도 새 내용이
# 통째로 빠졌을 수 있다(실사고: 참고의 하위 표를 옮긴 곳에서 통째로 누락).
# 참고 블록의 leaf 텍스트 개수·표 개수를 세어 옮긴 블록과 대략적으로 대조한다.
ref_tbl_count = len(list(ref_block.iter(HP_TBL)))
dst_tbl_count = len(list(dst_block.iter(HP_TBL)))
# 표 개수가 다르면 반드시 어느 표가 빠졌는지 원인 확인 후 진행
```

## 규칙 6: 재패키징 — mimetype 비압축 최우선 + 무결성 검증 + 복구 원칙

```python
import zipfile, os

with zipfile.ZipFile(output_path, 'w') as zf:
    mimetype_path = os.path.join(workdir, 'mimetype')
    if os.path.exists(mimetype_path):
        zf.write(mimetype_path, 'mimetype', compress_type=zipfile.ZIP_STORED)  # 반드시 첫 번째·비압축
    for dirpath, dirnames, filenames in os.walk(workdir):
        for filename in filenames:
            filepath = os.path.join(dirpath, filename)
            arcname = os.path.relpath(filepath, workdir)
            if arcname == 'mimetype':
                continue
            zf.write(filepath, arcname, compress_type=zipfile.ZIP_DEFLATED)

with zipfile.ZipFile(output_path, 'r') as zf:
    assert zf.testzip() is None, "ZIP 손상"
    with zf.open('Contents/section0.xml') as f:
        etree.parse(f)   # XML 파싱 가능 여부 확인
```

XML 저장 시 원본 선언을 보존한다:

```python
enc = tree.docinfo.encoding or 'UTF-8'
tree.write(path, xml_declaration=True, encoding=enc, standalone=tree.docinfo.standalone)
```

**검증 실패 시 복구**: 손상된 수정본을 고치려 들지 말고, 원본 XML에서 해당 문단을 deepcopy로 가져와 `parent.replace(손상된_p, 원본_p_deepcopy)` 후 텍스트 교체만 다시 수행한다.

## 규칙 7: 참고 → 본문 반영은 원문 그대로 — 요약·재구성·생략 금지 (실사고, 2026-07-24)

문서의 참고(원본) 영역 내용을 요약 박스나 다른 위치로 옮길 때, **"옮기는 쪽은 요약본이니 압축해도 된다"는 판단을 스스로 하지 않는다.** 실제로 다음이 전부 실사고였다:

- 원본 불릿 중 일부를 "부차적"이라 판단해 임의로 뺌
- 원본에 없는 그룹 제목을 새로 만들어 재구성함
- 원본 안의 부속 표를 "요약 박스에 불필요"라 판단해 통째로 누락
- 원본의 체크박스 기호(□/■)를 없애고 괄호 설명 문장으로 바꿔 씀
- 원본 안의 하위 표를 옮긴 쪽에 넣지 않고 누락

**원칙: 옮기는 대상이 문장이든 표든 체크박스든, 원본에 있는 형태(문장 개수·순서·표 구조·기호) 그대로 가져온다.** 다음만 허용:
- 라벨/헤더 문구를 대상 양식의 고유 템플릿에 맞추는 것(예: "○ 세부 내용" → "2. 세부 내용:")
- 표 안 값이 완전히 동일한데 컬럼 구성만 다른 경우 컬럼 매핑

내용 자체(문장 수, 세부 항목, 부속 표, 체크 기호)를 줄이거나 재배열하고 싶으면 **반드시 사용자에게 먼저 확인**한다. 표의 행 구성 정책도 마찬가지로 매번 사용자에게 확인한다.

**표 구조를 확장해야 할 때(항목 수가 늘어 행이 더 필요한 경우)**: 셀 안에 여러 줄을 우겨넣어 회피하지 말고, 참고 표의 실제 `<hp:tr>`(rowSpan 포함)를 deepcopy해서 그대로 삽입하는 것이 기본값이다. "구조 변경이 위험하다"는 이유로 멀티라인 셀 편법을 쓰면 결과 표 형태가 원문과 달라진다 — 위험 관리는 규칙 1~6(lineseg·run·mimetype 등)으로 하고, 표 자체의 행 구조는 원문을 그대로 복제한다.

## 규칙 8: 여러 run에 걸친 스타일(볼드·색상 등)은 leaf당 1-run 통일 방식으로 뭉개지 않는다

`texts[0].text = new_text; 나머지 t.text = ''` 방식(leaf의 첫 hp:t에 전체 텍스트를 몰아넣고 나머지를 비움)은 구현이 간단하지만, 원본이 한 문단 안에서 부분적으로 다른 charPr(볼드·색상·밑줄 등)을 쓰고 있었다면 그 스타일 경계를 전부 첫 run 스타일 하나로 통일시켜버린다. 옮기려는 원문에 부분 강조(볼드 처리된 단어, 색이 다른 구간 등)가 있으면:

1. 먼저 원문 쪽 run 구성(`audit_runs`/직접 순회)을 확인해 스타일이 바뀌는 지점을 파악한다.
2. 대상 leaf에 스타일 경계 수만큼 run이 이미 있으면 그 경계에 맞춰 각 run의 텍스트를 나눠 넣는다.
3. run 수가 부족하면 원문의 해당 run을 deepcopy해서 삽입하고(규칙 2 — secPr/ctrl/tbl 있는 run은 예외), 텍스트만 교체한다.
4. "어차피 텍스트만 맞으면 된다"고 스타일 손실을 감수하고 진행하지 않는다 — 사전에 판단이 서지 않으면 사용자에게 스타일 유지 범위를 확인한다.
