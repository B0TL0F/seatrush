"""Page layout and building blocks for the SeatRush guide (reportlab)."""
import glob
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, Image, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Preformatted, Spacer, Table, TableStyle, KeepTogether)

DOCS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIAGRAMS = os.path.join(DOCS, "diagrams")
NAVY = colors.HexColor("#14325C")
ORANGE = colors.HexColor("#E8590C")
M = 45
W = A4[0] - 2 * M

B = ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=13, spaceAfter=4)
C = ParagraphStyle("c", parent=B, spaceAfter=0, fontSize=9, leading=12)
TH = ParagraphStyle("th", parent=C, fontName="Helvetica-Bold", textColor=colors.white)
H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=NAVY, spaceAfter=8)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=5)
SMALL = ParagraphStyle("s", parent=B, fontSize=8, leading=10, textColor=colors.HexColor("#5A6372"))
CODE = ParagraphStyle("code", fontName="Courier", fontSize=7.8, leading=10.2)

story = []


def p(t): story.append(Paragraph(t, B))
def small(t): story.append(Paragraph(t, SMALL))
def h2(t): story.append(CondPageBreak(120)); story.append(Paragraph(t, H2))
def br(): story.append(PageBreak())


def box(t, fill, edge):
    tb = Table([[Paragraph(t, C)]], colWidths=[W])
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(fill)),
                            ("BOX", (0, 0), (-1, -1), .7, colors.HexColor(edge)),
                            ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.extend([Spacer(1, 4), tb, Spacer(1, 6)])


def why(t): box(f"<b>How it works:</b> {t}", "#EAF2FC", "#5B87C5")
def warn(t): box(f"<b>Watch out:</b> {t}", "#FDEEE9", "#D9775B")
def say(t): box(f"<i><b>Say it in an interview:</b> {t}</i>", "#EAF6EC", "#3E8E55")
def cost(t): box(f"<b>Cost:</b> {t}", "#FFF6DB", "#D9A520")


def code(t):
    tb = Table([[Preformatted(t.strip("\n"), CODE)]], colWidths=[W])
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F2F3F5")),
                            ("BOX", (0, 0), (-1, -1), .5, colors.HexColor("#C9CDD3")),
                            ("LEFTPADDING", (0, 0), (-1, -1), 7)]))
    story.extend([tb, Spacer(1, 6)])


def table(rows, widths, keep=False):
    data = [[Paragraph(str(c), TH if i == 0 else C) for c in r] for i, r in enumerate(rows)]
    tb = Table(data, colWidths=[W * w for w in widths], repeatRows=1)
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY),
                            ("GRID", (0, 0), (-1, -1), .5, colors.HexColor("#D5D9E0")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F8FB")])]))
    story.extend([KeepTogether(tb) if keep else tb, Spacer(1, 6)])


def steps(title, rows):
    """rows: (do this, what it means)."""
    h2(title)
    table([["#", "Do this", "What it means"]] + [[i + 1, a, b] for i, (a, b) in enumerate(rows)], [.05, .52, .43])


def checks(items):
    h2("Check it worked")
    table([["Run or look at", "You should see"]] + [list(i) for i in items], [.55, .45])


def done(t):
    box(f"<b>Done when:</b> {t} Then tell Claude <b>\"Phase N done\"</b> with anything that went differently.",
        "#F4F6FA", "#8A97AE")


def diagram(n, height=None):
    files = glob.glob(os.path.join(DIAGRAMS, f"{n:02d}-*.drawio.png"))
    if not files:
        return
    f = files[0]
    iw, ih = ImageReader(f).getSize()
    w = W
    h = w * ih / iw
    story.append(Image(f, width=w, height=h))
    small(f"Diagram: docs/diagrams/{os.path.basename(f)} (open it for full size). "
          "Orange outline = this phase, faded = later phases.")


def phase(n, title, goal, time, learn):
    br()
    story.append(Paragraph(f"Phase {n}: {title}", H1))
    p(f"<b>Goal:</b> {goal}")
    p(f"<b>Time:</b> {time}")
    box(f"<b>What you will learn:</b> {learn}", "#F4F6FA", "#8A97AE")
    diagram(n)


def landscape_diagram(f, title):
    """A full landscape page with one diagram."""
    story.append(NextPageTemplate("land"))
    br()
    story.append(Paragraph(title, H1))
    lw, lh = landscape(A4)
    iw, ih = ImageReader(f).getSize()
    w = lw - 2 * M
    h = w * ih / iw
    story.append(Image(f, width=w, height=h))
    story.append(NextPageTemplate("port"))


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#5A6372"))
    pw, _ = canvas._pagesize
    canvas.drawString(M, 22, "SeatRush Azure Setup Guide")
    canvas.drawRightString(pw - M, 22, f"Page {doc.page}")
    canvas.setStrokeColor(ORANGE)
    canvas.setLineWidth(2)
    canvas.line(M, canvas._pagesize[1] - 28, pw - M, canvas._pagesize[1] - 28)
    canvas.restoreState()


def build(out):
    doc = BaseDocTemplate(out, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=40, bottomMargin=40,
                          title="SeatRush Azure Setup Guide", author="SeatRush")
    pw, ph = A4
    lw, lh = landscape(A4)
    doc.addPageTemplates([
        PageTemplate("port", [Frame(M, 36, pw - 2 * M, ph - 76, id="p")], onPage=footer, pagesize=A4),
        PageTemplate("land", [Frame(M, 36, lw - 2 * M, lh - 76, id="l")], onPage=footer, pagesize=landscape(A4)),
    ])
    doc.build(story)
