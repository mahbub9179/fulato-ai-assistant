"""Fuzz test for the parsers that read text typed or pasted by any account: the video request reader, the
document exporters (HTML to text, Markdown and Word) and the id and provider-error checks.

It looks for crashes, hangs (slow regular expressions) and broken output (a Word file that is not valid XML,
an id check that lets other characters through). Runs on Linux in CI (see .github/workflows/fuzz.yml):

    pip install atheris
    python fuzz/fuzz_parsers.py -max_total_time=120 -timeout=10
"""
import io
import re
import sys
import zipfile
from pathlib import Path
from xml.dom import minidom

import atheris

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

with atheris.instrument_imports():
    from assistant import video, workspace

HEX_ID = re.compile(r"[a-f0-9]{8,32}")


def check_id(text: str) -> None:
    try:
        ok = workspace._check_id(text)
    except ValueError:
        return
    assert HEX_ID.fullmatch(ok), f"id check let {ok!r} through"


def check_docx(html: str, title: str) -> None:
    data = workspace.html_to_docx(html, title)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if name.endswith(".xml") or name.endswith(".rels"):
                minidom.parseString(z.read(name))  # raises if user text broke the XML


def TestOneInput(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    pick = fdp.ConsumeIntInRange(0, 5)
    text = fdp.ConsumeUnicodeNoSurrogates(4096)
    if pick == 0:
        opts = video.opts_from_request(text)
        assert isinstance(opts, dict)
        assert len(opts.get("title", "")) <= 60
        video.style_from(text)
    elif pick == 1:
        assert isinstance(workspace.html_to_text(text), str)
    elif pick == 2:
        assert isinstance(workspace.html_to_md(text), str)
    elif pick == 3:
        check_docx(text, fdp.ConsumeUnicodeNoSurrogates(80) or "Untitled")
    elif pick == 4:
        check_id(text)
    else:
        assert len(workspace.readable(RuntimeError(text))) <= 220
        shown = workspace.safe_error(RuntimeError(text))
        assert len(shown) <= 220 and "sk-proj-" + "x" * 20 not in shown


def main() -> None:
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
