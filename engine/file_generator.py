"""Creates real files (text, code, DOCX, PDF, XLSX, PPTX ...) from AI output, safely."""
from __future__ import annotations

import csv
import io
import re
import time
from pathlib import Path
from xml.sax.saxutils import escape

from .errors import FileCreationError

TEXT_EXT = {"txt", "py", "java", "cpp", "html", "css", "js", "json", "md", "csv", "xml", "yml", "bat"}
OFFICE_EXT = {"docx", "pdf", "xlsx", "pptx"}
SUPPORTED = sorted(TEXT_EXT | OFFICE_EXT)
RUNNABLE = {"py", "bat"}

_START = re.compile(r"^\s*={2,}\s*FILE:\s*(.+?)\s*={2,}\s*$")
_END = re.compile(r"^\s*={2,}\s*END FILE\s*={2,}\s*$", re.I)


def human_size(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def slugify(text, fallback="project", maxlen=40):
    s = re.sub(r"[^A-Za-z0-9]+", "-", text or "").strip("-").lower()[:maxlen].strip("-")
    return s or fallback


def safe_join(root: Path, rel: str) -> Path:
    """Resolve rel under root; reject absolute paths, drive letters, '..' and escapes."""
    rel = (rel or "").replace("\\", "/").strip().strip("/")
    if not rel or re.match(r"^[A-Za-z]:", rel) or rel.startswith("~"):
        raise FileCreationError(f"Unsafe file path: {rel!r}")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts) or any(re.search(r'[<>:"|?*\x00-\x1f]', p) for p in parts):
        raise FileCreationError(f"Unsafe file path: {rel!r}")
    root = Path(root).resolve()
    target = (root.joinpath(*parts)).resolve()
    if root != target and root not in target.parents:
        raise FileCreationError(f"Path escapes the project folder: {rel!r}")
    return target


def inside(root: Path, path: Path) -> bool:
    try:
        r, p = Path(root).resolve(), Path(path).resolve()
        return p == r or r in p.parents
    except OSError:
        return False


def unique_path(path: Path) -> Path:
    """Never overwrite: add _1, _2 ... if the file exists."""
    if not path.exists():
        return path
    i = 1
    while True:
        cand = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not cand.exists():
            return cand
        i += 1


def _strip_fence(content: str) -> str:
    lines = content.strip("\n").split("\n")
    if len(lines) >= 2 and lines[0].lstrip().startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1])
    return content.strip("\n")


def parse_blocks(text: str):
    """Returns (summary_text, [(path, content), ...])."""
    files, summary, cur_path, buf = [], [], None, []
    for line in text.splitlines():
        if cur_path is None:
            m = _START.match(line)
            if m:
                cur_path, buf = m.group(1).strip().strip("`"), []
            else:
                summary.append(line)
        elif _END.match(line):
            files.append((cur_path, _strip_fence("\n".join(buf))))
            cur_path = None
        else:
            buf.append(line)
    if cur_path is not None and buf:  # unterminated final block
        files.append((cur_path, _strip_fence("\n".join(buf))))
    return "\n".join(summary).strip(), files


# ------------------------------------------------------------------ writers
def _runs(par, text):
    for i, chunk in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if chunk:
            r = par.add_run(chunk)
            r.bold = bool(i % 2)


def _write_docx(path, content):
    try:
        from docx import Document
    except ImportError:
        raise FileCreationError("python-docx is not installed (pip install python-docx).")
    doc = Document()
    for line in content.splitlines():
        s = line.rstrip()
        if not s.strip():
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", s)
        if m:
            doc.add_heading(m.group(2).strip(), level=min(len(m.group(1)), 4))
        elif re.match(r"^\s*[-*•]\s+", s):
            _runs(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-*•]\s+", "", s))
        elif re.match(r"^\s*\d+[.)]\s+", s):
            _runs(doc.add_paragraph(style="List Number"), re.sub(r"^\s*\d+[.)]\s+", "", s))
        else:
            _runs(doc.add_paragraph(), s.strip())
    doc.save(str(path))


def _write_pdf(path, content):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError:
        raise FileCreationError("reportlab is not installed (pip install reportlab).")
    st = getSampleStyleSheet()
    flow = []

    def fmt(t):
        return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(t))

    for line in content.splitlines():
        s = line.rstrip()
        if not s.strip():
            flow.append(Spacer(1, 6))
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", s)
        if m:
            flow.append(Paragraph(fmt(m.group(2)), st[f"Heading{len(m.group(1))}"]))
        elif re.match(r"^\s*[-*•]\s+", s):
            flow.append(Paragraph("&bull; " + fmt(re.sub(r"^\s*[-*•]\s+", "", s)), st["BodyText"]))
        else:
            flow.append(Paragraph(fmt(s.strip()), st["BodyText"]))
    SimpleDocTemplate(str(path), pagesize=A4, title=Path(path).stem).build(flow or [Spacer(1, 1)])


def _num(v):
    v = v.strip()
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d*\.\d+", v):
        return float(v)
    return v


def _write_xlsx(path, content):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        raise FileCreationError("openpyxl is not installed (pip install openpyxl).")
    text = content.strip()
    if text.startswith("|"):  # markdown table
        rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in text.splitlines()
                if not re.fullmatch(r"[\s|:-]+", ln)]
    else:
        rows = list(csv.reader(io.StringIO(text)))
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    for r in rows:
        ws.append([_num(c) if isinstance(c, str) else c for c in r])
    if ws.max_row:
        for c in ws[1]:
            c.font = Font(bold=True)
    for col in ws.columns:
        width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[col[0].column_letter].width = min(60, width + 3)
    wb.save(str(path))


def _write_pptx(path, content):
    try:
        from pptx import Presentation
    except ImportError:
        raise FileCreationError("python-pptx is not installed (pip install python-pptx).")
    prs = Presentation()
    slides = [s.strip("\n") for s in re.split(r"^\s*---\s*$", content, flags=re.M) if s.strip()]
    for i, block in enumerate(slides):
        lines = [ln.rstrip() for ln in block.splitlines() if ln.strip()]
        title = re.sub(r"^#+\s*", "", lines[0]).strip()
        body = [re.sub(r"^\s*[-*•]\s+", "", ln) for ln in lines[1:]]
        if i == 0 and len(body) <= 1:
            sl = prs.slides.add_slide(prs.slide_layouts[0])
            sl.shapes.title.text = title
            if len(sl.placeholders) > 1:
                sl.placeholders[1].text = body[0] if body else ""
        else:
            sl = prs.slides.add_slide(prs.slide_layouts[1])
            sl.shapes.title.text = title
            tf = sl.placeholders[1].text_frame
            for j, b in enumerate(body or [""]):
                p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
                p.text = b
    if not slides:
        raise FileCreationError("PPTX content was empty.")
    prs.save(str(path))


_OFFICE = {"docx": _write_docx, "pdf": _write_pdf, "xlsx": _write_xlsx, "pptx": _write_pptx}


def write_file(path: Path, content: str):
    ext = path.suffix.lower().lstrip(".")
    if ext not in SUPPORTED:
        raise FileCreationError(f"Unsupported file type: .{ext}. Supported: {', '.join(SUPPORTED)}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if ext in _OFFICE:
        _OFFICE[ext](path, content)
    else:
        newline = "\r\n" if ext == "bat" else None
        with open(path, "w", encoding="utf-8", newline=newline) as fh:
            fh.write(content if content.endswith("\n") else content + "\n")


def create_project(root: Path, title: str, files):
    """Write parsed files into root/<slug>_<timestamp>/ . Returns (project_dir, results, errors)."""
    if not files:
        raise FileCreationError("The AI did not return any files.")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    proj = unique_path(root / f"{slugify(title)}_{time.strftime('%Y%m%d-%H%M%S')}")
    proj.mkdir(parents=True)
    results, errors = [], []
    for rel, content in files:
        try:
            target = unique_path(safe_join(proj, rel))
            write_file(target, content)
            results.append({"path": str(target), "name": str(target.relative_to(proj)).replace("\\", "/"),
                            "kind": target.suffix.lower().lstrip("."), "size": target.stat().st_size})
        except Exception as exc:  # keep going; report per-file
            errors.append(f"{rel}: {exc}")
    return proj, results, errors


def preview(path, limit=6000):
    p = Path(path)
    ext = p.suffix.lower().lstrip(".")
    try:
        if ext in TEXT_EXT:
            return p.read_text(encoding="utf-8", errors="replace")[:limit]
        if ext == "docx":
            from docx import Document
            return "\n".join(par.text for par in Document(str(p)).paragraphs)[:limit]
        if ext == "xlsx":
            from openpyxl import load_workbook
            ws = load_workbook(str(p), read_only=True).active
            return "\n".join(", ".join("" if c is None else str(c) for c in row) for row in ws.iter_rows(values_only=True, max_row=60))[:limit]
        if ext == "pptx":
            from pptx import Presentation
            out = []
            for i, s in enumerate(Presentation(str(p)).slides, 1):
                out.append(f"--- Slide {i} ---")
                out += [sh.text_frame.text for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
            return "\n".join(out)[:limit]
        if ext == "pdf":
            return "(PDF preview is not shown in-app. Use Open File to view it.)"
    except Exception as exc:
        return f"(Preview unavailable: {exc})"
    return "(No preview for this file type.)"
