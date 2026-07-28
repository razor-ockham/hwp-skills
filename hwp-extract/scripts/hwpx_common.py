#!/usr/bin/env python3
# 이 파일의 원본은 skills-src\_shared\hwpx_common.py 하나뿐이다.
# 각 스킬 scripts\ 아래 사본은 skills-src\tools\pack.ps1이 패키징 시 자동 복사한 것 —
# 사본을 직접 수정하지 말 것.
# 의존성: lxml (표준 라이브러리 아님 — hwp-extract\requirements.txt 참조).
"""
hwpx 편집 스킬 공통 헬퍼.

generate_review_from_meeting.py(수탁)와 generate_witak_from_meeting.py(위탁)에
문자 그대로(또는 사실상) 동일하게 중복되어 있던 헬퍼만 추출한 모듈이다.
동작 변경 위험 0을 원칙으로 하며, 두 스크립트에서 의미가 다른 함수는 담지 않는다.

의존성: 표준 라이브러리 + lxml (두 원본 스크립트와 동일).
"""

from lxml import etree

HP_NS = 'http://www.hancom.co.kr/hwpml/2011/paragraph'
HP_T = f'{{{HP_NS}}}t'
HP_P = f'{{{HP_NS}}}p'
HP_RUN = f'{{{HP_NS}}}run'
HP_LSA = f'{{{HP_NS}}}linesegarray'
ns = {'hp': HP_NS}


# ══════════════════════════════════════════════════════════════
# 블록 자동 탐지
#   두 스킬의 classify_block / find_blocks는 마커 문자열까지 동일하므로
#   파라미터화 없이 그대로 추출한다.
# ══════════════════════════════════════════════════════════════

def classify_block(p):
    """root 자식 hp:p 블록을 분류."""
    t = ''.join((x.text or '') for x in p.xpath('.//hp:t', namespaces=ns))
    if '<참고>' in t or '참고> 심의 요청서' in t:
        return 'PARTICIP_MARKER'
    if '【안건' in t and '적합성 심의' in t and '별첨' in t:
        return 'ITEM_HEADER'
    if '안건별 개요' in t:
        return 'AGENDA_OVERVIEW_HEAD'
    return None


def find_blocks(root):
    """root 자식 hp:p들을 순회해서 본문박스·참고영역·안건별개요 블록 인덱스를 자동 탐지.

    반환:
      {
        'item_boxes': [i0, i1, ...],        # 각 안건의 본문박스 root-자식 인덱스
        'ref_ranges': [(s0, e0), ...],      # 각 안건의 참고 영역 root-자식 인덱스 범위(inclusive)
        'overview_idx': int or None,        # 안건별 개요 표 블록 인덱스
      }
    """
    children = [c for c in root if c.tag == HP_P]
    n = len(children)
    classes = [classify_block(p) for p in children]
    item_boxes = [i for i, k in enumerate(classes) if k == 'ITEM_HEADER']
    partis = [i for i, k in enumerate(classes) if k == 'PARTICIP_MARKER']
    agenda_heads = [i for i, k in enumerate(classes) if k == 'AGENDA_OVERVIEW_HEAD']
    ref_ranges = []
    for p_idx in partis:
        next_item = None
        for ib in item_boxes:
            if ib > p_idx:
                next_item = ib; break
        end = (next_item - 1) if next_item is not None else (n - 1)
        ref_ranges.append((p_idx, end))
    overview_idx = (agenda_heads[0] + 1) if agenda_heads and agenda_heads[0] + 1 < n else None
    return {'item_boxes': item_boxes, 'ref_ranges': ref_ranges, 'overview_idx': overview_idx}


# ══════════════════════════════════════════════════════════════
# leaf 헬퍼
# ══════════════════════════════════════════════════════════════

def get_leaves(block):
    """block 내 leaf hp:p (자손 hp:p 없는) 리스트.

    ⚠ 맹점(실사고, 2026-07-24): 표(hp:tbl)를 포함한 문단은 그 표 안에 hp:p가
    있어서 leaf가 아니므로 이 목록에서 통째로 빠진다. "2. 세부 내용: ①…"처럼
    표 바로 앞뒤에 붙은 헤더/캡션이 표를 포함한 상위 문단의 run에 있는 경우,
    이 함수만 믿고 leaf를 순회하며 본문 박스를 재작성하면 그 텍스트를 놓치고
    옛 내용이 그대로 남는다. leaf 기반 전체 재작성 후에는 반드시
    `block.iter(HP_T)`로 전체 run을 다시 훑어 누락이 없는지 재확인할 것
    (`hwpx-editing-safety.md` 규칙 3 참고).
    """
    return [p for p in block.iter(HP_P) if not p.xpath('.//hp:p', namespaces=ns)]


def get_leaf_texts(block):
    """block 내 leaf hp:p들의 텍스트 리스트.

    ⚠ get_leaves()와 동일한 맹점 있음 — 표를 포함한 문단의 직계 텍스트는 빠진다.
    """
    result = []
    for p in block.iter(HP_P):
        if not p.xpath('.//hp:p', namespaces=ns):
            result.append(''.join((x.text or '') for x in p.xpath('.//hp:t', namespaces=ns)))
    return result


def set_leaf_text_preserving_prefix(leaf_p, new_tail_text):
    """'∙ 라벨: 값' 형태에서 라벨(콜론 포함)은 보존하고 그 뒤 값 부분만 교체.

    콜론 뒤 공백 hp:t는 건너뛰고 첫 '값' hp:t에 new_tail_text를 넣은 뒤
    그 이후 hp:t는 모두 비운다. 샘플이 값을 여러 run으로 쪼개 둔 경우의
    잔여 run(예: '(주)', '20,000천 원 ')을 제거한다.
    콜론을 못 찾으면 마지막 hp:t만 교체(기존 동작).
    """
    texts = leaf_p.xpath('.//hp:t', namespaces=ns)
    if not texts:
        return
    colon_idx = -1
    for i, t in enumerate(texts):
        if t.text and ':' in t.text:
            colon_idx = i
            break
    if colon_idx < 0 or colon_idx + 1 >= len(texts):
        texts[-1].text = new_tail_text
        return
    val_idx = colon_idx + 1
    while val_idx < len(texts) - 1 and (texts[val_idx].text or '').strip() == '':
        val_idx += 1
    texts[val_idx].text = new_tail_text
    for t in texts[val_idx + 1:]:
        t.text = ''


def strip_line_seg_arrays(root):
    """section 전체에서 lineSegArray 제거(레이아웃 재계산 강제).

    ⚠ 경고: 미수정 문단의 음수 spacing lineseg 캐시(예: spacing="-240" —
    얇은 셀·장식 줄)까지 삭제되어 줄 높이 재계산으로 양식이 깨질 수 있다
    (_shared/hwpx-editing-safety.md 규칙 1). 기존 수탁·위탁 스크립트의
    실증된 동작 보존을 위해 유지하는 함수이며, 신규 편집 코드는
    remove_own_lineseg(targeted 방식)를 우선 사용할 것.
    """
    for lsa in list(root.iter(HP_LSA)):
        par = lsa.getparent()
        if par is not None:
            par.remove(lsa)


# ══════════════════════════════════════════════════════════════
# targeted 편집 헬퍼 (hwpx-editing-safety.md 규칙 1·2·4)
#   신규 hwpx 직접 편집 코드의 기본 도구. 기존 함수 동작과 무관하게 추가만 됨.
# ══════════════════════════════════════════════════════════════

def remove_own_lineseg(p):
    """해당 p의 '직계' linesegarray만 삭제 (하위 표 내부 문단은 건드리지 않음)."""
    for c in list(p):
        if c.tag == HP_LSA:
            p.remove(c)


def nearest_p(elem):
    """elem을 포함하는 가장 가까운 조상 hp:p 반환 (없으면 None)."""
    cur = elem.getparent()
    while cur is not None and cur.tag != HP_P:
        cur = cur.getparent()
    return cur


def replace_text_anywhere(scope_elem, old_text, new_text):
    """scope_elem 하위 전체(표 내부 포함)에서 old_text가 든 hp:t만 교체.

    lineseg 캐시는 '그 t가 속한 최소 단위 p'의 직계만 삭제하고,
    미수정 문단(빈 셀·장식 셀 등)의 캐시는 보존한다.
    교체가 한 건도 없으면 AssertionError — 침묵 실패 방지.
    """
    replaced = 0
    for t in scope_elem.iter(HP_T):
        if t.text and old_text in t.text:
            t.text = t.text.replace(old_text, new_text)
            replaced += 1
            host = nearest_p(t)
            if host is not None:
                remove_own_lineseg(host)
    assert replaced > 0, (
        f"'{old_text}' 를 찾지 못함 — 대상 텍스트를 구조 분석 출력에서 재확인할 것")
    return replaced


def audit_runs(p_elem):
    """각 run에 t 외의 구조 요소(secPr/ctrl/tbl 등)가 있는지 보고.

    반환: [(run_idx, kinds, protected), ...]
    protected=True인 run은 절대 삭제 금지 (페이지 설정·쪽번호·테두리 표 소실 위험).
    """
    report = []
    runs = [c for c in p_elem if c.tag == HP_RUN]
    for i, r in enumerate(runs):
        kinds = sorted({etree.QName(c.tag).localname for c in r})
        protected = bool(set(kinds) - {'t'})
        report.append((i, kinds, protected))
        print(f"run[{i}] children={kinds} {'★삭제금지' if protected else ''}")
    return report


# ══════════════════════════════════════════════════════════════
# 조사 판정
# ══════════════════════════════════════════════════════════════

def josa_wa_gwa(word):
    """마지막 글자 받침 유무 → '와'(없음)/'과'(있음)."""
    if not word:
        return '와'
    ch = word[-1]
    if '가' <= ch <= '힣':
        return '와' if (ord(ch) - 0xAC00) % 28 == 0 else '과'
    return '와'
