"""Export the Markdown produced by stages 06 and 07 to results/."""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

NAVY = "#15334c"
TEAL = "#00786e"
TITLE = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=21,
                       leading=26, textColor=NAVY, spaceAfter=14)
SECTION = ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=12,
                         leading=16, textColor=TEAL, spaceAfter=6, keepWithNext=True)
BODY = ParagraphStyle("body", fontSize=11, leading=15, textColor=NAVY, spaceAfter=6)
NOTE = ParagraphStyle("note", fontSize=9, leading=12, textColor=NAVY)


class Citation(Paragraph):
    def __init__(self, label, url):
        super().__init__(escape(label), ParagraphStyle("link", parent=NOTE, textColor=TEAL))
        self.url = url

    def draw(self):
        super().draw()
        self.canv.linkURL(self.url, (0, 0, self.width, self.height), relative=1)


def findings(sections, source, output):
    for section in sections:
        name, status, *details = section.strip().split("\n\n", 3)
        yield Paragraph(escape(name), SECTION)
        color = TEAL if status == "**Supported**" else "#905419"
        yield Paragraph(f'<b><font color="{color}">{escape(status.strip("*"))}</font></b>', SECTION)
        if status == "**Insufficient evidence**":
            yield Spacer(1, 20)
            continue
        answer, refs = details
        yield Paragraph(escape(answer), BODY)
        for line in refs.splitlines():
            match = re.fullmatch(r"- \[(.*?)\]\((.*?)\) (.*)", line)
            if match:
                label, link, key = match.groups()
                relative = Path(os.path.relpath(source.parent / link, output)).as_posix()
                yield Citation(f"{label}  {key}", relative)
            else:
                yield Paragraph(escape(line), NOTE)
        yield Spacer(1, 20)


def financial_tables(sections, width):
    for section in sections:
        name, table = section.strip().split("\n\n")
        yield Paragraph(escape(name), SECTION)
        rows = [
            [cell.strip() for cell in line.strip("|").split("|")]
            for line in table.splitlines() if "---" not in line
        ]
        widths = [140] + [(width - 140) / 6] * 6
        yield Table(rows, colWidths=widths, repeatRows=1, style=TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("TEXTCOLOR", (0, 0), (-1, -1), NAVY),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), ["#eff4f7", "white"]),
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), "white"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BACKGROUND", (0, -1), (-1, -1), "#e2f2ef"),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        yield Spacer(1, 14)


def decorate(canvas, doc):
    width, height = doc.pagesize
    canvas.setFillColor(TEAL)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(36, height - 33, doc.title.upper())
    canvas.setStrokeColor("#d1dfe5")
    canvas.line(36, 38, width - 36, 38)
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(36, 24, "INTELLIGENT ENTERPRISE BENCHMARK")
    canvas.drawRightString(width - 36, 24, f"{doc.page:02}")


def export_pdf(source: Path, output=Path("results")) -> Path:
    intro, *parts = source.read_text(encoding="utf-8").split("\n## ")
    if not parts:
        raise ValueError(f"No report sections in {source}")
    qualitative = source.stem == "qualitative_findings"
    size = A4 if qualitative else landscape(A4)
    story = []
    for part in parts:
        if story:
            story.append(PageBreak())
        title, *sections = part.split("\n### ")
        story.append(Paragraph(escape(title.strip()), TITLE))
        if qualitative:
            story.extend(findings(sections, source, output))
        else:
            story.extend(financial_tables(sections, size[0] - 84))
            story.append(Paragraph(escape(intro.split("\n\n")[1].replace("`", "")), NOTE))
    for title, filename in re.findall(r"!\[(.*?)\]\((.*?)\)", intro):
        chart = Image(str(source.parent / filename), width=size[0] - 84,
                      height=size[1] - 160, kind="proportional")
        story.extend([PageBreak(), Paragraph(escape(title), TITLE), chart])

    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{source.stem}.pdf"
    with NamedTemporaryFile(dir=output, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        doc = SimpleDocTemplate(str(temporary), pagesize=size, title=intro.splitlines()[0][2:],
                                leftMargin=36, rightMargin=36, topMargin=46, bottomMargin=46)
        doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    processed = Path("src/data/processed")
    print(export_pdf(processed / "qualitative_benchmark/qualitative_findings.md"))
    print(export_pdf(processed / "quantitative_benchmark/quantitative_benchmark.md"))
