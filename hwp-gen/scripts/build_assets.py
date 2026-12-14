#!/usr/bin/env python3
"""assets/ 양식을 만든 절차의 기록. 평소에는 실행할 일이 없다.

  python build_assets.py press --won assets/원내업무용.hwpx --output assets/보도자료.hwpx
      원내업무용 양식에서 보도자료 양식을 만든다 (표지 제거, 보도 정보 표, 담당 연락처 표).

  python build_assets.py gian --src 일반기안문.hwpx --output assets/기안문.hwpx
      한글 기본 '일반 기안문' 양식에서 개인 식별 정보(전화 뒷자리·메일 아이디)와 특정 부서 이름(팀·팀장·실장)을 ○로 가린 사본을 만든다.
      '제목' 칸의 셀 보호를 풀고(사람이 만든 뒤 제목을 고칠 수 있게) '발신명의' 칸을 비운다(내부결재는 발신명의 없음).

  python build_assets.py gian-unlock --form assets/기안문.hwpx --output <새 파일>
      이미 만든 기안문 양식에서 '제목' 칸 셀 보호를 풀고 '발신명의' 칸을 비운다(2026-12-02 적용).

양식을 새로 만들 때만 쓴다. 산출물은 항상 새 파일이며 원본은 고치지 않는다.
"""

import argparse
import os
import re
import sys
import zipfile
from copy import deepcopy

from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import form_filler as ff  # noqa: E402
from hwpx_common import HP_P, HP_RUN, HP_T  # noqa: E402

# 기안문에서 가릴 패턴. 직위명·기관 주소·로고는 두므로 목록에 없다.
# (실제 번호·주소를 저장소에 적지 않으려고 값이 아니라 모양으로 찾는다.)
GIAN_MASKS = [
    ('전화 뒷자리', re.compile(r'(\b\d{2,3}-\d{3,4}-)\d{4}\b'), r'\1○○○○'),
    ('메일 아이디', re.compile(r'[\w.+-]+(@[\w-]+(?:\.[\w-]+)+)'), r'○○○\1'),
    ('팀장 직위(부서명)', re.compile(r'^[가-힣]{2,}팀장$'), '○○팀장'),
    ('부서명(팀)', re.compile(r'^[가-힣]{2,}팀$'), '○○팀'),
    ('실장 직위(부서명)', re.compile(r'^[가-힣]{2,}실장$'), '○○실장'),
]

PRESS_INFO_HEAD = ['보도 시점', '담당 부서', '담당자']
PRESS_INFO_ROW = ['’26. 00. 00.(00) 00:00 이후', '00실 00팀', '00팀장']
PRESS_CONTACT_HEAD = ['담당 부서', '담당자', '연락처']
PRESS_CONTACT_ROW = ['00실 00팀', '00팀장', '044-287-0000']


def unlock_title(root):
    """기안문 '제목' 칸의 셀 보호를 푼다. 한글 기본 양식은 이 칸이 보호돼 있어 만든 뒤 사람이 제목을 고칠 수 없었다(2026-12-02 사용자 지적)."""
    cells = [tc for tc in root.iter('{*}tc') if tc.get('name') == '제목']
    if len(cells) != 1:
        raise ff.FormError("'제목' 칸을 하나로 찾지 못했습니다: %d개" % len(cells))
    cells[0].set('protect', '0')


def clear_sender(root):
    """기안문 '발신명의' 칸을 비우고 셀 보호를 푼다(2026-12-02 사용자 지적: '○○팀장'이 가운데 크게 들어감).
    「행정업무의 운영 및 혁신에 관한 규정」 제13조: 내부결재문서는 발신 명의를 표시하지 않고(③),
    밖으로 보내는 문서는 기관장 명의로 한다(①). 그래서 기본은 빈칸, 시행문이면 slots의 '발신명의'로 채운다."""
    cells = [tc for tc in root.iter('{*}tc') if tc.get('name') == '발신명의']
    if len(cells) != 1:
        raise ff.FormError("'발신명의' 칸을 하나로 찾지 못했습니다: %d개" % len(cells))
    cells[0].set('protect', '0')
    for t in cells[0].iter(HP_T):
        t.text = ''


def unlock_gian(form, output):
    """이미 만든 기안문 양식에서 '제목' 칸 보호를 풀고 '발신명의' 칸을 비운다(원본 일반기안문이 없을 때)."""
    with zipfile.ZipFile(form) as z:
        entries = {n: z.read(n) for n in z.namelist()}
        infos = {i.filename: i.compress_type for i in z.infolist()}
        order = z.namelist()
    root = etree.fromstring(entries[ff.SECTION_ENTRY])
    unlock_title(root)
    clear_sender(root)
    entries[ff.SECTION_ENTRY] = etree.tostring(
        root, encoding='UTF-8', xml_declaration=True, standalone=True)
    with zipfile.ZipFile(output, 'w') as z:
        for name in order:
            z.writestr(name, entries[name], compress_type=infos[name])


def build_gian(src, output):
    with zipfile.ZipFile(src) as z:
        entries = {n: z.read(n) for n in z.namelist()}
        order = z.namelist()
    root = etree.fromstring(entries[ff.SECTION_ENTRY])
    done = {name: 0 for name, _, _ in GIAN_MASKS}
    for t in root.iter(HP_T):
        for name, pattern, repl in GIAN_MASKS:
            if t.text and pattern.search(t.text):
                t.text = pattern.sub(repl, t.text)
                done[name] += 1
    missing = [k for k, n in done.items() if n == 0]
    if missing:
        raise ff.FormError('가릴 대상을 못 찾았습니다: %s' % ', '.join(missing))
    unlock_title(root)
    clear_sender(root)
    entries[ff.SECTION_ENTRY] = etree.tostring(
        root, encoding='UTF-8', xml_declaration=True, standalone=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in order:
            z.writestr(name, entries[name])
    print('가림 완료:', ', '.join('%s %d곳' % (k, n) for k, n in done.items()))


def build_press(won, output):
    form = ff.Form(won)
    style = ff.derive_table_style(form)
    protos = form.prototypes()

    # 쪽 설정을 로고·부서 줄로 옮기고 표지를 지운다. 로고 줄이 본문 맨 앞이 된다.
    ff.drop_cover(form)
    blocks = [c for c in form.section if c.tag == HP_P]
    logo_row, title, summary = blocks[0], blocks[1], blocks[2]
    assert ff.block_text(title).startswith('HY헤드라인M'), '제목 블록 위치가 달라졌습니다'
    assert '❖' in ff.block_text(summary), '요약 상자 위치가 달라졌습니다'

    # 로고 줄 오른쪽 칸: 부서·날짜 대신 남색 '보도자료' 표지
    cells = list(logo_row.iter(ff.HP_TC))
    mid, tag = cells[1], cells[2]
    right_w = 8200
    mid_sz, tag_sz = mid.find(ff.HP + 'cellSz'), tag.find(ff.HP + 'cellSz')
    mid_sz.set('width', str(int(mid_sz.get('width')) + int(tag_sz.get('width')) - right_w))
    tag_sz.set('width', str(right_w))
    tag.set('borderFillIDRef',
            ff.ensure_borderfill(form, style, None, None, None, None, ff.THEME_NAVY))
    tag.find(ff.HP + 'subList').set('vertAlign', 'CENTER')
    tp = tag.find('.//' + HP_P)
    tp.set('paraPrIDRef', ff.ensure_parapr(form, style, 'CENTER'))
    tp.find(HP_RUN).set('charPrIDRef',
                        ff.ensure_charpr(form, style, 'KoPub돋움체 Bold', True, '#FFFFFF', 13))
    ts = list(tp.iter(HP_T))
    ts[0].text = '보도자료'
    for t in ts[1:]:
        t.text = ''
    ff.remove_own_lineseg_upward(ts[0])

    # ❖ 요약 상자 자리: 보도 정보 표 (보도 시점·담당 부서·담당자)
    info = ff.make_table_block(form, style, PRESS_INFO_HEAD, [PRESS_INFO_ROW], protos['blank'],
                               col_ratios=[44, 28, 28])
    summary.addprevious(info)
    form.section.remove(summary)

    # 본문 견본 구간 뒤: 빈 줄 + 담당 연락처 표. 참고·붙임·끝 빈 문단은 모두 없앤다.
    start, end = form.body_span()
    last_body = form.blocks[end]
    contact = ff.make_table_block(form, style, PRESS_CONTACT_HEAD, [PRESS_CONTACT_ROW],
                                  protos['blank'], col_ratios=[44, 28, 28])
    gap = deepcopy(protos['blank'])
    gap.set('id', form.new_id())
    ff.remove_own_lineseg(gap)
    last_body.addnext(gap)
    gap.addnext(contact)
    for p in list(contact.itersiblings()):
        form.section.remove(p)

    ff.save_form(form, output)
    print('생성:', output)


def main():
    ap = argparse.ArgumentParser(description='assets 양식 제작 기록')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p1 = sub.add_parser('press')
    p1.add_argument('--won', required=True)
    p1.add_argument('--output', required=True)
    p2 = sub.add_parser('gian')
    p2.add_argument('--src', required=True)
    p2.add_argument('--output', required=True)
    p3 = sub.add_parser('gian-unlock')
    p3.add_argument('--form', required=True)
    p3.add_argument('--output', required=True)
    args = ap.parse_args()
    try:
        if args.cmd == 'press':
            build_press(args.won, args.output)
        elif args.cmd == 'gian-unlock':
            unlock_gian(args.form, args.output)
        else:
            build_gian(args.src, args.output)
    except ff.FormError as e:
        print('실패: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
