#!/usr/bin/env python3
"""양식 견본 기반 hwpx 채우기 엔진.

원칙: 스타일 ID(charPr·paraPr·borderFill)를 코드에 적지 않는다.
양식 안에 이미 들어 있는 견본 문단을 복제해 텍스트만 갈아끼운다.
그래서 양식이 개정돼도 이 파일을 고칠 일이 없다.

사용법:
  python form_filler.py inspect --form 양식.hwpx [--output 맵.json]
      양식을 훑어 슬롯(자리표시자)·본문 견본 목록을 JSON으로 낸다.

  python form_filler.py fill --form 양식.hwpx --spec 지시.json --output 결과.hwpx
      지시대로 채운 hwpx를 만든다.

지시(spec) JSON 형식:
  {
    "slots": {"5:0": "2026년 사업 추진계획", "18:0": "추진계획(안)"},
    "drop_blocks": [33, 36],
    "body": [
      {"type": "section",    "text": "추진 개요"},
      {"type": "subsection", "text": "근거"},
      {"type": "bullet",     "text": "(대상) 24개 과제"},
      {"type": "subbullet",  "text": "세부 항목"},
      {"type": "note",       "text": "합계 24개"},
      {"type": "blank"},
      {"type": "table", "headers": ["구분", "내용"], "rows": [["①", "착수"]]}
    ]
  }

공문 양식(기안문)은 본문이 Ⅰ./□/○ 대신 1. 가. 1) 가) (1) (가) 항목 체계다.
이때 body에는 {"type": "item", "level": 1~6, "text": "..."}를 쓰고 번호는 자동으로 붙는다.
수신자·참조·제목 같은 칸은 칸 이름(양식의 필드명)이나 왼쪽 라벨로 slots에 적는다:
  {"slots": {"수신자": "○○○", "참조": "○○○", "제목": "교육 안내"}}
표지를 빼고 본문 쪽만 쓰려면 "cover": false (로고·부서 줄은 남는다).

slots 값은 **라벨 자리에 들어갈 값만** 적는다. '대상: KoPub돋움체 Bold 21pt'
슬롯에는 '기본연구사업 24개 과제'라고만 적는다 — '대상: '은 양식의 고정 문구라
그대로 보존되므로, 값에 다시 쓰면 '대상: 대상: …'이 된다.

slots에 적지 않은 글꼴 라벨 슬롯은 빈 문자열로 지워진다.
쓰지 않을 표 블록(참고·붙임 등)은 drop_blocks에 블록 번호를 적어 통째로 없앤다.
번호는 inspect가 내는 blocks 목록에서 확인한다.
"""

import argparse
import json
import os
import re
import sys
import zipfile
from copy import deepcopy

from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpx_common import HP_NS, HP_P, HP_T, HP_RUN, remove_own_lineseg, nearest_p  # noqa: E402

HH_NS = 'http://www.hancom.co.kr/hwpml/2011/head'
HP = '{%s}' % HP_NS
HH = '{%s}' % HH_NS
HP_TBL = HP + 'tbl'
HP_TR = HP + 'tr'
HP_TC = HP + 'tc'
HP_LSA_TAG = HP + 'linesegarray'

SECTION_ENTRY = 'Contents/section0.xml'
HEADER_ENTRY = 'Contents/header.xml'

# ══════════════════════════════════════════════════════════════
# 자리표시자 판별
# ══════════════════════════════════════════════════════════════

# 골격 양식이 "이 자리는 이 글꼴"이라고 적어 둔 라벨. 산출물에 남으면 실패다.
FONT_LABEL_RE = re.compile(
    r'(?:HY헤드라인M|휴먼명조|KoPub바탕체\s*Light\.?|KoPub돋움체\s*(?:Bold|Medium|Light)'
    r'|한양중고딕|중고딕|함초롬바탕|함초롬돋움|맑은\s*고딕)\s*,?\s*\d+\s*pt'
    r'(?:\s*,\s*굵게)?')

# 00실·제00조·2026. 00. 00. 류. 의도적으로 남길 수도 있으므로 경고만 한다.
NUM_PLACEHOLDER_RE = re.compile(r'00\s*(?:실|팀|조|과|년|월|일)|제\s*0+\s*조|\b0{2}\.|\b0{4}\b')

# 글머리·장식 문자. 견본의 이 부분은 그대로 보존한다.
ORNAMENT_CHARS = set('ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ□■○●◦-‐–—※❖◆*·∙>')
ROMAN = ['Ⅰ', 'Ⅱ', 'Ⅲ', 'Ⅳ', 'Ⅴ', 'Ⅵ', 'Ⅶ', 'Ⅷ', 'Ⅸ', 'Ⅹ']

BODY_CLASSES = [
    ('section', re.compile(r'^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]\s*\.')),
    ('subsection', re.compile(r'^[□■]')),
    ('bullet', re.compile(r'^[○●◦]')),
    ('subbullet', re.compile(r'^[-‐–—]\s')),
    ('note', re.compile(r'^※')),
]
WON_KINDS = tuple(name for name, _ in BODY_CLASSES)
BODY_KINDS = WON_KINDS + ('item', 'blank')

# 공문(기안문) 항목 체계: 1. 가. 1) 가) (1) (가)
KO_SEQ = '가나다라마바사아자차카타파하'
_KO = '[' + KO_SEQ + ']'
ITEM_RE = re.compile(r'^\s*(?:\d+\.|%s\.|\d+\)|%s\)|\(\d+\)|\(%s\))(?:\s|$)' % (_KO, _KO, _KO))
END_MARK = '끝.'

# 원내 테마 (원내업무용 양식에서 실측). 표 모양의 단일 출처.
THEME_NAVY = '#0B2F6A'
THEME_CORAL = '#F47A6F'
# 표: 참고 문서(사내 업무 문서)의 표 모양. 머리 행·첫 열 음영, 검정 0.12mm,
# 세로선 실선·행 사이 가로선 점선, 좌우 바깥선 없음.
THEME_HEAD_FILL = '#F2F2F2'
THEME_LINE = '#000000'
LINE_WIDTH = '0.12 mm'
CELL_PT = 11  # 표 글자 크기(pt)
HC = '{http://www.hancom.co.kr/hwpml/2011/core}'


class FormError(Exception):
    """양식을 신뢰할 수 없을 때 던진다. 조용한 폴백 대신 즉시 멈추기 위함."""


# ══════════════════════════════════════════════════════════════
# 양식 읽기
# ══════════════════════════════════════════════════════════════

def block_text(p):
    return ''.join(t.text or '' for t in p.iter(HP_T))


def classify(p):
    """최상위 hp:p 하나를 분류. 표를 품은 블록은 'slot', 빈 블록은 'blank'."""
    if p.find('.//' + HP_TBL) is not None:
        return 'slot'
    text = block_text(p).strip()
    if not text:
        return 'blank'
    for name, pattern in BODY_CLASSES:
        if pattern.match(text):
            return name
    if ITEM_RE.match(text):
        return 'item'
    return 'other'


class Form:
    def __init__(self, path):
        self.path = path
        with zipfile.ZipFile(path) as z:
            self.entries = {n: z.read(n) for n in z.namelist()}
            self.order = list(z.namelist())
        if SECTION_ENTRY not in self.entries:
            raise FormError('%s 안에 %s가 없습니다.' % (path, SECTION_ENTRY))
        self.section = etree.fromstring(self.entries[SECTION_ENTRY])
        self.header = etree.fromstring(self.entries[HEADER_ENTRY])
        self.blocks = [c for c in self.section if c.tag == HP_P]
        self.kinds = [classify(p) for p in self.blocks]
        self._next_id = self._max_para_id() + 1
        self._next_obj = self._max_obj_id() + 1
        self.cache = {}           # 만든 스타일 재사용용
        self.header_dirty = False  # header.xml을 고쳤는지

    def _max_para_id(self):
        best = 0
        for p in self.section.iter(HP_P):
            try:
                best = max(best, int(p.get('id') or 0))
            except ValueError:
                pass
        return best

    def _max_obj_id(self):
        best = 0
        for e in self.section.iter(HP_TBL, HP + 'pic'):
            try:
                best = max(best, int(e.get('id') or 0))
            except ValueError:
                pass
        return best

    def new_obj_id(self):
        self._next_obj += 1
        return str(self._next_obj)

    def new_id(self):
        self._next_id += 1
        return str(self._next_id)

    # ── 견본 ────────────────────────────────────────────────
    @property
    def mode(self):
        """'won'(Ⅰ./□/○ 체계) 또는 'gongmun'(1. 가. 1) 항목 체계)."""
        if any(k in WON_KINDS for k in self.kinds):
            return 'won'
        if 'item' in self.kinds:
            return 'gongmun'
        raise FormError(
            '본문 견본을 찾지 못했습니다. 양식에 Ⅰ./□/○/-/※ 로 시작하는 '
            '견본 문단이나 1. 가. 1) 항목 견본이 최소 하나는 있어야 합니다.')

    def end_mark_index(self):
        """공문 양식의 '끝.' 문단 위치(없으면 None)."""
        for i, p in enumerate(self.blocks):
            if self.kinds[i] != 'slot' and block_text(p).strip() == END_MARK:
                return i
        return None

    def body_span(self):
        """본문 견본이 들어 있는 최상위 블록 구간 (시작, 끝) inclusive."""
        if self.mode == 'won':
            idxs = [i for i, k in enumerate(self.kinds) if k in WON_KINDS]
            return min(idxs), max(idxs)
        start = min(i for i, k in enumerate(self.kinds) if k == 'item')
        mark = self.end_mark_index()
        if mark is not None and mark > start:
            return start, mark - 1
        end = start
        while end + 1 < len(self.kinds) and self.kinds[end + 1] in ('item', 'blank'):
            end += 1
        return start, end

    def prototypes(self):
        """계층 이름 -> 견본 hp:p (양식 원본 요소, 복제해서 쓸 것)."""
        start, end = self.body_span()
        found = {}
        for i in range(start, end + 1):
            kind = self.kinds[i]
            if kind not in BODY_KINDS:
                continue  # 'slot'(표 블록)·'other'는 본문 견본이 아니다
            found.setdefault(kind, self.blocks[i])
        if 'blank' not in found:
            for i, k in enumerate(self.kinds):
                if k == 'blank':
                    found['blank'] = self.blocks[i]
                    break
        return found

    def needed_kinds(self):
        if self.mode == 'won':
            return WON_KINDS + ('blank',)
        return ('item', 'blank')

    # ── 슬롯 ────────────────────────────────────────────────
    def slots(self):
        """자리표시자 목록. id는 '블록index:블록내 hp:t 순번'."""
        start, end = self.body_span()
        out = []
        for bi, p in enumerate(self.blocks):
            if start <= bi <= end:
                continue  # 본문 견본 구간은 통째로 교체되므로 슬롯이 아니다
            for ti, t in enumerate(p.iter(HP_T)):
                text = t.text or ''
                if FONT_LABEL_RE.search(text):
                    kind = 'label'
                elif NUM_PLACEHOLDER_RE.search(text):
                    kind = 'placeholder'
                else:
                    continue
                out.append({
                    'id': '%d:%d' % (bi, ti),
                    'kind': kind,
                    'current': text,
                    'block_text': block_text(p).strip()[:80],
                })
        return out


# ══════════════════════════════════════════════════════════════
# 문단 채우기
# ══════════════════════════════════════════════════════════════

def leading_ornament(text):
    """문자열 앞쪽의 공백·글머리 구간을 잘라 낸다."""
    i = 0
    while i < len(text) and (text[i].isspace() or text[i] in ORNAMENT_CHARS
                             or (text[i] == '.' and i > 0)):
        i += 1
    return text[:i]


def is_ornament_only(text):
    return leading_ornament(text) == text and text != ''


def find_paren_group(ts, start):
    """ts[start:] 에서 '(' , 라벨, ')' 3연속 run을 찾아 인덱스를 돌려준다."""
    for i in range(start, len(ts) - 2):
        if (ts[i].text or '').strip() == '(' and (ts[i + 2].text or '').strip() == ')':
            return i
    return None


def fill_paragraph(proto, text, new_id, label=None):
    """견본 문단을 복제해 텍스트만 갈아끼운다.

    - 앞쪽 글머리·공백 run은 그대로 보존한다.
    - 견본이 '(' 라벨 ')' 3연속 run을 갖고 있으면 괄호 라벨 자리로 쓴다.
      (원내 양식의 ○ 견본이 이 구조라, 괄호 라벨이 자동으로 굵게 나온다.)
    - 나머지 잔여 run은 비운다. 글꼴 라벨이 남지 않게 하는 핵심이다.
    """
    p = deepcopy(proto)
    p.set('id', new_id)
    remove_own_lineseg(p)
    for lsa in list(p.iter(HP_LSA_TAG)):
        parent = lsa.getparent()
        if parent is not None:
            parent.remove(lsa)

    ts = list(p.iter(HP_T))
    if not ts:
        return p

    # 앞쪽 글머리 run 보존
    body_at = 0
    while body_at < len(ts) - 1 and is_ornament_only(ts[body_at].text or ''):
        body_at += 1

    paren = find_paren_group(ts, body_at)
    if paren is not None:
        if label:
            ts[paren].text = '('
            ts[paren + 1].text = label
            ts[paren + 2].text = ')'
            body_at = paren + 3
        else:
            for k in range(paren, paren + 3):
                ts[k].text = ''
            body_at = paren + 3
        # 라벨과 본문 사이 공백 run은 보존
        while body_at < len(ts) - 1 and (ts[body_at].text or '').strip() == '':
            body_at += 1

    target = ts[body_at] if body_at < len(ts) else ts[-1]
    prefix = leading_ornament(target.text or '')
    target.text = prefix + text
    for t in ts[body_at + 1:]:
        t.text = ''
    return p


def split_paren_label(text):
    """'(대상) 24개' -> ('대상', '24개'). 괄호로 시작하지 않으면 (None, 원문)."""
    m = re.match(r'^\s*\(([^()]{1,40})\)\s*(.*)$', text, re.S)
    if m:
        return m.group(1), m.group(2)
    return None, text


def make_section(proto, text, roman_index, new_id):
    """대섹션. 견본의 'Ⅰ.' run을 순번에 맞춰 갱신한다."""
    m = re.match(r'^\s*([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ])\s*\.\s*(.*)$', text, re.S)
    if m:
        numeral, title = m.group(1), m.group(2)
    else:
        numeral = ROMAN[roman_index] if roman_index < len(ROMAN) else str(roman_index + 1)
        title = text
    p = fill_paragraph(proto, title, new_id)
    ts = list(p.iter(HP_T))
    if ts:
        ts[0].text = re.sub(r'[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]', numeral, ts[0].text or numeral + '.', count=1)
    return p


# ══════════════════════════════════════════════════════════════
# 공문(기안문) 항목, 칸 이름 슬롯, 표지 제거, 빈 쪽 방지
# ══════════════════════════════════════════════════════════════

def item_marker(level, number):
    """항목 부호: 1. 가. 1) 가) (1) (가)"""
    if not 1 <= level <= 6:
        raise FormError('item의 level은 1~6이어야 합니다 (받은 값: %s).' % level)
    if level in (2, 4, 6) and number > len(KO_SEQ):
        raise FormError('가나다 항목이 %d개를 넘었습니다.' % len(KO_SEQ))
    sym = str(number) if level in (1, 3, 5) else KO_SEQ[number - 1]
    return {1: '%s.', 2: '%s.', 3: '%s)', 4: '%s)', 5: '(%s)', 6: '(%s)'}[level] % sym


def strip_field_runs(p):
    """복제본에서 입력란(fieldBegin) 시작 run을 뗀다. 복제될 때마다 늘어나면 안 되므로."""
    for run in list(p.findall(HP_RUN)):
        if run.find('.//' + HP + 'fieldBegin') is not None and not any(
                (t.text or '').strip() for t in run.iter(HP_T)):
            p.remove(run)


def make_item(proto, text, level, number, new_id):
    """공문 항목 문단. 하위 항목은 상위보다 2타(공백 2칸)씩 들여 쓴다."""
    p = deepcopy(proto)
    p.set('id', new_id)
    remove_own_lineseg(p)
    for lsa in list(p.iter(HP_LSA_TAG)):
        lsa.getparent().remove(lsa)
    strip_field_runs(p)
    ts = list(p.iter(HP_T))
    if not ts:
        raise FormError('항목 견본에 글자 run이 없습니다.')
    ts[0].text = '  ' * (level - 1) + item_marker(level, number) + ' ' + text
    for t in ts[1:]:
        t.text = ''
    return p


def is_blank_block(p):
    """글자도 개체(표·그림·쪽 설정)도 없는 빈 문단인가."""
    for run in p.findall(HP_RUN):
        for k in run:
            if k.tag != HP_T or (k.text or '').strip():
                return False
    return True


def strip_trailing_blanks(section):
    """끝에 남은 빈 문단을 지운다. 참고·붙임 블록을 지우고 남은 빈 문단이
    본문이 쪽 끝까지 찬 문서에서 빈 쪽을 만든다."""
    while True:
        blocks = [c for c in section if c.tag == HP_P]
        if len(blocks) > 1 and is_blank_block(blocks[-1]):
            section.remove(blocks[-1])
        else:
            return


def drop_cover(form):
    """표지 블록(문서 맨 앞부터 쪽 나눔이 걸린 블록 앞까지)을 지운다.
    쪽 설정(secPr)은 첫 문단에 있어야 하므로 로고·부서 줄 문단으로 옮긴다."""
    first = form.blocks[0]
    brk = next((i for i, p in enumerate(form.blocks) if i > 0 and p.get('pageBreak') == '1'), None)
    if brk is None:
        raise FormError('"cover": false를 쓸 수 없습니다 — 표지와 본문 사이 쪽 나눔을 찾지 못했습니다.')
    keep = [r for r in first.findall(HP_RUN) if r.find(HP + 'secPr') is not None]
    if not keep:
        raise FormError('첫 문단에 쪽 설정(secPr)이 없습니다.')
    target = form.blocks[brk]
    for n, run in enumerate(keep):
        first.remove(run)
        target.insert(n, run)
    target.set('pageBreak', '0')
    for p in form.blocks[:brk]:
        form.section.remove(p)
    return brk


def cell_text(tc):
    return ''.join(t.text or '' for t in tc.iter(HP_T))


def squash(text):
    return re.sub(r'\s+', '', text)


def form_fields(form):
    """칸 이름(tc name)이나 왼쪽 라벨로 찾는 채움 칸. 키 -> (tc, 블록 번호).

    칸 이름이 있으면 이름이 키다(기안문 양식의 '수신자'·'제목'·'전화번호' 등).
    이름이 없고 왼쪽에 한글 라벨 칸이 있는 2행 이하 표의 칸은 라벨이 키다('참조')."""
    out = {}
    for bi, blk in enumerate(form.blocks):
        for tbl in blk.iter(HP_TBL):
            few_rows = int(tbl.get('rowCnt') or 0) <= 2
            for tr in tbl.findall(HP_TR):
                cells = tr.findall(HP_TC)
                for i, tc in enumerate(cells):
                    if tc.find('.//' + HP_T) is None:
                        continue
                    key = tc.get('name') or ''
                    if not key and few_rows and i == 1:
                        label = squash(cell_text(cells[i - 1]))
                        if re.search('[가-힣]', label) and len(label) <= 6:
                            key = label
                    if key and key not in out:
                        out[key] = (tc, bi)
    return out


def set_cell_text(tc, value):
    ts = list(tc.iter(HP_T))
    ts[0].text = value
    for t in ts[1:]:
        t.text = ''
    remove_own_lineseg_upward(ts[0])


def fill_click_field(form, name, value):
    """클릭 입력란(fieldBegin name=...)에 값을 넣는다. 시작·끝 표시 사이에 글자 run을 둔다."""
    for fb in form.section.iter(HP + 'fieldBegin'):
        if fb.get('name') == name:
            ctrl = fb.getparent()
            t = etree.Element(HP_T)
            t.text = value
            ctrl.addnext(t)
            remove_own_lineseg_upward(t)
            return
    raise FormError('양식에 "%s" 입력란이 없습니다.' % name)


def empty_click_fields(section):
    """내용 없이 남은 클릭 입력란 이름(안내 문구가 그대로 인쇄될 수 있다)."""
    names = []
    for fb in section.iter(HP + 'fieldBegin'):
        prompt = ''.join(fb.itertext())
        if '이곳을' not in prompt:
            continue
        ctrl = fb.getparent()
        run = ctrl.getparent()
        kids = list(run)
        end_i = next((j for j in range(kids.index(ctrl) + 1, len(kids))
                      if kids[j].find(HP + 'fieldEnd') is not None), None)
        if end_i is None:
            continue
        between = kids[kids.index(ctrl) + 1:end_i]
        if not any((k.text or '').strip() for k in between if k.tag == HP_T):
            names.append(fb.get('name') or '(이름 없음)')
    return names


# ══════════════════════════════════════════════════════════════
# 표 — 데이터 표 견본이 없으므로 양식에서 기하·글꼴을 유도하고 원내 테마를 입힌다
#   머리 행·첫 열 #F2F2F2 음영+굵은 가운데 정렬, 검정 0.12mm, 가로선 점선·세로선 실선. 4종 서식 공통.
# ══════════════════════════════════════════════════════════════

def derive_table_style(form):
    """표 스타일을 양식에서 유도한다. 유도 근거는 호출부가 로그로 남긴다."""
    char_height = {}
    for cp in form.header.iter(HH + 'charPr'):
        try:
            char_height[cp.get('id')] = int(cp.get('height') or 0)
        except ValueError:
            pass

    tables = [t for t in form.section.iter(HP_TBL)]
    if not tables:
        raise FormError('양식에 표가 하나도 없어 표 스타일을 유도할 수 없습니다.')

    # 셀 글꼴: 표 셀에서 글자 수 기준으로 가장 많이 쓰인 charPr.
    # "가장 작은 글꼴"로 고르면 표지 표의 자간용 짧은 run에 걸려 엉뚱한 값이 나온다.
    weight = {}
    for tbl in tables:
        for run in tbl.iter(HP_RUN):
            text = ''.join(t.text or '' for t in run.findall(HP_T))
            cid = run.get('charPrIDRef')
            if text.strip() and cid in char_height:
                weight[cid] = weight.get(cid, 0) + len(text.strip())
    if not weight:
        raise FormError('표 안에서 글꼴을 쓰는 run을 찾지 못했습니다.')
    cell_char = max(weight.items(), key=lambda kv: (kv[1], -int(kv[0])))[0]

    # 셀 테두리 바탕: 네 변 SOLID + 채움 없음. 실제 셀에 쓰인 것을 우선한다.
    used_by_cell = {tc.get('borderFillIDRef') for tbl in tables for tc in tbl.iter(HP_TC)}
    solid = []
    for bf in form.header.iter(HH + 'borderFill'):
        edges = []
        for tag in ('leftBorder', 'rightBorder', 'topBorder', 'bottomBorder'):
            e = bf.find(HH + tag)
            edges.append(e.get('type') if e is not None else 'NONE')
        brush = bf.find(HC + 'fillBrush')
        if all(x == 'SOLID' for x in edges) and (brush is None or len(brush) == 0):
            solid.append(bf.get('id'))
    if not solid:
        raise FormError('네 변이 SOLID이고 채움이 없는 borderFill이 없습니다.')
    preferred = [b for b in solid if b in used_by_cell]
    cell_border = sorted(preferred or solid, key=lambda x: int(x))[0]

    # 셀 문단 스타일: 기존 표 셀의 문단 중 가운데 정렬을 우선한다.
    align = {}
    for pp in form.header.iter(HH + 'paraPr'):
        a = pp.find(HH + 'align')
        align[pp.get('id')] = a.get('horizontal') if a is not None else None
    cell_paras = []
    for tbl in tables:
        for tc in tbl.iter(HP_TC):
            for cp in tc.iter(HP_P):
                cell_paras.append(cp.get('paraPrIDRef'))
    centered = [x for x in cell_paras if align.get(x) == 'CENTER']
    cell_para = (centered or cell_paras)[0]

    # 기하 견본: 셀이 가장 많은 표
    proto_tbl = max(tables, key=lambda t: len(list(t.iter(HP_TC))))
    proto_cell = proto_tbl.find('.//' + HP_TC)
    proto_run = proto_tbl.getparent()

    return {
        'cell_char': cell_char,
        'cell_border': cell_border,
        'cell_para': cell_para,
        'proto_tbl': proto_tbl,
        'proto_cell': proto_cell,
        'proto_run_char': proto_run.get('charPrIDRef') if proto_run is not None else None,
    }


def _new_ref_id(container, tag):
    return str(max([int(e.get('id')) for e in container.iter(tag)] or [0]) + 1)


def ensure_borderfill(form, style, top, bottom, left, right, fill):
    """셀 테두리. 같은 모양은 한 번만 만든다. 변마다 'solid'/'dash'/None."""
    key = ('bf', top, bottom, left, right, fill)
    if key in form.cache:
        return form.cache[key]
    container = form.header.find('.//' + HH + 'borderFills')
    base = next(b for b in container if b.get('id') == style['cell_border'])
    bf = deepcopy(base)
    bf.set('id', _new_ref_id(container, HH + 'borderFill'))
    for tag, kind in (('leftBorder', left), ('rightBorder', right),
                      ('topBorder', top), ('bottomBorder', bottom)):
        e = bf.find(HH + tag)
        if kind is None:
            e.set('type', 'NONE')
        else:
            e.set('type', 'DASH' if kind == 'dash' else 'SOLID')
            e.set('width', LINE_WIDTH)
            e.set('color', THEME_LINE)
    for old in bf.findall(HC + 'fillBrush'):
        bf.remove(old)
    if fill:
        brush = etree.SubElement(bf, HC + 'fillBrush')
        win = etree.SubElement(brush, HC + 'winBrush')
        win.set('faceColor', fill)
        win.set('hatchColor', '#000000')
        win.set('alpha', '0')
    container.append(bf)
    container.set('itemCnt', str(len(container)))
    form.header_dirty = True
    form.cache[key] = bf.get('id')
    return bf.get('id')


def _face_id(header, lang, face):
    for grp in header.iter(HH + 'fontface'):
        if (grp.get('lang') or '').upper() == lang:
            for f in grp:
                if f.get('face') == face:
                    return f.get('id')
    return None


def ensure_charpr(form, style, face, bold, color, pt=CELL_PT, spacing=None):
    """표 글자 모양. 글꼴이 양식에 있으면 그 글꼴을, 없으면 양식의 표 글꼴을 쓰고 굵게만 켠다."""
    key = ('cp', face, bold, color, pt, spacing)
    if key in form.cache:
        return form.cache[key]
    container = form.header.find('.//' + HH + 'charProperties')
    base = next(c for c in container if c.get('id') == style['cell_char'])
    cp = deepcopy(base)
    cp.set('id', _new_ref_id(container, HH + 'charPr'))
    cp.set('textColor', color)
    ref = cp.find(HH + 'fontRef')
    ids = {a: _face_id(form.header, a.upper(), face)
           for a in ('hangul', 'latin', 'hanja', 'japanese', 'other', 'symbol', 'user')}
    found = all(ids.values())
    if found:
        for attr, fid in ids.items():
            ref.set(attr, fid)
    if found:
        cp.set('height', str(pt * 100))  # 원내 글꼴을 쓸 때만 크기를 정한다. 아니면 양식 크기 그대로
    if spacing is not None:
        for attr in cp.find(HH + 'spacing').attrib:
            cp.find(HH + 'spacing').set(attr, str(spacing))
    for old in cp.findall(HH + 'bold'):
        cp.remove(old)
    if bold:
        # 굵게 속성 (offset 다음 순서). 참고 문서도 Light 글꼴+굵게로 머리 행을 만든다.
        cp.find(HH + 'offset').addnext(etree.Element(HH + 'bold'))
    container.append(cp)
    container.set('itemCnt', str(len(container)))
    form.header_dirty = True
    form.cache[key] = cp.get('id')
    return cp.get('id')


def ensure_parapr(form, style, horizontal, left=0):
    key = ('pp', horizontal, left)
    if key in form.cache:
        return form.cache[key]
    container = form.header.find('.//' + HH + 'paraProperties')
    base = next(c for c in container if c.get('id') == style['cell_para'])
    pp = deepcopy(base)
    pp.set('id', _new_ref_id(container, HH + 'paraPr'))
    pp.find(HH + 'align').set('horizontal', horizontal)
    for ls in pp.iter(HH + 'lineSpacing'):
        ls.set('value', '120')
    for lm in pp.iter(HC + 'left'):
        lm.set('value', str(left))
    container.append(pp)
    container.set('itemCnt', str(len(container)))
    form.header_dirty = True
    form.cache[key] = pp.get('id')
    return pp.get('id')


def body_width(form):
    """본문 폭(hwpunit): 용지 폭 - 좌우 여백."""
    pp = form.section.find('.//' + HP + 'pagePr')
    if pp is None:
        return 48190
    m = pp.find(HP + 'margin')
    return int(pp.get('width')) - int(m.get('left')) - int(m.get('right'))


def text_width(text, pt=CELL_PT):
    """글자 폭 추정(hwpunit). 한글·기호는 1em, 영문·숫자는 0.55em, 공백은 0.4em."""
    units = 0.0
    for ch in text:
        if ch == ' ':
            units += 0.4
        elif ord(ch) < 128:
            units += 0.55
        else:
            units += 1.0
    return units * pt * 100


CELL_PAD = 283  # 칸 안쪽 좌우 여백
TABLE_NARROW = 5400  # 표를 본문 폭보다 줄이는 폭(hwpunit). 참고 문서 표가 본문보다 좁은 만큼(본문 48190 - 표 42767)
SENTENCE_END = ('함', '임', '음', '됨', '다', '요', '함.', '임.', '음.', '됨.', '다.', '요.')
SENTENCE_LEN = 30  # 이 길이를 넘는 칸은 서술형으로 본다


def auto_align(text):
    """칸 글자 정렬 자동 판정: 짧은 값(단어·숫자·날짜)은 가운데, 서술·개조식 문장은 왼쪽."""
    t = text.strip()
    if len(t) > SENTENCE_LEN or t.endswith(SENTENCE_END):
        return 'left'
    return 'center'



def column_widths(grid, total, ratios=None):
    """열 폭: 칸 글자 길이만큼 먼저 주고 남는 폭을 고르게 나눈다. ratios가 있으면 그 비율을 쓴다."""
    ncols = len(grid[0])
    if ratios:
        if len(ratios) != ncols:
            raise FormError('col_widths의 개수(%d)가 열 수(%d)와 다릅니다.' % (len(ratios), ncols))
        need = [float(x) for x in ratios]
    else:
        need = [max(text_width(row[c]) for row in grid) * 1.1 + 2 * CELL_PAD
                for c in range(ncols)]
    if ratios or sum(need) >= total:
        sizes = [int(total * n / sum(need)) for n in need]
    else:
        # 글자가 들어가는 최소 폭을 먼저 주고, 남는 폭은 열마다 똑같이 나눈다
        extra = (total - sum(need)) / len(need)
        sizes = [int(n + extra) for n in need]
    sizes[-1] += total - sum(sizes)
    return sizes


def make_cell(style, text, row, col, width, height, form, border, char, para, is_head):
    tc = deepcopy(style['proto_cell'])
    tc.set('borderFillIDRef', border)
    tc.set('name', '')
    tc.set('protect', '0')
    tc.set('header', '1' if is_head else '0')
    tc.set('hasMargin', '0')
    addr = tc.find(HP + 'cellAddr')
    if addr is not None:
        addr.set('colAddr', str(col))
        addr.set('rowAddr', str(row))
    span = tc.find(HP + 'cellSpan')
    if span is not None:
        span.set('colSpan', '1')
        span.set('rowSpan', '1')
    sz = tc.find(HP + 'cellSz')
    if sz is not None:
        sz.set('width', str(width))
        sz.set('height', str(height))
    margin = tc.find(HP + 'cellMargin')
    if margin is not None:
        margin.set('left', str(CELL_PAD))
        margin.set('right', str(CELL_PAD))
        margin.set('top', '141')
        margin.set('bottom', '141')

    sublist = tc.find(HP + 'subList')
    if sublist is None:
        raise FormError('표 셀 견본에 subList가 없습니다.')
    sublist.set('vertAlign', 'CENTER')
    for p in list(sublist.findall(HP_P)):
        sublist.remove(p)
    p = etree.SubElement(sublist, HP_P)
    p.set('id', form.new_id())
    p.set('paraPrIDRef', para)
    p.set('styleIDRef', '0')
    p.set('pageBreak', '0')
    p.set('columnBreak', '0')
    p.set('merged', '0')
    run = etree.SubElement(p, HP_RUN)
    run.set('charPrIDRef', char)
    t = etree.SubElement(run, HP_T)
    t.text = text
    return tc


def make_table_block(form, style, headers, rows, para_proto, row_height=2000, col_ratios=None,
                     col_align=None, narrow=None):
    """헤더+행 데이터를 원내 테마 표 블록(hp:p)으로 만든다.

    col_align: 열별 'center'/'left'/'right'/None(자동) 목록. 칸을 {"text":…, "align":…}로 쓰면 칸 단위로 덮어쓴다.
    narrow: 본문 폭에서 줄일 폭(hwpunit, 기본 TABLE_NARROW, 0이면 본문 폭 가득). 표는 쪽 가운데에 놓는다."""
    raw = ([headers] if headers else []) + [list(r) for r in rows]
    if not raw:
        raise FormError('표에 넣을 내용이 없습니다.')
    ncols = max(len(r) for r in raw)
    cell_align = [[None] * ncols for _ in raw]
    grid = []
    for r_i, r in enumerate(raw):
        row = []
        for c_i in range(ncols):
            c = r[c_i] if c_i < len(r) else ''
            if isinstance(c, dict):
                cell_align[r_i][c_i] = c.get('align')
                c = c.get('text', '')
            row.append(str(c))
        grid.append(row)
    has_head = bool(headers)
    if col_align and len(col_align) != ncols:
        raise FormError('align의 개수(%d)가 열 수(%d)와 다릅니다.' % (len(col_align), ncols))

    narrow = TABLE_NARROW if narrow is None else int(narrow)
    total = body_width(form) - narrow
    widths = column_widths(grid, total, col_ratios)

    bold_char = ensure_charpr(form, style, 'KoPub돋움체 Light', True, '#000000')
    body_char = ensure_charpr(form, style, 'KoPub돋움체 Light', False, '#000000')
    paras = {h: ensure_parapr(form, style, h.upper()) for h in ('center', 'left', 'right')}

    tbl = deepcopy(style['proto_tbl'])
    for tr in list(tbl.findall(HP_TR)):
        tbl.remove(tr)
    tbl.set('id', form.new_obj_id())
    tbl.set('rowCnt', str(len(grid)))
    tbl.set('colCnt', str(ncols))
    tbl.set('pageBreak', 'CELL')
    tbl.set('repeatHeader', '1' if has_head else '0')
    sz = tbl.find(HP + 'sz')
    if sz is not None:
        sz.set('width', str(total))
        sz.set('height', str(row_height * len(grid)))
    outm = tbl.find(HP + 'outMargin')
    if outm is not None:
        outm.set('left', '0')
        outm.set('right', '0')
        outm.set('top', '141')
        outm.set('bottom', '141')
    inm = tbl.find(HP + 'inMargin')
    if inm is not None:
        inm.set('left', str(CELL_PAD))
        inm.set('right', str(CELL_PAD))
        inm.set('top', '141')
        inm.set('bottom', '141')

    last_r = len(grid) - 1
    for r_i, row in enumerate(grid):
        is_head = has_head and r_i == 0
        tr = etree.SubElement(tbl, HP_TR)
        for c_i, cell in enumerate(row):
            shaded = is_head or (c_i == 0 and ncols > 1)  # 머리 행·첫 열
            border = ensure_borderfill(
                form, style,
                top='solid' if r_i == 0 or (has_head and r_i == 1) else 'dash',
                bottom='solid' if (r_i == last_r or is_head) else 'dash',
                left=None if c_i == 0 else 'solid',
                right=None if c_i == ncols - 1 else 'solid',
                fill=THEME_HEAD_FILL if shaded else None)
            if shaded:
                align = 'center'
            else:
                align = cell_align[r_i][c_i] or (col_align[c_i] if col_align else None)                     or auto_align(cell)
            if align not in paras:
                raise FormError('정렬은 center/left/right 중 하나여야 합니다: %s' % align)
            tr.append(make_cell(style, cell, r_i, c_i, widths[c_i], row_height, form, border,
                                bold_char if shaded else body_char, paras[align], is_head))
    tbl.set('borderFillIDRef', ensure_borderfill(form, style, None, None, None, None, None))

    for lsa in list(tbl.iter(HP_LSA_TAG)):
        parent = lsa.getparent()
        if parent is not None:
            parent.remove(lsa)

    p = deepcopy(para_proto)
    p.set('id', form.new_id())
    for child in list(p):
        p.remove(child)
    p.set('paraPrIDRef', ensure_parapr(form, style, 'CENTER'))
    p.set('pageBreak', '0')
    run = etree.SubElement(p, HP_RUN)
    if style['proto_run_char']:
        run.set('charPrIDRef', style['proto_run_char'])
    run.append(tbl)
    etree.SubElement(run, HP_T).text = ''
    return p


# ══════════════════════════════════════════════════════════════
# 배지 — 문장·표 칸 안의 [[개정]] 을 둥근 작은 상자(글자처럼 취급하는 사각형 개체)로 바꾼다
#   참고 문서의 '개정'·'신설'·'준용' 배지와 같은 방식: hp:rect(ratio 20) + drawText, 흰 굵은 9pt 글자.
# ══════════════════════════════════════════════════════════════

BADGE_RE = re.compile(r'\[\[\s*([^\[\]:]{1,6}?)\s*(?::\s*([^\[\]]{1,6}?)\s*)?\]\]')
BADGE_COLORS = {            # 색 이름 -> (바탕, 글자)
    '강조': (THEME_CORAL, '#FFFFFF'),
    '신설': (THEME_NAVY, '#FFFFFF'),
    '위임': ('#7FA6D9', '#FFFFFF'),
    '유지': ('#D9D9D9', '#000000'),
}
BADGE_DEFAULT = {'개정': '강조', '변경': '강조', '강조': '강조', '신규': '신설', '신설': '신설',
                 '위임': '위임', '준용': '유지', '유지': '유지'}
BADGE_PT = 9

BADGE_XML = (
    '<hp:rect xmlns:hp="%(hp)s" xmlns:hc="%(hc)s" id="%(id)s" zOrder="%(z)s" '
    'numberingType="PICTURE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" '
    'dropcapstyle="None" href="" groupLevel="0" instid="%(id)s" ratio="20">'
    '<hp:offset x="0" y="0"/><hp:orgSz width="%(w)d" height="%(h)d"/>'
    '<hp:curSz width="%(w)d" height="%(h)d"/><hp:flip horizontal="0" vertical="0"/>'
    '<hp:rotationInfo angle="0" centerX="%(cx)d" centerY="%(cy)d" rotateimage="1"/>'
    '<hp:renderingInfo><hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
    '<hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
    '<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
    '<hp:lineShape color="#FFFFFF" width="33" style="SOLID" endCap="ROUND" headStyle="NORMAL" '
    'tailStyle="NORMAL" headfill="1" tailfill="1" headSz="SMALL_SMALL" tailSz="SMALL_SMALL" '
    'outlineStyle="NORMAL" alpha="0"/>'
    '<hc:fillBrush><hc:winBrush faceColor="%(fill)s" hatchColor="#000000" alpha="0"/></hc:fillBrush>'
    '<hp:shadow type="NONE" color="#B2B2B2" offsetX="0" offsetY="0" alpha="0"/>'
    '<hp:drawText lastWidth="%(w)d" name="" editable="0">'
    '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" '
    'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
    '<hp:p id="%(pid)s" paraPrIDRef="%(para)s" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
    '<hp:run charPrIDRef="%(char)s"><hp:t></hp:t></hp:run></hp:p></hp:subList>'
    '<hp:textMargin left="283" right="283" top="141" bottom="141"/></hp:drawText>'
    '<hc:pt0 x="0" y="0"/><hc:pt1 x="%(w)d" y="0"/><hc:pt2 x="%(w)d" y="%(h)d"/><hc:pt3 x="0" y="%(h)d"/>'
    '<hp:sz width="%(w)d" widthRelTo="ABSOLUTE" height="%(h)d" heightRelTo="ABSOLUTE" protect="0"/>'
    '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="0" allowOverlap="1" holdAnchorAndSO="0" '
    'vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
    '<hp:outMargin left="0" right="0" top="0" bottom="0"/></hp:rect>')


def make_badge(form, style, label, color_name):
    fill, text_color = BADGE_COLORS[color_name]
    char = ensure_charpr(form, style, 'KoPub돋움체 Light', True, text_color, BADGE_PT, spacing=20)
    para = ensure_parapr(form, style, 'CENTER')
    width = int(len(label) * BADGE_PT * 100 * 1.2) + 600
    height = 1466
    obj = form.new_obj_id()
    rect = etree.fromstring(BADGE_XML % {
        'hp': HP_NS, 'hc': HC[1:-1], 'id': obj, 'z': obj[-4:], 'w': width, 'h': height,
        'cx': width // 2, 'cy': height // 2, 'fill': fill, 'pid': form.new_id(),
        'para': para, 'char': char})
    rect.find('.//' + HP_T).text = label
    return rect


def expand_badges(form):
    """[[라벨]] / [[라벨:색]]을 배지로 바꾼다. 색 이름: 강조(산호)·신설(남색)·위임(하늘)·유지(회색).
    색을 안 쓰면 라벨로 정한다(개정·변경=강조, 신규·신설=신설, 위임=위임, 준용·유지=유지)."""
    hits = [t for t in form.section.iter(HP_T) if t.text and BADGE_RE.search(t.text)]
    if not hits:
        return 0
    if form.mode == 'gongmun':
        raise FormError('배지([[…]])는 보고서 서식에서만 씁니다. 기안문에서는 쓰지 마세요.')
    style = derive_table_style(form)
    count = 0
    for t in hits:
        run = t.getparent()
        pos = run.index(t)
        text, last, parts = t.text, 0, []
        for m in BADGE_RE.finditer(text):
            color = m.group(2) or BADGE_DEFAULT.get(m.group(1), '강조')
            if color not in BADGE_COLORS:
                raise FormError('배지 색 "%s"을 모릅니다 (강조·신설·위임·유지).' % color)
            parts.append(text[last:m.start()])
            parts.append(make_badge(form, style, m.group(1), color))
            last = m.end()
            count += 1
        parts.append(text[last:])
        run.remove(t)
        for part in parts:
            if isinstance(part, str):
                el = etree.Element(HP_T)
                el.text = part
            else:
                el = part
            run.insert(pos, el)
            pos += 1
        remove_own_lineseg_upward(run[0])
    return count


# ══════════════════════════════════════════════════════════════
# 출고 게이트
# ══════════════════════════════════════════════════════════════

def apply_slot(current, value, kind):
    """슬롯 텍스트를 갱신한다.

    글꼴 라벨 슬롯은 라벨 부분만 갈아끼운다. '대상: KoPub돋움체 Bold 21pt'의
    '대상: '이나 '❖ ' 같은 고정 문구를 지우지 않기 위해서다.
    값이 비면 라벨만 지우고, 그 결과 남는 빈 괄호는 정리한다.
    """
    if kind != 'label':
        return value
    out = FONT_LABEL_RE.sub(value, current, count=1)
    out = FONT_LABEL_RE.sub('', out)
    if not value:
        out = re.sub(r'\(\s*\)', '', out)
        out = re.sub(r'[ \t]{2,}', ' ', out).rstrip()
    return out


def gate(section_root):
    """글꼴 라벨이 남았으면 실패, 숫자 자리표시자·빈 입력란은 경고 목록으로 돌려준다."""
    leftovers, warnings = [], []
    for name in empty_click_fields(section_root):
        warnings.append('채우지 않은 입력란(안내 문구가 인쇄될 수 있음): %s — slots에 "field:%s"로 채우세요'
                        % (name, name))
    for bi, p in enumerate(c for c in section_root if c.tag == HP_P):
        text = block_text(p)
        for hit in FONT_LABEL_RE.findall(text):
            leftovers.append('블록 %d: %r' % (bi, text.strip()[:60]))
            break
        if NUM_PLACEHOLDER_RE.search(text):
            warnings.append('블록 %d: %r' % (bi, text.strip()[:60]))
    return leftovers, warnings


# ══════════════════════════════════════════════════════════════
# 명령
# ══════════════════════════════════════════════════════════════

def cmd_inspect(args):
    form = Form(args.form)
    start, end = form.body_span()
    protos = form.prototypes()
    needed = form.needed_kinds()
    report = {
        'form': args.form,
        'mode': form.mode,
        'top_level_blocks': len(form.blocks),
        'body_span': [start, end],
        'prototypes': sorted(protos.keys()),
        'missing_prototypes': [k for k in needed if k not in protos],
        'blocks': [{'index': i, 'kind': form.kinds[i],
                    'in_body_span': start <= i <= end,
                    'text': block_text(p).strip()[:80]}
                   for i, p in enumerate(form.blocks)],
        'slots': form.slots(),
        'fields': {k: {'block': bi, 'current': cell_text(tc).strip()[:60]}
                   for k, (tc, bi) in form_fields(form).items()},
    }
    try:
        style = derive_table_style(form)
        report['table_style'] = {
            'cell_char': style['cell_char'],
            'cell_border': style['cell_border'],
            'cell_para': style['cell_para'],
            'note': '데이터 표 견본이 없어 양식에서 유도한 값에 원내 테마(머리 음영·남색 바깥선)를 입힙니다.',
        }
    except FormError as e:
        report['table_style'] = {'error': str(e)}

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(text)
        print('슬롯 %d개, 칸 %d개, 견본 %d종 -> %s'
              % (len(report['slots']), len(report['fields']), len(report['prototypes']),
                 args.output))
    else:
        print(text)
    return 0


def save_form(form, path):
    form.entries[SECTION_ENTRY] = etree.tostring(
        form.section, encoding='UTF-8', xml_declaration=True, standalone=True)
    if form.header_dirty:
        form.entries[HEADER_ENTRY] = etree.tostring(
            form.header, encoding='UTF-8', xml_declaration=True, standalone=True)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in form.order:
            z.writestr(name, form.entries[name])


def cmd_fill(args):
    form = Form(args.form)
    with open(args.spec, encoding='utf-8') as f:
        spec = json.load(f)

    protos = form.prototypes()
    start, end = form.body_span()
    mode = form.mode

    # ── 0. 쓰지 않을 블록 표시 (참고·붙임 등) ────────────────
    drop = []
    for bi in spec.get('drop_blocks') or []:
        if not (0 <= bi < len(form.blocks)):
            raise FormError('drop_blocks의 블록 번호 %s가 양식 범위를 벗어납니다.' % bi)
        if start <= bi <= end:
            raise FormError('블록 %d는 본문 견본 구간이라 drop_blocks로 지울 수 없습니다.' % bi)
        drop.append(form.blocks[bi])

    # ── 1. 슬롯 채우기 ──────────────────────────────────────
    #   '블록:순번' → 자리표시자, 'field:이름' → 클릭 입력란, 그 밖 → 칸 이름·라벨
    wanted = dict(spec.get('slots') or {})
    known = {s['id']: s for s in form.slots()}
    fields = form_fields(form)
    label_paras = []
    unknown = []
    for k in wanted:
        if k.startswith('field:') or k in fields:
            continue
        if re.match(r'^\d+:\d+$', k) and k in known:
            continue
        unknown.append(k)
    if unknown:
        raise FormError('양식에 없는 슬롯입니다: %s (inspect로 slots·fields 목록을 확인하세요)'
                        % ', '.join(sorted(unknown)))
    for slot_id, info in known.items():
        if slot_id not in wanted and info['kind'] != 'label':
            continue  # 숫자 자리표시자는 지시가 없으면 건드리지 않는다
        bi, ti = (int(x) for x in slot_id.split(':'))
        if form.blocks[bi] in drop:
            continue  # 곧 지울 블록
        t = list(form.blocks[bi].iter(HP_T))[ti]
        t.text = apply_slot(t.text or '', wanted.get(slot_id) or '', info['kind'])
        remove_own_lineseg_upward(t)
        if info['kind'] == 'label':
            label_paras.append(nearest_p(t))
    for para in label_paras:
        merge_subtitle(para)
    for key, value in wanted.items():
        if key.startswith('field:'):
            fill_click_field(form, key[len('field:'):], value)
        elif key in fields:
            set_cell_text(fields[key][0], value)

    # ── 2. 본문 생성 ────────────────────────────────────────
    body_spec = spec.get('body') or []
    new_blocks = []

    def new_blank():
        b = deepcopy(protos['blank'])
        b.set('id', form.new_id())
        remove_own_lineseg(b)
        return b

    table_style = None
    style_note = None
    roman = 0
    counters = [0] * 7
    last_text_para = None
    for item in body_spec:
        kind = item.get('type')
        last_text_para = None
        if kind == 'table':
            if table_style is None:
                table_style = derive_table_style(form)
                style_note = ('표 견본이 없어 스타일을 유도하고 원내 테마를 입혔습니다 — '
                              'charPr=%s, paraPr=%s'
                              % (table_style['cell_char'], table_style['cell_para']))
            if 'blank' not in protos:
                raise FormError('표를 담을 빈 문단 견본이 없습니다.')
            new_blocks.append(make_table_block(
                form, table_style, item.get('headers'), item.get('rows') or [],
                protos['blank'], item.get('row_height', 2000), item.get('col_widths'),
                item.get('align'), item.get('narrow')))
            continue

        kind_key = 'item' if (kind == 'text' and mode == 'gongmun') else kind
        if kind_key not in protos:
            raise FormError(
                "'%s' 계층의 견본이 양식에 없습니다. 이 계층을 쓰지 않거나, "
                '해당 견본이 있는 양식을 지정하세요. (있는 견본: %s)'
                % (kind, ', '.join(sorted(protos))))

        if kind == 'blank':
            new_blocks.append(new_blank())
            continue

        text = item.get('text', '')
        # 기안문 항목 사이 빈 줄: 두 번째 이후 1수준 항목·'붙임' 줄 앞 (앞이 빈 줄이면 생략)
        if (mode == 'gongmun' and spec.get('item_spacing', True) and new_blocks
                and 'blank' in protos and not is_blank_block(new_blocks[-1])
                and ((kind == 'item' and int(item.get('level', 1)) == 1 and counters[1] >= 1)
                     or (kind == 'text' and text.lstrip().startswith('붙임')))):
            new_blocks.append(new_blank())
        if kind == 'item':
            level = int(item.get('level', 1))
            if not 1 <= level <= 6:
                raise FormError('item의 level은 1~6이어야 합니다 (받은 값: %s).' % level)
            counters[level] += 1
            for deeper in range(level + 1, 7):
                counters[deeper] = 0
            p = make_item(protos['item'], text, level, counters[level], form.new_id())
            last_text_para = p
        elif kind == 'text':
            p = make_item(protos['item'], text, 1, 1, form.new_id())
            list(p.iter(HP_T))[0].text = text  # 부호 없는 일반 줄 (붙임 안내 등)
            last_text_para = p
        elif kind == 'section':
            p = make_section(protos['section'], text, roman, form.new_id())
            roman += 1
        elif kind == 'bullet':
            label, rest = split_paren_label(text)
            p = fill_paragraph(protos['bullet'], rest, form.new_id(), label)
        else:
            p = fill_paragraph(protos[kind], text, form.new_id())
        new_blocks.append(p)

    # ── 3. 본문 견본 구간 교체 ──────────────────────────────
    # 본문 입력란(fieldBegin) 시작 run은 한 번만, 첫 본문 문단 앞에 되살린다(공문 양식).
    if mode == 'gongmun':
        begin_runs = []
        for old in form.blocks[start:end + 1]:
            begin_runs += [r for r in old.findall(HP_RUN)
                           if r.find('.//' + HP + 'fieldBegin') is not None]
        if begin_runs and not new_blocks:
            raise FormError('본문(body)이 비어 있습니다 — 공문 양식은 본문이 한 줄 이상 있어야 합니다.')
        for n, r in enumerate(begin_runs):
            new_blocks[0].insert(n, deepcopy(r))
    # start는 hp:p 기준 인덱스이므로, 삭제 전에 최상위 자식 기준 위치로 환산한다.
    target_index = list(form.section).index(form.blocks[start])
    for old in form.blocks[start:end + 1]:
        form.section.remove(old)
    for offset, blk in enumerate(new_blocks):
        form.section.insert(target_index + offset, blk)

    # 끝 표시: 본문 마지막 글자에서 2타 띄워 '끝.'. 마지막이 표·빈 줄이면 양식의 '끝.' 줄을 둔다.
    if mode == 'gongmun' and spec.get('end_mark', True):
        mark = form.end_mark_index()
        if mark is not None and last_text_para is not None:
            ts = list(last_text_para.iter(HP_T))
            ts[-1].text = (ts[-1].text or '') + '  ' + END_MARK
            drop.append(form.blocks[mark])

    for blk in drop:
        form.section.remove(blk)

    if spec.get('cover') is False:
        drop_cover(form)

    badge_count = expand_badges(form)
    strip_trailing_blanks(form.section)

    # ── 4. 출고 게이트 ──────────────────────────────────────
    leftovers, warnings = gate(form.section)
    if leftovers:
        raise FormError(
            '서식 라벨이 산출물에 남았습니다 — 저장하지 않았습니다.\n  '
            + '\n  '.join(leftovers))

    # ── 5. 저장 ─────────────────────────────────────────────
    save_form(form, args.output)

    if style_note:
        print(style_note)
    if warnings:
        print('경고 — 확인이 필요한 자리가 남아 있습니다(의도한 값인지 확인하세요):')
        for w in warnings:
            print('  ' + w)
    if badge_count:
        print('배지 %d개' % badge_count)
    print('생성: %s (본문 블록 %d개)' % (args.output, len(new_blocks)))
    return 0


def merge_subtitle(para):
    """표 칸 안에서 제목 문단 바로 뒤의 '(…)'만 담긴 라벨 문단(표지의 '(안)')을 제목 끝으로
    붙인다. 값이 비어 글자가 없으면 그 문단을 지운다(괄호도 남지 않음)."""
    if para is None:
        return
    sub = para.getparent()
    if sub is None or sub.tag != HP + 'subList':
        return
    paras = [c for c in sub if c.tag == HP_P]
    i = paras.index(para)
    if i == 0 or not block_text(paras[i - 1]).strip():
        return
    text = block_text(para).strip()
    if text and not re.fullmatch(r'\([^()]*\)', text):
        return
    if text:
        for run in para.findall(HP_RUN):
            paras[i - 1].append(run)
    sub.remove(para)
    remove_own_lineseg(paras[i - 1])


def remove_own_lineseg_upward(t):
    """수정한 hp:t가 속한 최소 단위 문단의 직계 lineseg 캐시만 지운다."""
    cur = t.getparent()
    while cur is not None and cur.tag != HP_P:
        cur = cur.getparent()
    if cur is not None:
        remove_own_lineseg(cur)


def main(argv=None):
    # 한글 Windows 기본 콘솔(cp949)은 '—' 같은 글자를 못 찍어 저장 뒤에 오류로 끝난다.
    # 못 찍는 글자는 '?'로 바꿔 출력이 실행 결과를 깨지 않게 한다.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    ap = argparse.ArgumentParser(description='양식 견본 기반 hwpx 채우기')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p_ins = sub.add_parser('inspect', help='양식의 슬롯·견본 목록을 JSON으로 낸다')
    p_ins.add_argument('--form', required=True)
    p_ins.add_argument('--output')
    p_ins.set_defaults(func=cmd_inspect)

    p_fill = sub.add_parser('fill', help='지시대로 양식을 채운다')
    p_fill.add_argument('--form', required=True)
    p_fill.add_argument('--spec', required=True)
    p_fill.add_argument('--output', required=True)
    p_fill.set_defaults(func=cmd_fill)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except FormError as e:
        print('실패: %s' % e, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
