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
from hwpx_common import HP_NS, HP_P, HP_T, HP_RUN, remove_own_lineseg  # noqa: E402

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
NUM_PLACEHOLDER_RE = re.compile(r'00\s*(?:실|팀|조|과|년|월|일)|제\s*0+\s*조|\b0{2}\.')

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
BODY_KINDS = tuple(name for name, _ in BODY_CLASSES) + ('blank',)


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

    def _max_para_id(self):
        best = 0
        for p in self.section.iter(HP_P):
            try:
                best = max(best, int(p.get('id') or 0))
            except ValueError:
                pass
        return best

    def new_id(self):
        self._next_id += 1
        return str(self._next_id)

    # ── 견본 ────────────────────────────────────────────────
    def body_span(self):
        """본문 견본이 들어 있는 최상위 블록 구간 (시작, 끝) inclusive."""
        idxs = [i for i, k in enumerate(self.kinds)
                if k in ('section', 'subsection', 'bullet', 'subbullet', 'note')]
        if not idxs:
            raise FormError(
                '본문 견본을 찾지 못했습니다. 양식에 Ⅰ./□/○/-/※ 로 시작하는 '
                '견본 문단이 최소 하나는 있어야 합니다.')
        return min(idxs), max(idxs)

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
# 표 — 이 양식에는 데이터 표 견본이 없어 스타일을 유도한다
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

    # 셀 테두리: 네 변 SOLID + 채움 없음. 실제 셀에 쓰인 것을 우선한다.
    used_by_cell = {tc.get('borderFillIDRef') for tbl in tables for tc in tbl.iter(HP_TC)}
    solid = []
    for bf in form.header.iter(HH + 'borderFill'):
        edges = []
        for tag in ('leftBorder', 'rightBorder', 'topBorder', 'bottomBorder'):
            e = bf.find(HH + tag)
            edges.append(e.get('type') if e is not None else 'NONE')
        brush = bf.find(HH + 'fillBrush')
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


def total_width(proto_tbl):
    widths = []
    for tr in proto_tbl.findall(HP_TR):
        row = 0
        for tc in tr.findall(HP_TC):
            sz = tc.find(HP + 'cellSz')
            if sz is not None:
                row += int(sz.get('width') or 0)
        widths.append(row)
    return max(widths) if widths else 42520


def make_cell(style, text, row, col, width, height, form):
    tc = deepcopy(style['proto_cell'])
    tc.set('borderFillIDRef', style['cell_border'])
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

    sublist = tc.find(HP + 'subList')
    if sublist is None:
        raise FormError('표 셀 견본에 subList가 없습니다.')
    for p in list(sublist.findall(HP_P)):
        sublist.remove(p)
    p = etree.SubElement(sublist, HP_P)
    p.set('id', form.new_id())
    p.set('paraPrIDRef', style['cell_para'])
    p.set('styleIDRef', '0')
    p.set('pageBreak', '0')
    p.set('columnBreak', '0')
    p.set('merged', '0')
    run = etree.SubElement(p, HP_RUN)
    run.set('charPrIDRef', style['cell_char'])
    t = etree.SubElement(run, HP_T)
    t.text = text
    return tc


def make_table_block(form, style, headers, rows, blank_proto, row_height=900):
    """헤더+행 데이터를 표 블록(hp:p)으로 만든다."""
    grid = ([headers] if headers else []) + [list(r) for r in rows]
    if not grid:
        raise FormError('표에 넣을 내용이 없습니다.')
    ncols = max(len(r) for r in grid)
    grid = [list(r) + [''] * (ncols - len(r)) for r in grid]

    total = total_width(style['proto_tbl'])
    width = total // ncols

    tbl = deepcopy(style['proto_tbl'])
    for tr in list(tbl.findall(HP_TR)):
        tbl.remove(tr)
    tbl.set('rowCnt', str(len(grid)))
    tbl.set('colCnt', str(ncols))
    tbl.set('borderFillIDRef', style['cell_border'])
    sz = tbl.find(HP + 'sz')
    if sz is not None:
        sz.set('width', str(width * ncols))
        sz.set('height', str(row_height * len(grid)))

    for r_i, row in enumerate(grid):
        tr = etree.SubElement(tbl, HP_TR)
        for c_i, cell in enumerate(row):
            tr.append(make_cell(style, str(cell), r_i, c_i, width, row_height, form))

    for lsa in list(tbl.iter(HP_LSA_TAG)):
        parent = lsa.getparent()
        if parent is not None:
            parent.remove(lsa)

    p = deepcopy(blank_proto)
    p.set('id', form.new_id())
    for child in list(p):
        p.remove(child)
    run = etree.SubElement(p, HP_RUN)
    if style['proto_run_char']:
        run.set('charPrIDRef', style['proto_run_char'])
    run.append(tbl)
    etree.SubElement(run, HP_T).text = ''
    return p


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
    """글꼴 라벨이 남았으면 실패, 숫자 자리표시자는 경고 목록으로 돌려준다."""
    leftovers, warnings = [], []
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
    report = {
        'form': args.form,
        'top_level_blocks': len(form.blocks),
        'body_span': [start, end],
        'prototypes': sorted(protos.keys()),
        'missing_prototypes': [k for k in
                               ('section', 'subsection', 'bullet', 'subbullet', 'note', 'blank')
                               if k not in protos],
        'blocks': [{'index': i, 'kind': form.kinds[i],
                    'in_body_span': start <= i <= end,
                    'text': block_text(p).strip()[:80]}
                   for i, p in enumerate(form.blocks)],
        'slots': form.slots(),
    }
    try:
        style = derive_table_style(form)
        report['table_style'] = {
            'cell_char': style['cell_char'],
            'cell_border': style['cell_border'],
            'cell_para': style['cell_para'],
            'note': '데이터 표 견본이 없어 양식에서 유도한 값입니다.',
        }
    except FormError as e:
        report['table_style'] = {'error': str(e)}

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(text)
        print('슬롯 %d개, 견본 %d종 -> %s'
              % (len(report['slots']), len(report['prototypes']), args.output))
    else:
        print(text)
    return 0


def cmd_fill(args):
    form = Form(args.form)
    with open(args.spec, encoding='utf-8') as f:
        spec = json.load(f)

    protos = form.prototypes()
    start, end = form.body_span()

    # ── 0. 쓰지 않을 블록 표시 (참고·붙임 등) ────────────────
    drop = []
    for bi in spec.get('drop_blocks') or []:
        if not (0 <= bi < len(form.blocks)):
            raise FormError('drop_blocks의 블록 번호 %s가 양식 범위를 벗어납니다.' % bi)
        if start <= bi <= end:
            raise FormError('블록 %d는 본문 견본 구간이라 drop_blocks로 지울 수 없습니다.' % bi)
        drop.append(form.blocks[bi])

    # ── 1. 슬롯 채우기 ──────────────────────────────────────
    wanted = dict(spec.get('slots') or {})
    known = {s['id']: s for s in form.slots()}
    unknown = [k for k in wanted if k not in known]
    if unknown:
        raise FormError('양식에 없는 슬롯 id입니다: %s (inspect로 목록을 확인하세요)'
                        % ', '.join(sorted(unknown)))
    for slot_id, info in known.items():
        if slot_id not in wanted and info['kind'] != 'label':
            continue  # 숫자 자리표시자는 지시가 없으면 건드리지 않는다
        bi, ti = (int(x) for x in slot_id.split(':'))
        if form.blocks[bi] in drop:
            continue  # 곧 지울 블록
        t = list(form.blocks[bi].iter(HP_T))[ti]
        t.text = apply_slot(t.text or '', wanted.get(slot_id, ''), info['kind'])
        remove_own_lineseg_upward(t)

    # ── 2. 본문 생성 ────────────────────────────────────────
    body_spec = spec.get('body') or []
    new_blocks = []
    table_style = None
    style_note = None
    roman = 0
    for item in body_spec:
        kind = item.get('type')
        if kind == 'table':
            if table_style is None:
                table_style = derive_table_style(form)
                style_note = ('표 견본이 없어 스타일을 유도했습니다 — '
                              'borderFill=%s, charPr=%s, paraPr=%s'
                              % (table_style['cell_border'], table_style['cell_char'],
                                 table_style['cell_para']))
            if 'blank' not in protos:
                raise FormError('표를 담을 빈 문단 견본이 없습니다.')
            new_blocks.append(make_table_block(
                form, table_style, item.get('headers'), item.get('rows') or [],
                protos['blank'], item.get('row_height', 900)))
            continue

        if kind not in protos:
            raise FormError(
                "'%s' 계층의 견본이 양식에 없습니다. 이 계층을 쓰지 않거나, "
                '해당 견본이 있는 양식을 지정하세요. (있는 견본: %s)'
                % (kind, ', '.join(sorted(protos))))

        if kind == 'blank':
            p = deepcopy(protos['blank'])
            p.set('id', form.new_id())
            remove_own_lineseg(p)
            new_blocks.append(p)
            continue

        text = item.get('text', '')
        if kind == 'section':
            new_blocks.append(make_section(protos['section'], text, roman, form.new_id()))
            roman += 1
        elif kind == 'bullet':
            label, rest = split_paren_label(text)
            new_blocks.append(fill_paragraph(protos['bullet'], rest, form.new_id(), label))
        else:
            new_blocks.append(fill_paragraph(protos[kind], text, form.new_id()))

    # ── 3. 본문 견본 구간 교체 ──────────────────────────────
    # start는 hp:p 기준 인덱스이므로, 삭제 전에 최상위 자식 기준 위치로 환산한다.
    target_index = list(form.section).index(form.blocks[start])
    for old in form.blocks[start:end + 1]:
        form.section.remove(old)
    for offset, blk in enumerate(new_blocks):
        form.section.insert(target_index + offset, blk)

    for blk in drop:
        form.section.remove(blk)

    # ── 4. 출고 게이트 ──────────────────────────────────────
    leftovers, warnings = gate(form.section)
    if leftovers:
        raise FormError(
            '서식 라벨이 산출물에 남았습니다 — 저장하지 않았습니다.\n  '
            + '\n  '.join(leftovers))

    # ── 5. 저장 ─────────────────────────────────────────────
    form.entries[SECTION_ENTRY] = etree.tostring(
        form.section, encoding='UTF-8', xml_declaration=True, standalone=True)
    with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in form.order:
            z.writestr(name, form.entries[name])

    if style_note:
        print(style_note)
    if warnings:
        print('경고 — 숫자 자리표시자가 남아 있습니다(의도한 값인지 확인하세요):')
        for w in warnings:
            print('  ' + w)
    print('생성: %s (본문 블록 %d개)' % (args.output, len(new_blocks)))
    return 0


def remove_own_lineseg_upward(t):
    """수정한 hp:t가 속한 최소 단위 문단의 직계 lineseg 캐시만 지운다."""
    cur = t.getparent()
    while cur is not None and cur.tag != HP_P:
        cur = cur.getparent()
    if cur is not None:
        remove_own_lineseg(cur)


def main(argv=None):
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
