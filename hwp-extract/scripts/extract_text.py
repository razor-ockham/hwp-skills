# -*- coding: utf-8 -*-
"""extract_text.py -- format-dispatching text extractor for hwp/hwpx/pdf.

Normalizes any of hwp/hwpx/pdf into a common representation: an ordered list
of paragraph dicts [{"idx": int, "text": str}, ...], so that diff_docs.py
(or any downstream diff) can compare two documents regardless of which
format each one happens to be in -- including the case where the "before"
and "after" versions of a document are in different formats.

hwp and hwpx both go through the kordoc CLI (no HWP install needed, faster,
no HTML-entity corruption, and -- crucially -- one paragraph granularity for
both formats so a mixed-format diff stays meaningful). If kordoc is missing
the extractor falls back per format: 한글(HWP) COM for .hwp, stdlib zip+XML
for .hwpx. A fallback on one side only is reported on stderr, because mixing
engines across a before/after pair invalidates the diff.

Usage:
    python extract_text.py --input <file.hwp|.hwpx|.pdf> --output <out.json>
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import shutil
import zipfile
import xml.etree.ElementTree as ET

NS_P = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _find_kordoc(input_path=None):
    """Locate the kordoc executable: KORDOC_BIN, then PATH, then node_modules/.bin.

    Some sandboxed environments (e.g. Claude Cowork) install kordoc as a local
    (non-global) npm package without ever adding it to PATH -- and PATH edits
    there don't persist across command invocations anyway, so relying on PATH
    alone fails. Failing to find kordoc silently downgrades the whole extraction
    to a different engine with different paragraph granularity, so the search is
    deliberately broad:

      1. KORDOC_BIN, if set -- an explicit override that wins over everything
         (raises if it points at a missing file rather than quietly moving on).
      2. PATH.
      3. node_modules/.bin/kordoc(.cmd/.ps1), walking up to 6 levels from the
         input file's directory, then the cwd, then this script's directory.
         The input file's directory is checked first because the caller may run
         from anywhere (an output folder, a temp dir) while the document -- and
         the npm install beside it -- lives in the connected project folder.

    When BOTH the input file and the cwd are outside the npm install folder,
    step 3 cannot reach it; KORDOC_BIN is the only way in.
    """
    env_override = os.environ.get("KORDOC_BIN")
    if env_override:
        if not os.path.isfile(env_override):
            raise FileNotFoundError(
                f"KORDOC_BIN points at a missing file: {env_override}")
        return env_override

    found = shutil.which("kordoc")
    if found:
        return found

    candidate_names = ["kordoc", "kordoc.cmd", "kordoc.ps1"]
    start_dirs = []
    if input_path:
        start_dirs.append(os.path.dirname(os.path.abspath(input_path)))
    start_dirs.append(os.getcwd())
    start_dirs.append(os.path.dirname(os.path.abspath(__file__)))

    seen = set()
    for start in start_dirs:
        if start in seen:
            continue
        seen.add(start)
        d = start
        for _ in range(6):
            bin_dir = os.path.join(d, "node_modules", ".bin")
            for name in candidate_names:
                candidate = os.path.join(bin_dir, name)
                if os.path.isfile(candidate):
                    return candidate
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    return None


def extract_kordoc(path):
    """.hwp/.hwpx via the kordoc CLI -- the primary path for both formats.

    Used for hwp AND hwpx on purpose: diff_docs.py compares two documents that
    may be in different formats, so both sides must be split at the same
    granularity. kordoc keeps a table row on one line; the XML fallback splits
    every cell onto its own line. Mixing the two engines makes the diff
    meaningless (see diff_docs.py's docstring for a measured example).

    Raises FileNotFoundError if kordoc isn't on PATH or nearby node_modules/.bin
    so callers can fall back.
    """
    kordoc_exe = _find_kordoc(path)
    if not kordoc_exe:
        raise FileNotFoundError(
            "kordoc executable not found on PATH or in nearby node_modules/.bin "
            "(set KORDOC_BIN to override)"
        )

    tmpdir = tempfile.mkdtemp(prefix="kordoc_extract_")
    try:
        md_path = os.path.join(tmpdir, "out.md")
        proc = subprocess.run(
            [kordoc_exe, os.path.abspath(path), "-o", md_path, "--silent"],
            capture_output=True, text=True, encoding="utf-8",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"kordoc 실행 실패 (exit {proc.returncode}): {proc.stderr}")

        with open(md_path, "r", encoding="utf-8") as f:
            md_text = f.read()

        paragraphs = []
        idx = 0
        for line in md_text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            line = line.strip()
            if line:
                paragraphs.append({"idx": idx, "text": line})
                idx += 1

        if not paragraphs:
            raise RuntimeError(f"kordoc 추출 결과가 0단락: {path}")
        return paragraphs
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def extract_hwp_com(path):
    """Old-binary .hwp via 한글(HWP) COM automation. Windows + HWP installed only."""
    import win32com.client
    import pythoncom

    path = os.path.abspath(path)
    pythoncom.CoInitialize()
    hwp = win32com.client.Dispatch("HWPFrame.HwpObject")
    try:
        try:
            hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModule")
        except Exception:
            pass
        try:
            hwp.SetMessageBoxMode(0x00020000)  # auto-dismiss popups
        except Exception:
            pass
        hwp.Open(path, "HWP", "forceopen:true")
        text = hwp.GetTextFile("TEXT", "") or ""
    finally:
        try:
            hwp.Clear(1)
        except Exception:
            pass
        try:
            hwp.Quit()
        except Exception:
            pass
        pythoncom.CoUninitialize()

    text = html.unescape(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = []
    for i, line in enumerate(text.split("\n")):
        line = line.strip()
        if line:
            paragraphs.append({"idx": i, "text": line})

    if not paragraphs:
        raise RuntimeError(
            f"한컴 COM 추출 결과가 0단락 -- 파일 경로·한컴 설치·문서 열림 여부를 확인하세요: {path}"
        )
    return paragraphs


def _kordoc_pinned():
    """True when the operator pinned a specific kordoc via KORDOC_BIN.

    Pinning is an explicit "use this engine" instruction, so falling back to a
    different engine behind the operator's back would contradict it -- and the
    fallback changes paragraph granularity, which silently invalidates diffs.
    """
    return bool(os.environ.get("KORDOC_BIN"))


def extract_hwp(path):
    """.hwp dispatcher: kordoc first, 한글 COM if kordoc is unavailable."""
    try:
        return extract_kordoc(path)
    except Exception as e:
        if _kordoc_pinned():
            raise
        print(f"WARN: kordoc 추출 실패({e}) -- 한컴 COM 방식으로 전환합니다.", file=sys.stderr)
        return extract_hwp_com(path)


def extract_hwpx(path):
    """.hwpx dispatcher: kordoc first, stdlib zip+XML if kordoc is unavailable.

    See extract_kordoc for why hwpx goes through kordoc too. When this falls
    back, a hwpx-vs-hwp comparison mixes granularities -- the warning tells the
    operator to extract both sides with the same engine.
    """
    try:
        return extract_kordoc(path)
    except Exception as e:
        if _kordoc_pinned():
            raise
        print(f"WARN: kordoc 추출 실패({e}) -- zip+XML 방식으로 전환합니다. "
              f"다른 형식 문서와 비교할 예정이면 양쪽을 같은 방식으로 추출하세요.",
              file=sys.stderr)
        return extract_hwpx_xml(path)


def extract_hwpx_xml(path):
    """hwpx (zip+XML) -- stdlib only, no HWP program and no Node needed."""
    tmpdir = tempfile.mkdtemp(prefix="hwpx_extract_")
    try:
        with zipfile.ZipFile(path, "r") as z:
            z.extractall(tmpdir)

        contents_dir = os.path.join(tmpdir, "Contents")
        section_files = sorted(
            f for f in os.listdir(contents_dir)
            if f.startswith("section") and f.endswith(".xml")
        )

        paragraphs = []
        para_idx = 0
        for sec_file in section_files:
            tree = ET.parse(os.path.join(contents_dir, sec_file))
            root = tree.getroot()
            for p in root.iter(NS_P + "p"):
                texts = [t.text for t in p.iter(NS_P + "t") if t.text]
                line = "".join(texts).strip()
                if line:
                    paragraphs.append({"idx": para_idx, "text": line})
                para_idx += 1
        return paragraphs
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def extract_pdf(path):
    """pdf via pdfplumber. (Claude sessions can alternatively use the built-in
    PDF reader on the Read tool and skip this function entirely -- prefer that
    when running interactively, since it handles layout/columns better than
    pdfplumber's raw text extraction.)
    """
    try:
        import pdfplumber
    except ImportError:
        print("ERROR: pdfplumber not installed. Run: pip install pdfplumber", file=sys.stderr)
        sys.exit(1)

    paragraphs = []
    idx = 0
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.split("\n"):
                line = line.strip()
                if line:
                    paragraphs.append({"idx": idx, "text": line})
                    idx += 1
    return paragraphs


def extract(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".hwp":
        return extract_hwp(path)
    if ext == ".hwpx":
        return extract_hwpx(path)
    if ext == ".pdf":
        return extract_pdf(path)
    raise ValueError(f"unsupported extension: {ext} (expected .hwp/.hwpx/.pdf)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    paragraphs = extract(args.input)
    result = {
        "source_file": os.path.basename(args.input),
        "source_format": os.path.splitext(args.input)[1].lower().lstrip("."),
        "paragraph_count": len(paragraphs),
        "paragraphs": paragraphs,
    }
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"extracted {len(paragraphs)} paragraphs from {args.input} -> {args.output}")


if __name__ == "__main__":
    main()
