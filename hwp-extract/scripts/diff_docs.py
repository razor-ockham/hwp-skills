# -*- coding: utf-8 -*-
"""diff_docs.py -- diff two normalized paragraph-list JSONs (from extract_text.py).

The comparison only looks at the normalized {"idx", "text"} paragraph list.
That makes it format-agnostic in principle, but NOT in practice: each source
format is split into paragraphs at a different granularity, so a before/after
pair must come from the SAME format to produce a readable diff.

Measured on one document exported to both formats (identical text):
    .hwpx vs .hwpx   ->   2 change blocks /  21 paragraphs   (correct)
    .hwp  vs .hwpx   ->  43 change blocks / 307 paragraphs   (noise)
The .hwp and .hwpx sides both go through kordoc, but kordoc renders the same
table as a markdown pipe table in one and an HTML table in the other, which
shifts most lines. main() warns when the two inputs disagree on format.

Usage:
    python diff_docs.py --before before.json --after after.json --output diff.json
"""
import argparse
import json
import difflib
import sys


def diff(before_paragraphs, after_paragraphs):
    before_lines = [p["text"] for p in before_paragraphs]
    after_lines = [p["text"] for p in after_paragraphs]

    sm = difflib.SequenceMatcher(None, before_lines, after_lines, autojunk=False)
    changes = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        changes.append({
            "tag": tag,
            "before": [
                {"idx": before_paragraphs[k]["idx"], "text": before_lines[k]}
                for k in range(i1, i2)
            ],
            "after": [
                {"idx": after_paragraphs[k]["idx"], "text": after_lines[k]}
                for k in range(j1, j2)
            ],
        })
    return changes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    with open(args.before, encoding="utf-8") as f:
        before_doc = json.load(f)
    with open(args.after, encoding="utf-8") as f:
        after_doc = json.load(f)
    before, after = before_doc["paragraphs"], after_doc["paragraphs"]

    fmt_b, fmt_a = before_doc.get("source_format"), after_doc.get("source_format")
    if fmt_b and fmt_a and fmt_b != fmt_a:
        print(
            f"WARNING: before={fmt_b} / after={fmt_a} -- 형식이 서로 다릅니다.\n"
            f"         형식마다 단락을 나누는 단위가 달라 이 diff에는 실제 변경이 아닌 "
            f"차이가 대량으로 섞입니다.\n"
            f"         한쪽을 다른 쪽 형식으로 변환(한글에서 다른 이름으로 저장)한 뒤 "
            f"다시 추출·비교하세요.",
            file=sys.stderr,
        )

    changes = diff(before, after)

    result = {
        "before_paragraph_count": len(before),
        "after_paragraph_count": len(after),
        "change_count": len(changes),
        "changes": changes,
        "note": (
            "change_count reflects distinct opcode blocks (replace/insert/delete), "
            "not individual paragraphs. A single conceptual edit (e.g. swapping one "
            "bullet plus its sub-bullets) often shows up as one block."
        ),
    }
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"{len(changes)} change block(s) found -> {args.output}")
    if len(changes) == 0:
        print("WARNING: no differences found -- verify this is really the intended before/after pair.")


if __name__ == "__main__":
    main()
