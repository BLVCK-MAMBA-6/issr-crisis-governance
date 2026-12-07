"""Render the four-page Markdown specification and its precise vector diagram.

Uses only ReportLab and the standard library. Run from any working directory:
    python tools/render_spec.py
Page-break comments in the Markdown are intentional four-page layout boundaries.
"""

from __future__ import annotations

import argparse
import re
from html import escape
from pathlib import Path

from reportlab.graphics import renderSVG
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Flowable, Frame, KeepTogether, PageBreak, PageTemplate,
    Paragraph, Preformatted, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
INK = colors.HexColor("#173147")
TEAL = colors.HexColor("#246D75")
PALE = colors.HexColor("#EFF5F7")
MUTED = colors.HexColor("#536273")
RULE = colors.HexColor("#D2DEE5")
WIDTH, HEIGHT = A4
MARGIN = 48
CONTENT = WIDTH-2*MARGIN


def fonts() -> None:
    """Embed local TTFs when available, otherwise use portable PDF base fonts."""
    options = [(Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSansMono.ttf"),
               (Path("C:/Windows/Fonts"), "arial.ttf", "arialbd.ttf", "consola.ttf")]
    for directory, normal, bold, mono in options:
        paths = [directory/p for p in (normal, bold, mono)]
        if all(p.exists() for p in paths):
            for name, path in zip(("SpecSans", "SpecBold", "SpecMono"), paths):
                pdfmetrics.registerFont(TTFont(name, str(path)))
            break
    else:
        for name, font in [("SpecSans", "Helvetica"), ("SpecBold", "Helvetica-Bold"), ("SpecMono", "Courier")]:
            pdfmetrics.registerFont(pdfmetrics.Font(name, font, "WinAnsiEncoding"))
    pdfmetrics.registerFontFamily("SpecSans", normal="SpecSans", bold="SpecBold", italic="SpecSans", boldItalic="SpecBold")


def diagram() -> Drawing:
    """Branching architecture with separate data and statewide-context paths."""
    drawing = Drawing(CONTENT, 131)

    def box(x, y, w, label):
        drawing.add(Rect(x, y, w, 25, rx=4, ry=4, fillColor=PALE, strokeColor=RULE, strokeWidth=0.8))
        drawing.add(String(x+w/2, y+9, label, fontName="Helvetica", fontSize=8.2, fillColor=INK, textAnchor="middle"))

    def arrow(x1, y1, x2, y2):
        drawing.add(Line(x1, y1, x2, y2, strokeColor=TEAL, strokeWidth=1))
        dx, dy = x2-x1, y2-y1
        length = max((dx*dx+dy*dy)**0.5, 1)
        ux, uy = dx/length, dy/length
        drawing.add(Polygon([x2,y2,x2-5*ux+2.3*uy,y2-5*uy-2.3*ux,
                             x2-5*ux-2.3*uy,y2-5*uy+2.3*ux], fillColor=TEAL, strokeColor=TEAL))

    box(0, 103, 211, "Upstream scores + ephemeral text")
    box(260, 103, CONTENT-260, "Frozen history + county adjacency")
    box(0, 61, 211, "Quality + uncertainty / abstention")
    box(260, 61, CONTENT-260, "Author-level county statistics")
    box(0, 8, 95, "Aggregate ledger")
    box(120, 8, 180, "Four-state research routing")
    box(332, 8, CONTENT-332, "Shared statewide context")
    arrow(105, 103, 105, 86)
    arrow(211, 73, 260, 73)
    arrow(375, 103, 375, 86)
    arrow(409, 61, 409, 33)
    arrow(300, 61, 235, 33)
    arrow(332, 20, 300, 20)
    arrow(120, 20, 95, 20)
    return drawing


def inline(value: str) -> str:
    """Translate safe inline code, emphasis and source hyperlinks."""
    pattern = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\(([^\s)]+)\)")
    result, start = [], 0
    for match in pattern.finditer(value):
        result.append(escape(value[start:match.start()]))
        if match.group(1) is not None:
            result.append(f'<font name="SpecMono" size="8">{escape(match.group(1))}</font>')
        elif match.group(2) is not None:
            result.append(f"<b>{inline(match.group(2))}</b>")
        else:
            result.append(f'<link href="{escape(match.group(4), quote=True)}" color="#246D75">{inline(match.group(3))}</link>')
        start = match.end()
    result.append(escape(value[start:]))
    return "".join(result)


def make_styles() -> dict:
    """Readable compact report styles rather than scaled screenshots."""
    body = ParagraphStyle("Body", fontName="SpecSans", fontSize=9.2, leading=12.1, textColor=INK,
                          spaceAfter=6, allowWidows=0, allowOrphans=0)
    return {"body": body,
            "h1": ParagraphStyle("Title", parent=body, fontName="SpecBold", fontSize=23, leading=27, spaceAfter=9, keepWithNext=True),
            "h2": ParagraphStyle("Section", parent=body, fontName="SpecBold", fontSize=14, leading=18, spaceBefore=6, spaceAfter=8, keepWithNext=True),
            "h3": ParagraphStyle("Subsection", parent=body, fontName="SpecBold", fontSize=10, leading=13, spaceBefore=6, spaceAfter=5, keepWithNext=True),
            "code": ParagraphStyle("Code", fontName="SpecMono", fontSize=7.3, leading=10, textColor=INK),
            "cell": ParagraphStyle("Cell", parent=body, fontSize=8.0, leading=10.7, spaceAfter=0),
            "head": ParagraphStyle("Head", parent=body, fontName="SpecBold", fontSize=8.0, leading=10.7, textColor=colors.white, spaceAfter=0)}


def story(source: str, styles: dict) -> list[Flowable]:
    """Parse the specification's small Markdown subset with explicit page breaks."""
    lines, output, i = source.splitlines(), [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line == "<!-- pagebreak -->":
            output.append(PageBreak())
            i += 1
        elif line.startswith("![Architecture:"):
            output.append(diagram())
            i += 1
        elif line.startswith("#"):
            match = re.fullmatch(r"(#{1,3}) (.*)", line)
            if not match:
                raise ValueError("unsupported heading")
            output.append(Paragraph(inline(match.group(2)), styles[f"h{len(match.group(1))}"]))
            i += 1
        elif line.startswith("```"):
            code = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            if i == len(lines):
                raise ValueError("unclosed code fence")
            if any(pdfmetrics.stringWidth(row, "SpecMono", 7.3) > CONTENT-16 for row in code):
                raise ValueError("code line exceeds printable width")
            table = Table([[Preformatted("\n".join(code), styles["code"])]], colWidths=[CONTENT], spaceAfter=7)
            table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,-1), PALE),
                                       ("LEFTPADDING", (0,0), (-1,-1), 8),
                                       ("RIGHTPADDING", (0,0), (-1,-1), 8),
                                       ("TOPPADDING", (0,0), (-1,-1), 7),
                                       ("BOTTOMPADDING", (0,0), (-1,-1), 7)]))
            output.append(table)
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [x.strip() for x in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                    rows.append(cells)
                i += 1
            data = [[Paragraph(inline(c), styles["head" if r==0 else "cell"]) for c in row] for r,row in enumerate(rows)]
            table = Table(data, colWidths=[CONTENT*0.43, CONTENT*0.57], repeatRows=1, spaceAfter=7)
            table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), INK),
                                       ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, PALE]),
                                       ("VALIGN", (0,0), (-1,-1), "TOP"),
                                       ("LEFTPADDING", (0,0), (-1,-1), 7),
                                       ("RIGHTPADDING", (0,0), (-1,-1), 7),
                                       ("TOPPADDING", (0,0), (-1,-1), 5),
                                       ("BOTTOMPADDING", (0,0), (-1,-1), 5)]))
            output.append(table)
        else:
            parts = []
            while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", "```", "<!--", "![")):
                parts.append(lines[i])
                i += 1
            output.append(KeepTogether([Paragraph(inline(" ".join(parts)), styles["body"])]))
    return output


def page(canvas, document) -> None:
    """Headers, margins, page numbers and persistent research-only framing."""
    canvas.saveState()
    canvas.setFillColor(TEAL)
    canvas.setFont("SpecBold", 7.5)
    canvas.drawString(MARGIN, HEIGHT-25, "ISSR CRISIS GOVERNANCE | INDEPENDENT REFERENCE DESIGN")
    canvas.setStrokeColor(RULE)
    canvas.line(MARGIN, HEIGHT-33, WIDTH-MARGIN, HEIGHT-33)
    canvas.setFillColor(MUTED)
    canvas.setFont("SpecSans", 7.0)
    canvas.drawString(MARGIN, 25, "Aggregate research indicators | Synthetic demonstration | Human review only")
    canvas.drawRightString(WIDTH-MARGIN, 25, f"Page {document.page}")
    canvas.restoreState()


def render(source: Path, output: Path) -> None:
    """Render vector assets and the same Markdown source as the delivered PDF."""
    fonts()
    renderSVG.drawToFile(diagram(), str(source.parent/"architecture.svg"))
    document = BaseDocTemplate(str(output), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                               topMargin=46, bottomMargin=43, title="ISSR Crisis Governance - Architectural Specification",
                               author="Independent GSoC preparation; generative AI assistance disclosed", pageCompression=1)
    frame = Frame(MARGIN, 43, CONTENT, HEIGHT-89, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    document.addPageTemplates(PageTemplate(id="Specification", frames=[frame], onPage=page))
    document.build(story(source.read_text(encoding="utf-8"), make_styles()))
    if not output.is_file() or output.stat().st_size == 0:
        raise ValueError("empty PDF")


def main() -> None:
    """Render the default four-page spec; optional output enables review copies."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"docs/ISSR_Crisis_Governance_Spec.pdf")
    args = parser.parse_args()
    render(ROOT/"docs/ISSR_Crisis_Governance_Spec.md", args.output)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
