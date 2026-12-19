"""Build the course diagrams, report PDF and editable PowerPoint deck from evidence."""

import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import FancyBboxPatch
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Image as PDFImage, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
    Spacer, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EVIDENCE = DOCS / "evidence"
RESULTS = ROOT / "results"
INK = "#172235"
BLUE = "#174ac1"
MUTED = "#455a76"
PALE = "#edf3ff"


def diagram(size, limits):
    figure, axis = plt.subplots(figsize=size, layout="constrained")
    axis.set(xlim=(0, limits[0]), ylim=(0, limits[1]))
    axis.axis("off")
    return figure, axis


def box(axis, x, y, width, height, title, caption):
    axis.add_patch(FancyBboxPatch(
        (x, y), width, height, boxstyle="round,pad=.02,rounding_size=.09",
        facecolor=PALE, edgecolor=BLUE, linewidth=1.2,
    ))
    axis.text(x + width / 2, y + height * .68, title, ha="center", va="center",
              color=INK, size=11, weight="bold")
    axis.text(x + width / 2, y + height * .31, caption, ha="center", va="center",
              color=MUTED, size=8.5, linespacing=1.25)


def arrow(axis, start, end, label=None, offset=(0, .08)):
    axis.annotate("", xy=end, xytext=start, arrowprops={"arrowstyle": "->", "color": BLUE, "lw": 1.4})
    if label:
        x = (start[0] + end[0]) / 2 + offset[0]
        y = (start[1] + end[1]) / 2 + offset[1]
        axis.text(x, y, label, ha="center", color=MUTED, size=8, backgroundcolor="white")


def save_diagrams():
    figure, axis = diagram((9, 4.25), (9, 4.25))
    box(axis, 2.95, 3.24, 3.1, .8, "Browser and Swagger", "Public, customer and admin workflows")
    box(axis, 2.95, 1.8, 3.1, .85, "FastAPI", "Validation, identity and service orchestration")
    box(axis, .10, .15, 2.65, .9, "PostgreSQL", "Availability, orders and payments")
    box(axis, 3.175, .15, 2.65, .9, "MongoDB", "Flexible metadata and embedded reviews")
    box(axis, 6.25, .15, 2.65, .9, "Redis", "TTL cache and sorted-set views")
    arrow(axis, (4.5, 3.24), (4.5, 2.66), "HTTP JSON", (.52, 0))
    arrow(axis, (3.45, 1.79), (1.425, 1.05))
    arrow(axis, (4.5, 1.79), (4.5, 1.05))
    arrow(axis, (5.55, 1.79), (7.575, 1.05))
    figure.savefig(EVIDENCE / "architecture.png", dpi=190)
    plt.close(figure)

    figure, axis = diagram((10, 5.5), (10, 5.5))
    box(axis, .15, 3.28, 2.4, .83, "Users", "PK id  ·  UK email")
    box(axis, .15, 1.95, 2.4, .83, "Orders", "PK id  ·  FK user_id")
    box(axis, .15, .62, 2.4, .83, "Payments", "PK id  ·  FK order_id\nUK transaction_ref")
    box(axis, 3.8, 1.95, 2.4, .83, "Order items", "PK id  ·  FK order_id, ticket_type_id\nUK order_id + ticket_type_id")
    box(axis, 7.45, 1.95, 2.4, .83, "Ticket types", "PK id  ·  FK event_id\nUK event_id + name")
    box(axis, 7.45, 3.28, 2.4, .83, "Events", "PK id  ·  FK venue_id")
    box(axis, 7.45, 4.61, 2.4, .83, "Venues", "PK id")
    for x, upper, lower in [(1.35, 3.28, 2.78), (1.35, 1.95, 1.45),
                            (8.65, 4.61, 4.11), (8.65, 3.28, 2.78)]:
        arrow(axis, (x, upper), (x, lower), "1 to many", (.62, -.02))
    arrow(axis, (2.55, 2.365), (3.79, 2.365), "1 to many")
    arrow(axis, (7.45, 2.365), (6.2, 2.365), "1 to many")
    axis.text(5, .2, "Users and events connect through orders, order items and ticket types.",
              color=MUTED, ha="center", size=9)
    figure.savefig(EVIDENCE / "er-diagram.png", dpi=190)
    plt.close(figure)


def summarize():
    stats = json.loads((RESULTS / "cache_benchmark_summary.json").read_text())["measurements"]
    uncached, cached = stats["uncached"], stats["cached"]
    reduction = (1 - cached["median_ms"] / uncached["median_ms"]) * 100
    header = "| Metric | Without caching | Redis cache hit |\n|---|---:|---:|"
    rows = [f"| Requests | {uncached['count']} | {cached['count']} |"]
    for metric in ("min", "max", "mean", "median"):
        key = f"{metric}_ms"
        rows.append(f"| {metric.title()} | {uncached[key]:.2f} ms | {cached[key]:.2f} ms |")
    interpretation = (
        f"The median fell from {uncached['median_ms']:.2f} ms to {cached['median_ms']:.2f} ms "
        f"({reduction:.0f}% lower) for this run. Mean latency fell from "
        f"{uncached['mean_ms']:.2f} ms to {cached['mean_ms']:.2f} ms."
    )
    return "\n".join([header, *rows]), interpretation


def inline(text):
    return re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", escape(text))


def render_report(benchmark_table, interpretation):
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("Text", fontName="Helvetica", fontSize=10.8, leading=15,
                              spaceAfter=10, textColor=colors.HexColor(INK)))
    styles.add(ParagraphStyle("Caption", fontName="Helvetica-Oblique", fontSize=9,
                              leading=12, spaceAfter=12, textColor=colors.HexColor(MUTED)))
    styles.add(ParagraphStyle("Cell", parent=styles["Text"], fontSize=9, leading=12, spaceAfter=0))
    for style in ("Title", "Heading1", "Heading2", "Heading3"):
        styles[style].textColor = colors.HexColor(BLUE)
    styles["Title"].fontSize = 30
    styles["Title"].leading = 34
    styles["Heading1"].spaceBefore = 13
    styles["Heading2"].spaceBefore = 14
    styles["Code"].fontSize = 8
    source = (DOCS / "course_project_report.md").read_text()
    source = source.replace("{{benchmark_table}}", benchmark_table).replace(
        "{{benchmark_interpretation}}", interpretation
    )
    story = []
    for block in re.split(r"\n\s*\n", source.strip()):
        if block == "<!-- pagebreak -->":
            story.append(PageBreak())
        elif block.startswith("#"):
            level = len(block) - len(block.lstrip("#"))
            style = {1: "Title", 2: "Heading2", 3: "Heading1", 4: "Heading2"}[level]
            story.append(Paragraph(inline(block[level:].strip()), styles[style]))
        elif block.startswith("!["):
            label, name = re.fullmatch(r"!\[(.*)\]\((.*)\)", block).groups()
            image_path = DOCS / name
            with Image.open(image_path) as image:
                ratio = image.width / image.height
            max_height = 215 if "cache_benchmark" in name else 305
            width = min(480, max_height * ratio)
            story.extend([PDFImage(str(image_path), width=width, height=width / ratio),
                          Paragraph(inline(label), styles["Caption"])])
        elif block.startswith("|"):
            rows = [
                [Paragraph(inline(cell.strip()), styles["Cell"]) for cell in line.strip("|").split("|")]
                for i, line in enumerate(block.splitlines()) if i != 1
            ]
            scale = [65, 175, 250] if len(rows[0]) == 3 else [110, 380]
            table = Table(rows, colWidths=scale, repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(PALE)),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f9fd")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LINEBELOW", (0, 0), (-1, 0), .5, colors.HexColor("#b1c2dc")),
            ]))
            story.extend([table, Spacer(1, 10)])
        elif block.startswith("```"):
            story.extend([Preformatted("\n".join(block.splitlines()[1:-1]), styles["Code"]), Spacer(1, 10)])
        elif re.match(r"^\d+\. ", block):
            story.extend(Paragraph(inline(line), styles["Text"]) for line in block.splitlines())
        else:
            story.append(Paragraph(inline(block.replace("\n", " ")), styles["Text"]))

    def footer(canvas, document):
        canvas.setStrokeColor(colors.HexColor("#c8d5e8"))
        canvas.line(55, 47, 557, 47)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(55, 32, "CSUN  /  Event & Ticketing Platform")
        canvas.drawRightString(557, 32, str(document.page))

    output = SimpleDocTemplate(str(DOCS / "course_project_report.pdf"), pagesize=letter,
                               leftMargin=55, rightMargin=55, topMargin=52, bottomMargin=60,
                               title="Event & Ticketing Platform", subject="CSUN Course Project")
    output.build(story, onFirstPage=footer, onLaterPages=footer)


def render_slides(interpretation):
    deck = Presentation()
    deck.slide_width = Inches(13.333)
    deck.slide_height = Inches(7.5)

    def color(hex_value):
        return RGBColor.from_string(hex_value.lstrip("#").upper())

    def text(slide, value, x, y, width, height, size, *, bold=False, ink=INK):
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(width), Inches(height))
        frame = box.text_frame
        frame.word_wrap = True
        for index, line in enumerate(value.split("\n")):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = line
            paragraph.font.name = "Aptos"
            paragraph.font.size = Pt(size)
            paragraph.font.bold = bold
            paragraph.font.color.rgb = color(ink)
            paragraph.space_after = Pt(11)

    def add(title, lines, notes, *, image=None, split=None, title_slide=False):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = color("#f4f7fc" if title_slide else "#ffffff")
        text(slide, title, .68, .56, 12.0, 1.25, 43 if title_slide else 35, bold=True, ink=BLUE)
        if split:
            midpoint = len(lines) // 2
            text(slide, "\n".join(lines[:midpoint]), .78, 1.8, 5.85, 5.0, 23)
            text(slide, "\n".join(lines[midpoint:]), 6.7, 1.8, 5.85, 5.0, 23)
        elif image:
            text(slide, "\n".join(lines), .78, 1.78, 4.2, 4.8, 23)
            with Image.open(image) as file:
                ratio = file.width / file.height
            width = min(7.4, 5.05 * ratio)
            slide.shapes.add_picture(str(image), Inches(5.35 + (7.4 - width) / 2),
                                     Inches(1.62 + (5.05 - width / ratio) / 2), width=Inches(width))
        else:
            text(slide, "\n".join(lines), .82, 1.9, 11.55, 4.75, 27)
        text(slide, f"CSUN  /  Course Project     ·     {len(deck.slides):02d}", .72, 6.97, 11, .38, 12, ink=MUTED)
        slide.notes_slide.notes_text_frame.text = notes

    add("Event & Ticketing Platform",
        ["One platform for event discovery, booking and reviews", "Three stores for three workloads"],
        "0:00–1:00. Introduce the problem. Customers need an accurate checkout and rich event detail during demand bursts. Administrators need support for listings and reporting.",
        title_slide=True)
    add("What customers and organizers do",
        ["Customers browse, purchase tickets, see past orders, review events, and explore trending.",
         "Administrators publish events, configure ticket types, and track inventory, sales and engagement."],
        "1:00–2:00. Explain the six event categories and the seeded development data.")
    add("System architecture",
        ["PostgreSQL owns transaction records.", "MongoDB stores flexible event content.", "Redis caches and ranks views."],
        "2:00–3:30. Explain why a relational transaction is a distinct boundary. Trace a detail request from the browser to the three stores.",
        image=EVIDENCE / "architecture.png")
    add("Relational model",
        ["Seven entities with primary and foreign keys.", "Order items connect users to events and preserve purchase prices."],
        "3:30–5:00. Point to the user–order–item–ticket type–event path and explain the foreign key and capacity constraints.",
        image=EVIDENCE / "er-diagram.png")
    add("Eight SQL queries",
        ["SQL-1  Events at a venue", "SQL-2  User’s purchased tickets", "SQL-3  Tickets sold per event",
         "SQL-4  Remaining event inventory", "SQL-5  Event revenue", "SQL-6  Top ticket buyers",
         "SQL-7  Events above ticket threshold", "SQL-8  Monthly revenue"],
        "5:00–7:00. Run the SQL script. Show SQL-2’s join path and explain why SQL-5 uses historical unit prices.", split=True)
    add("Flexible documents and eight MongoDB reads",
        ["M-1  AI-tagged events", "M-2  Projected conference details", "M-3  Speaker name via dot notation",
         "M-4  Any review at least four stars", "M-5  One speaker matches both terms",
         "M-6  Concert genre and age filter", "M-7  One review satisfies both terms", "M-8  Workshop session in Lab A"],
        "7:00–9:00. Show varied document shapes, run all reads and the temporary CRUD demo, and explain how $elemMatch binds conditions to one nested element.", split=True)
    add("Cold request and warm request",
        ["MISS  Read SQL and MongoDB, then cache combined JSON for 60 seconds.",
         "HIT  Serve cached JSON and skip both database reads.",
         "Each valid view increments the Redis sorted set."],
        "9:00–11:00. Run the Redis proof and show the TTL and view score delta; identify the primary-store reads and Redis write in the log.")
    add("Live browser workflows",
        ["Buyer  Purchase a ticket, open history, and submit a review.",
         "Admin  Inspect ticket inventory, revenue, reviews and top views."],
        "11:00–15:00. Sign in as buyer and purchase, verify inventory, review and view trending. Sign in as admin to show event and ticket management; use the screenshots if necessary.",
        image=EVIDENCE / "event-detail.png")
    add("One PostgreSQL transaction",
        ["Lock event and ticket rows, validate availability, then write order, items, inventory and payment.",
         "A decline rolls back the flushed writes. One of two competing requests wins the last ticket."],
        "15:00–17:00. Request more tickets than available. Show the declined-payment and last-ticket test output, then explain post-commit cache invalidation.")
    add("Measured cache latency",
        ["20 uncached and 20 verified hits.", interpretation],
        "17:00–18:30. Explain warmups, alternating order and common trending writes. Discuss the gap between local timing and production results.",
        image=RESULTS / "cache_benchmark.png")
    add("Design choices and lessons",
        ["PostgreSQL could host the whole application with JSONB and SQL rankings.",
         "Specialized stores simplify flexible reads and rankings but add invalidation and recovery work.",
         "A short TTL bounds stale reads. Purchases validate against current SQL inventory."],
        "18:30–20:00. Summarize benefits and limits, including partial failure, cache staleness and single-store tradeoffs. Leave approximately five minutes for questions.")
    deck.save(DOCS / "course_project_presentation.pptx")


if __name__ == "__main__":
    save_diagrams()
    benchmark_table, interpretation = summarize()
    render_report(benchmark_table, interpretation)
    render_slides(interpretation)
