"""Generate the short professor-facing initial project concept document."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "HUMAN_CENTRIC_SCHEDULER_PROPOSAL_WITH_SCHEMA_FLOWS.docx"

NAVY = "1A2332"
TEAL = "2D8B8B"
SEAFOAM = "A8DADC"
CREAM = "F1FAEE"
WHITE = "FFFFFF"
MUTED = "55636B"
PALE = "E7F2F1"
LINE = "C9D8D7"
FONT = "DejaVu Sans"


def set_cell_shading(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), fill)


def set_cell_border(cell, **edges: dict[str, str]) -> None:
    properties = cell._tc.get_or_add_tcPr()
    borders = properties.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        properties.append(borders)
    for edge_name, values in edges.items():
        edge = borders.find(qn(f"w:{edge_name}"))
        if edge is None:
            edge = OxmlElement(f"w:{edge_name}")
            borders.append(edge)
        for key, value in values.items():
            edge.set(qn(f"w:{key}"), value)


def set_cell_margins(cell, *, top: int = 130, start: int = 150, bottom: int = 130, end: int = 150) -> None:
    properties = cell._tc.get_or_add_tcPr()
    margins = properties.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        properties.append(margins)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = margins.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row) -> None:
    properties = row._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    properties.append(repeat)
def set_run_font(run, *, name: str = FONT, size: float | None = None, bold: bool | None = None,
                 color: str | None = None, all_caps: bool = False) -> None:
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    run.font.all_caps = all_caps


def add_text(paragraph, text: str, *, size: float = 9.5, bold: bool = False,
             color: str = NAVY, all_caps: bool = False) -> None:
    run = paragraph.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color, all_caps=all_caps)


def remove_table_borders(table) -> None:
    for row in table.rows:
        for cell in row.cells:
            set_cell_border(
                cell,
                top={"val": "nil"},
                start={"val": "nil"},
                bottom={"val": "nil"},
                end={"val": "nil"},
                insideH={"val": "nil"},
                insideV={"val": "nil"},
            )


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_text(paragraph, "INITIAL CONCEPT  •  ", size=7.5, bold=True, color=MUTED)
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = "PAGE"
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instruction, separate, end])
    set_run_font(run, size=7.5, bold=True, color=MUTED)


def configure_document(document: Document) -> None:
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.5)
    section.bottom_margin = Cm(1.35)
    section.left_margin = Cm(1.65)
    section.right_margin = Cm(1.65)
    section.header_distance = Cm(0.65)
    section.footer_distance = Cm(0.65)
    section.different_first_page_header_footer = True

    normal = document.styles["Normal"]
    normal.font.name = FONT
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = RGBColor.from_string(NAVY)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.08

    for section in document.sections:
        header = section.header
        header_table = header.add_table(rows=1, cols=2, width=Inches(7.1))
        header_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        header_table.autofit = False
        remove_table_borders(header_table)
        left, right = header_table.rows[0].cells
        left.width = Inches(3.55)
        right.width = Inches(3.55)
        left_p = left.paragraphs[0]
        add_text(left_p, "HUMAN-CENTRIC SCHEDULER", size=7.5, bold=True, color=TEAL, all_caps=True)
        right_p = right.paragraphs[0]
        right_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        add_text(right_p, "INITIAL PROJECT DISCUSSION", size=7.5, bold=True, color=MUTED)
        for cell in (left, right):
            set_cell_border(cell, bottom={"val": "single", "sz": "10", "color": SEAFOAM})
            set_cell_margins(cell, top=0, bottom=80, start=0, end=0)
        add_page_number(section.footer.paragraphs[0])


def add_kicker(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(5)
    add_text(paragraph, text, size=8, bold=True, color=TEAL, all_caps=True)


def add_heading(document: Document, title: str, subtitle: str | None = None) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(5)
    paragraph.paragraph_format.keep_with_next = True
    add_text(paragraph, title, size=21, bold=True, color=NAVY)
    if subtitle:
        note = document.add_paragraph()
        note.paragraph_format.space_after = Pt(12)
        add_text(note, subtitle, size=9, color=MUTED)


def add_section_label(document: Document, number: str, title: str) -> None:
    table = document.add_table(rows=1, cols=2)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    remove_table_borders(table)
    number_cell, title_cell = table.rows[0].cells
    number_cell.width = Cm(1.05)
    title_cell.width = Cm(15.6)
    set_cell_shading(number_cell, TEAL)
    set_cell_margins(number_cell, top=75, bottom=75, start=80, end=80)
    p = number_cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_text(p, number, size=8, bold=True, color=WHITE)
    set_cell_margins(title_cell, top=55, bottom=55, start=130, end=0)
    p = title_cell.paragraphs[0]
    add_text(p, title, size=11, bold=True, color=NAVY, all_caps=True)
    document.add_paragraph().paragraph_format.space_after = Pt(0)


def add_callout(document: Document, label: str, text: str, *, fill: str = PALE,
                border: str = TEAL) -> None:
    table = document.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell = table.cell(0, 0)
    set_cell_shading(cell, fill)
    set_cell_border(cell, start={"val": "single", "sz": "28", "color": border})
    set_cell_margins(cell, top=180, bottom=180, start=220, end=220)
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_after = Pt(4)
    add_text(paragraph, label, size=7.5, bold=True, color=TEAL, all_caps=True)
    paragraph = cell.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(0)
    add_text(paragraph, text, size=10.5, bold=True, color=NAVY)


def add_metric_strip(document: Document) -> None:
    table = document.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    labels = (
        ("01", "Delivery", "Meet order priorities"),
        ("02", "People", "Respect skills and workload"),
        ("03", "Recovery", "Respond to disruptions"),
    )
    for cell, (number, title, note) in zip(table.rows[0].cells, labels, strict=True):
        cell.width = Cm(5.7)
        set_cell_shading(cell, CREAM)
        set_cell_border(
            cell,
            top={"val": "single", "sz": "8", "color": LINE},
            bottom={"val": "single", "sz": "8", "color": LINE},
        )
        set_cell_margins(cell, top=180, bottom=180, start=170, end=170)
        p = cell.paragraphs[0]
        add_text(p, number, size=8, bold=True, color=TEAL)
        p = cell.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        add_text(p, title, size=11, bold=True, color=NAVY)
        p = cell.add_paragraph()
        add_text(p, note, size=7.5, color=MUTED)


def add_story_card(cell, number: str, title: str, note: str) -> None:
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_shading(cell, CREAM)
    set_cell_border(
        cell,
        top={"val": "single", "sz": "8", "color": LINE},
        start={"val": "single", "sz": "8", "color": LINE},
        bottom={"val": "single", "sz": "8", "color": LINE},
        end={"val": "single", "sz": "8", "color": LINE},
    )
    set_cell_margins(cell, top=150, bottom=150, start=160, end=160)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(5)
    add_text(p, number, size=8, bold=True, color=TEAL)
    p = cell.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    add_text(p, title, size=9.5, bold=True, color=NAVY)
    p = cell.add_paragraph()
    add_text(p, note, size=7.3, color=MUTED)


def add_storyboard(document: Document) -> None:
    cards = (
        ("01", "Orders arrive", "Customer jobs include quantity, release and due dates."),
        ("02", "Capture resources", "Record machines, worker skills and calendars."),
        ("03", "Build a schedule", "Assign each operation to feasible resources."),
        ("04", "Visualise the plan", "Show machine and worker work on a Gantt chart."),
        ("05", "Record disruption", "A breakdown, absence or delay changes capacity."),
        ("06", "Repair & compare", "Revise unfinished work and review the trade-offs."),
    )
    table = document.add_table(rows=2, cols=5)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    card_width = Cm(4.7)
    arrow_width = Cm(1.15)
    for row_index in range(2):
        row = table.rows[row_index]
        row.height = Cm(3.0)
        row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        for card_index in range(3):
            column = card_index * 2
            card = cards[row_index * 3 + card_index]
            row.cells[column].width = card_width
            add_story_card(row.cells[column], *card)
            if card_index < 2:
                arrow = row.cells[column + 1]
                arrow.width = arrow_width
                arrow.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p = arrow.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_text(p, "→", size=15, bold=True, color=TEAL)
                set_cell_border(arrow, top={"val": "nil"}, bottom={"val": "nil"})
    for cell in table.rows[0].cells:
        set_cell_margins(cell, bottom=115)
    for cell in table.rows[1].cells:
        set_cell_margins(cell, top=115)


def add_system_flow(document: Document) -> None:
    top = document.add_table(rows=1, cols=5)
    top.alignment = WD_TABLE_ALIGNMENT.CENTER
    top.autofit = False
    boxes = (("USERS", "Admin / planner"), ("INTERFACE", "Web application"), ("CORE", "Backend API"))
    for index, (label, title) in enumerate(boxes):
        cell = top.cell(0, index * 2)
        cell.width = Cm(4.65)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_shading(cell, NAVY if index == 2 else PALE)
        set_cell_border(
            cell,
            top={"val": "single", "sz": "8", "color": TEAL},
            start={"val": "single", "sz": "8", "color": TEAL},
            bottom={"val": "single", "sz": "8", "color": TEAL},
            end={"val": "single", "sz": "8", "color": TEAL},
        )
        set_cell_margins(cell, top=140, bottom=140, start=150, end=150)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_text(p, label, size=6.8, bold=True, color=SEAFOAM if index == 2 else TEAL)
        p = cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_text(p, title, size=9.5, bold=True, color=WHITE if index == 2 else NAVY)
        if index < 2:
            arrow = top.cell(0, index * 2 + 1)
            arrow.width = Cm(1.2)
            arrow.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = arrow.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_text(p, "→", size=15, bold=True, color=TEAL)

    label = document.add_paragraph()
    label.alignment = WD_ALIGN_PARAGRAPH.CENTER
    label.paragraph_format.space_before = Pt(7)
    label.paragraph_format.space_after = Pt(5)
    add_text(label, "BACKEND COORDINATES", size=7, bold=True, color=MUTED, all_caps=True)

    lower = document.add_table(rows=1, cols=3)
    lower.alignment = WD_TABLE_ALIGNMENT.CENTER
    lower.autofit = False
    components = (
        ("DATA", "Production database", "Orders, resources and schedules"),
        ("SCHEDULING", "Scheduling engine", "Rules and constraint optimisation"),
        ("UNCERTAINTY", "Simulation & recovery", "Disruptions and revised plans"),
    )
    for cell, (label_text, title, note) in zip(lower.rows[0].cells, components, strict=True):
        cell.width = Cm(5.55)
        set_cell_shading(cell, CREAM)
        set_cell_border(
            cell,
            top={"val": "single", "sz": "8", "color": LINE},
            bottom={"val": "single", "sz": "8", "color": LINE},
        )
        set_cell_margins(cell, top=130, bottom=130, start=140, end=140)
        p = cell.paragraphs[0]
        add_text(p, label_text, size=6.8, bold=True, color=TEAL)
        p = cell.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        add_text(p, title, size=8.8, bold=True, color=NAVY)
        p = cell.add_paragraph()
        add_text(p, note, size=7.1, color=MUTED)

    output = document.add_table(rows=1, cols=1)
    output.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = output.cell(0, 0)
    set_cell_shading(cell, TEAL)
    set_cell_margins(cell, top=110, bottom=110, start=150, end=150)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_text(
        p,
        "OUTPUT  •  Feasible schedule  •  Gantt view  •  Recovery comparison",
        size=8.5,
        bold=True,
        color=WHITE,
    )


def add_schema_box(cell, label: str, title: str, items: str, *, primary: bool = False) -> None:
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_shading(cell, NAVY if primary else CREAM)
    set_cell_border(
        cell,
        top={"val": "single", "sz": "8", "color": TEAL},
        start={"val": "single", "sz": "8", "color": TEAL},
        bottom={"val": "single", "sz": "8", "color": TEAL},
        end={"val": "single", "sz": "8", "color": TEAL},
    )
    set_cell_margins(cell, top=130, bottom=130, start=145, end=145)
    paragraph = cell.paragraphs[0]
    add_text(paragraph, label, size=6.5, bold=True, color=SEAFOAM if primary else TEAL)
    paragraph = cell.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(3)
    add_text(paragraph, title, size=9, bold=True, color=WHITE if primary else NAVY)
    paragraph = cell.add_paragraph()
    add_text(paragraph, items, size=7, color=SEAFOAM if primary else MUTED)


def add_schema_flow(document: Document) -> None:
    table = document.add_table(rows=1, cols=9)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    entities = (
        ("SCOPE", "Factory & users", "Factory membership and role", True),
        ("MASTER DATA", "Resources", "Calendars • machines • workers • skills", False),
        ("PROCESS DATA", "Products & orders", "Products • routing operations • released orders", False),
        ("PLANNING", "Schedules", "Runs • assigned operations • status", True),
        ("EVIDENCE", "Recovery & results", "Disruptions • simulations • metrics", False),
    )
    for index, entity in enumerate(entities):
        column = index * 2
        cell = table.cell(0, column)
        cell.width = Cm(2.85)
        label, title, items, primary = entity
        add_schema_box(cell, label, title, items, primary=primary)
        if index < len(entities) - 1:
            arrow = table.cell(0, column + 1)
            arrow.width = Cm(0.55)
            arrow.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = arrow.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_text(paragraph, "→", size=13, bold=True, color=TEAL)

    note = document.add_paragraph()
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    note.paragraph_format.space_before = Pt(6)
    note.paragraph_format.space_after = Pt(9)
    add_text(
        note,
        "Key relationship: a schedule combines released orders with feasible machine, worker, skill "
        "and calendar data; recovery records remain linked to the original schedule.",
        size=7.5,
        color=MUTED,
    )


def add_process_step(cell, number: str, title: str, note: str, *, decision: bool = False) -> None:
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_shading(cell, PALE if decision else CREAM)
    set_cell_border(
        cell,
        top={"val": "single", "sz": "8", "color": TEAL if decision else LINE},
        start={"val": "single", "sz": "8", "color": TEAL if decision else LINE},
        bottom={"val": "single", "sz": "8", "color": TEAL if decision else LINE},
        end={"val": "single", "sz": "8", "color": TEAL if decision else LINE},
    )
    set_cell_margins(cell, top=125, bottom=125, start=135, end=135)
    paragraph = cell.paragraphs[0]
    add_text(paragraph, number, size=6.8, bold=True, color=TEAL)
    paragraph = cell.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(2)
    add_text(paragraph, title, size=8.4, bold=True, color=NAVY)
    paragraph = cell.add_paragraph()
    add_text(paragraph, note, size=6.8, color=MUTED)


def add_process_flow(document: Document) -> None:
    steps = (
        ("01", "Set up factory", "Enter resources, skills and calendars", False),
        ("02", "Prepare work", "Define routings and release orders", False),
        ("03", "Generate", "Create rule-based and optimised schedules", False),
        ("04", "Validate", "Are all hard constraints satisfied?", True),
        ("05", "Use the plan", "Review Gantt view and publish", False),
        ("06", "Monitor", "Has a disruption affected future work?", True),
        ("07", "Recover", "Freeze completed work and repair the rest", False),
        ("08", "Evaluate", "Compare delivery, people and stability", False),
    )
    for row_index in range(2):
        table = document.add_table(rows=1, cols=7)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for step_index in range(4):
            column = step_index * 2
            step = steps[row_index * 4 + step_index]
            cell = table.cell(0, column)
            cell.width = Cm(3.55)
            number, title, note, decision = step
            add_process_step(cell, number, title, note, decision=decision)
            if step_index < 3:
                arrow = table.cell(0, column + 1)
                arrow.width = Cm(0.55)
                arrow.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                paragraph = arrow.paragraphs[0]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_text(paragraph, "→", size=12, bold=True, color=TEAL)
        if row_index == 0:
            connector = document.add_paragraph()
            connector.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            connector.paragraph_format.space_before = Pt(2)
            connector.paragraph_format.space_after = Pt(2)
            add_text(connector, "continue  ↓", size=7, bold=True, color=TEAL)


def add_phase_table(document: Document) -> None:
    phases = (
        ("01", "Understand", "Confirm the shop-floor case, constraints and expected outcomes."),
        ("02", "Model", "Define orders, operations, machines, workers, skills and calendars."),
        ("03", "Schedule", "Build simple dispatching rules, then a constraint-based approach."),
        ("04", "Human layer", "Add worker qualification, availability and workload considerations."),
        ("05", "Recover", "Introduce disruptions and repair only the affected future work."),
        ("06", "Evaluate", "Simulate scenarios, compare methods and present the prototype."),
    )
    table = document.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = (Cm(1.1), Cm(3.2), Cm(12.2))
    headers = ("STEP", "PHASE", "WHAT WE PLAN TO DO")
    for cell, width, text in zip(table.rows[0].cells, widths, headers, strict=True):
        cell.width = width
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell, top=105, bottom=105, start=120, end=120)
        p = cell.paragraphs[0]
        add_text(p, text, size=6.8, bold=True, color=SEAFOAM)
    set_repeat_table_header(table.rows[0])
    for row_number, (number, phase, description) in enumerate(phases):
        cells = table.add_row().cells
        for cell, width in zip(cells, widths, strict=True):
            cell.width = width
            set_cell_shading(cell, CREAM if row_number % 2 == 0 else WHITE)
            set_cell_border(cell, bottom={"val": "single", "sz": "6", "color": LINE})
            set_cell_margins(cell, top=120, bottom=120, start=120, end=120)
        add_text(cells[0].paragraphs[0], number, size=8, bold=True, color=TEAL)
        add_text(cells[1].paragraphs[0], phase, size=8.5, bold=True, color=NAVY)
        add_text(cells[2].paragraphs[0], description, size=8.2, color=MUTED)


def add_two_column_notes(document: Document) -> None:
    table = document.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    content = (
        (
            "WHAT WE PLAN TO COMPARE",
            (
                "Schedule feasibility",
                "Completion time and tardiness",
                "Machine and worker utilisation",
                "Workload balance",
                "Stability after disruption",
            ),
        ),
        (
            "GUIDANCE REQUESTED",
            (
                "Suitable industry or case-study scope",
                "Available dataset or realistic assumptions",
                "Priority human factors to model",
                "Expected evaluation depth",
                "Scope suitable for the project timeline",
            ),
        ),
    )
    for cell, (title, bullets) in zip(table.rows[0].cells, content, strict=True):
        cell.width = Cm(8.25)
        set_cell_shading(cell, PALE)
        set_cell_border(
            cell,
            top={"val": "single", "sz": "8", "color": LINE},
            start={"val": "single", "sz": "8", "color": LINE},
            bottom={"val": "single", "sz": "8", "color": LINE},
            end={"val": "single", "sz": "8", "color": LINE},
        )
        set_cell_margins(cell, top=160, bottom=150, start=180, end=180)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(6)
        add_text(p, title, size=7.5, bold=True, color=TEAL)
        for bullet in bullets:
            p = cell.add_paragraph(style=None)
            p.paragraph_format.left_indent = Cm(0.15)
            p.paragraph_format.first_line_indent = Cm(-0.15)
            p.paragraph_format.space_after = Pt(3)
            add_text(p, f"•  {bullet}", size=7.8, color=NAVY)


def build_document() -> Document:
    document = Document()
    configure_document(document)
    document.core_properties.title = (
        "Integrated Human-Centric Production Scheduling — Initial Project Concept"
    )
    document.core_properties.subject = "Initial project proposal for faculty discussion"
    document.core_properties.author = "Student Project Team"
    document.core_properties.keywords = "production scheduling, human-centric, disruption recovery"

    # Page 1 — proposal cover
    stripe = document.add_table(rows=1, cols=2)
    stripe.alignment = WD_TABLE_ALIGNMENT.CENTER
    stripe.autofit = False
    stripe.cell(0, 0).width = Cm(12.5)
    stripe.cell(0, 1).width = Cm(4.1)
    set_cell_shading(stripe.cell(0, 0), NAVY)
    set_cell_shading(stripe.cell(0, 1), TEAL)
    for cell in stripe.rows[0].cells:
        set_cell_margins(cell, top=45, bottom=45, start=0, end=0)
        cell.paragraphs[0].paragraph_format.space_after = Pt(0)

    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(25)

    add_kicker(document, "Initial project concept  •  Faculty discussion")
    title = document.add_paragraph()
    title.paragraph_format.space_after = Pt(10)
    add_text(
        title,
        "Integrated Human-Centric\nProduction Scheduling",
        size=27,
        bold=True,
        color=NAVY,
    )
    subtitle = document.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(18)
    add_text(
        subtitle,
        "and Dynamic Disruption Recovery Under Stochastic Shop-Floor Conditions",
        size=13,
        bold=True,
        color=TEAL,
    )

    add_callout(
        document,
        "PROJECT IN ONE SENTENCE",
        "We propose a web-based decision-support prototype that schedules production using "
        "machines and qualified workers, then revises the plan when shop-floor disruptions occur.",
    )
    document.add_paragraph().paragraph_format.space_after = Pt(2)

    add_metric_strip(document)
    document.add_paragraph().paragraph_format.space_after = Pt(6)

    add_section_label(document, "WHY", "The problem we want to explore")
    problem = document.add_paragraph()
    problem.paragraph_format.space_after = Pt(11)
    add_text(
        problem,
        "Conventional production schedules often focus on machines and delivery targets. Our idea "
        "is to also consider worker qualifications, availability and workload—and to study how a "
        "schedule can recover when reality differs from the plan.",
        size=9.5,
        color=MUTED,
    )

    note = document.add_table(rows=1, cols=2)
    note.alignment = WD_TABLE_ALIGNMENT.CENTER
    note.autofit = False
    remove_table_borders(note)
    left, right = note.rows[0].cells
    left.width = Cm(8.3)
    right.width = Cm(8.3)
    set_cell_margins(left, top=110, bottom=110, start=0, end=170)
    set_cell_margins(right, top=110, bottom=110, start=170, end=0)
    add_text(left.paragraphs[0], "Prepared by", size=7, bold=True, color=TEAL, all_caps=True)
    add_text(left.add_paragraph(), "[Student Name(s) / Team]", size=9, bold=True, color=NAVY)
    add_text(right.paragraphs[0], "Academic context", size=7, bold=True, color=TEAL, all_caps=True)
    add_text(right.add_paragraph(), "[Department / Institution]", size=9, bold=True, color=NAVY)
    footer_note = document.add_paragraph()
    footer_note.paragraph_format.space_before = Pt(13)
    footer_note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_text(
        footer_note,
        "Discussion draft  •  Proposed direction only  •  Scope and methods subject to faculty guidance",
        size=7.5,
        color=MUTED,
    )

    document.add_page_break()

    # Page 2 — scenario and system flow
    add_kicker(document, "How the idea could work")
    add_heading(
        document,
        "Storyboard & system flow",
        "A simple end-to-end scenario for the first discussion.",
    )
    add_section_label(document, "01", "Proposed shop-floor story")
    add_storyboard(document)
    scenario = document.add_paragraph()
    scenario.paragraph_format.space_before = Pt(7)
    scenario.paragraph_format.space_after = Pt(11)
    add_text(scenario, "Example scenario: ", size=8.3, bold=True, color=TEAL)
    add_text(
        scenario,
        "a machine becomes unavailable during production. Completed work remains unchanged, while "
        "the system proposes a revised assignment for unfinished operations and explains the impact.",
        size=8.3,
        color=MUTED,
    )

    add_section_label(document, "02", "Basic proposed system design")
    add_system_flow(document)
    document.add_paragraph().paragraph_format.space_after = Pt(3)
    add_callout(
        document,
        "DESIGN PRINCIPLE",
        "The system should support a planner's decision. It should show assumptions and trade-offs "
        "rather than silently changing hard production constraints.",
        fill=CREAM,
    )

    document.add_page_break()

    # Page 3 — conceptual schema and operational process
    add_kicker(document, "How information and work could move")
    add_heading(
        document,
        "Schema & process flows",
        "A conceptual view for discussion—not a final database design.",
    )
    add_section_label(document, "01", "Proposed information schema")
    add_schema_flow(document)
    add_section_label(document, "02", "Proposed scheduling and recovery process")
    add_process_flow(document)
    document.add_paragraph().paragraph_format.space_after = Pt(4)
    add_callout(
        document,
        "IMPORTANT CONTROL POINTS",
        "Validate every generated schedule before it is shown as feasible; preserve completed work "
        "during recovery; and store comparison metrics so results can be explained.",
        fill=CREAM,
    )

    document.add_page_break()

    # Page 4 — implementation approach and meeting prompts
    add_kicker(document, "Proposed student project approach")
    add_heading(
        document,
        "How we plan to approach it",
        "A staged path from a small scheduling problem to a demonstrable prototype.",
    )
    add_phase_table(document)
    document.add_paragraph().paragraph_format.space_after = Pt(5)
    add_two_column_notes(document)
    document.add_paragraph().paragraph_format.space_after = Pt(5)
    add_callout(
        document,
        "IMMEDIATE NEXT STEP AFTER THE MEETING",
        "Confirm the problem scope and evaluation criteria, review a focused set of research papers, "
        "select a small dataset, and build one baseline scheduling example.",
        fill=CREAM,
    )
    closing = document.add_paragraph()
    closing.alignment = WD_ALIGN_PARAGRAPH.CENTER
    closing.paragraph_format.space_before = Pt(10)
    add_text(
        closing,
        "Goal for the first meeting: validate the direction before committing to implementation depth.",
        size=8.2,
        bold=True,
        color=TEAL,
    )

    return document


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document = build_document()
    document.save(OUTPUT)
    print(f"Generated {OUTPUT}")


if __name__ == "__main__":
    main()
