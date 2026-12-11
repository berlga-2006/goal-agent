from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from goal_agent.services.formatting import RenderedDocument


_NAMED_COLORS = {
    "blue": "#3B6EA8",
    "green": "#397A4A",
    "purple": "#6B4C9A",
    "teal": "#287D7D",
    "orange": "#A85D20",
    "red": "#A43E3E",
    "gray": "#606770",
}
_OVERVIEW_PATTERN = re.compile(
    r"^Active: (?P<active>\d+); Overdue: (?P<overdue>\d+); "
    r"Paused: (?P<paused>\d+); Recently completed: (?P<completed>\d+)$"
)


def _hex_color(value: str) -> str:
    return _NAMED_COLORS.get(value.lower(), value).lstrip("#").upper()


def _rgb(value: str) -> RGBColor:
    color = _hex_color(value)
    return RGBColor(int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16))


def _pale_fill(value: str) -> str:
    color = _hex_color(value)
    channels = [int(color[index : index + 2], 16) for index in (0, 2, 4)]
    return "".join(f"{round(channel + (255 - channel) * 0.86):02X}" for channel in channels)


def _set_cell_fill(cell, color: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), color)


def _set_style_font(style, *, size: float, bold: bool | None = None) -> None:
    style.font.name = "Times New Roman"
    style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attribute in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn(f"w:{attribute}"), None)
    for attribute in ("ascii", "hAnsi", "eastAsia", "cs"):
        fonts.set(qn(f"w:{attribute}"), "Times New Roman")


@dataclass(slots=True)
class WordDashboardWriter:
    path: Path

    def replace_document(self, rendered: RenderedDocument, accent: str) -> Path:
        """Build, validate, and atomically replace the generated Word dashboard."""

        target = self.path
        target.parent.mkdir(parents=True, exist_ok=True)
        document = self._build(rendered, accent)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=target.parent,
            prefix=f".{target.stem}.",
            suffix=".docx",
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        try:
            document.save(temporary)
            Document(temporary)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        return target

    def _build(self, rendered: RenderedDocument, accent: str):
        document = Document()
        self._configure_document(document)
        color = _rgb(accent)
        style_by_start = {style.start: style.kind for style in rendered.styles}
        offset = 1
        title = "Goal Dashboard"

        for line in rendered.text.splitlines():
            kind = style_by_start.get(offset)
            offset += len(line) + 1
            if kind == "title":
                title = line
                paragraph = document.add_paragraph(style="Title")
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.add_run(line)
                continue
            if kind == "heading1":
                document.add_paragraph(line, style="Heading 1")
                continue
            if kind == "heading2":
                document.add_paragraph(line, style="Heading 2")
                continue
            if kind == "accent":
                paragraph = document.add_paragraph()
                paragraph.paragraph_format.keep_with_next = True
                run = paragraph.add_run(line)
                run.bold = True
                run.font.color.rgb = color
                continue
            if kind == "muted":
                paragraph = document.add_paragraph()
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.paragraph_format.space_after = Pt(3)
                run = paragraph.add_run(line)
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(102, 102, 102)
                continue
            if not line:
                paragraph = document.add_paragraph()
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 0.35
                continue
            overview = _OVERVIEW_PATTERN.match(line)
            if overview:
                self._add_overview(document, overview.groupdict(), accent)
                continue
            if line.startswith("• "):
                document.add_paragraph(line[2:], style="List Bullet")
                continue
            if line.startswith("✓ "):
                paragraph = document.add_paragraph()
                marker = paragraph.add_run("✓ ")
                marker.bold = True
                marker.font.color.rgb = RGBColor(57, 122, 74)
                paragraph.add_run(line[2:])
                continue
            self._add_body_line(document, line)

        document.core_properties.title = title
        document.core_properties.subject = "Generated goal progress dashboard"
        document.core_properties.author = "Goal Agent"
        self._add_footer(document, title)
        return document

    @staticmethod
    def _configure_document(document) -> None:
        for section in document.sections:
            section.top_margin = Inches(1)
            section.bottom_margin = Inches(1)
            section.left_margin = Inches(1)
            section.right_margin = Inches(1)

        normal = document.styles["Normal"]
        _set_style_font(normal, size=12)
        normal.paragraph_format.line_spacing = 1.1
        normal.paragraph_format.space_after = Pt(6)

        title = document.styles["Title"]
        _set_style_font(title, size=18, bold=True)
        title.font.color.rgb = RGBColor(0, 0, 0)
        title.paragraph_format.space_after = Pt(8)
        for border in title.element.xpath("./w:pPr/w:pBdr/w:bottom"):
            border.set(qn("w:val"), "nil")

        heading1 = document.styles["Heading 1"]
        _set_style_font(heading1, size=15, bold=True)
        heading1.font.color.rgb = RGBColor(0, 0, 0)
        heading1.paragraph_format.space_before = Pt(12)
        heading1.paragraph_format.space_after = Pt(6)
        heading1.paragraph_format.keep_with_next = True

        heading2 = document.styles["Heading 2"]
        _set_style_font(heading2, size=13, bold=True)
        heading2.font.color.rgb = RGBColor(0, 0, 0)
        heading2.paragraph_format.space_before = Pt(8)
        heading2.paragraph_format.space_after = Pt(4)
        heading2.paragraph_format.keep_with_next = True

        _set_style_font(document.styles["List Bullet"], size=12)

    @staticmethod
    def _add_overview(document, values: dict[str, str], accent: str) -> None:
        labels = (
            ("Active", values["active"]),
            ("Overdue", values["overdue"]),
            ("Paused", values["paused"]),
            ("Completed", values["completed"]),
        )
        table = document.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        table.autofit = True
        for cell, (label, value) in zip(table.rows[0].cells, labels, strict=True):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            _set_cell_fill(cell, _pale_fill(accent))
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_after = Pt(0)
            label_run = paragraph.add_run(f"{label}\n")
            label_run.font.name = "Times New Roman"
            label_run.font.size = Pt(9)
            label_run.font.color.rgb = RGBColor(89, 89, 89)
            value_run = paragraph.add_run(value)
            value_run.font.name = "Times New Roman"
            value_run.font.size = Pt(14)
            value_run.font.bold = True
            value_run.font.color.rgb = _rgb(accent)

    @staticmethod
    def _add_body_line(document, line: str) -> None:
        paragraph = document.add_paragraph()
        if line.startswith("Why: "):
            paragraph.add_run("Why: ").bold = True
            paragraph.add_run(line[5:])
        elif line.startswith("Next milestone: "):
            paragraph.add_run("Next milestone: ").bold = True
            paragraph.add_run(line[16:])
        else:
            run = paragraph.add_run(line)
            if line.startswith("OVERDUE"):
                run.bold = True
                run.font.color.rgb = RGBColor(164, 62, 62)

    @staticmethod
    def _add_footer(document, title: str) -> None:
        for section in document.sections:
            paragraph = section.footer.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            paragraph.add_run(f"{title} — generated by Goal Agent")
            tab = OxmlElement("w:ptab")
            for attribute, value in (
                ("alignment", "right"),
                ("relativeTo", "margin"),
                ("leader", "none"),
            ):
                tab.set(qn(f"w:{attribute}"), value)
            paragraph.add_run()._r.append(tab)
            field = OxmlElement("w:fldSimple")
            field.set(qn("w:instr"), "PAGE")
            paragraph._p.append(field)
            for run in paragraph.runs:
                run.font.name = "Times New Roman"
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(102, 102, 102)
