"""
Native PowerPoint Vector Figure Builder (Figs. 1, 2, 3).
Produces editable .pptx masters (exact 6.50 in = 468.0 pt width, Times New Roman)
and exports them cleanly to vector PDF via LibreOffice Impress headless.
"""
import os
import shutil
import subprocess
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.xmlchemy import OxmlElement

from pathlib import Path
OUT_DIR = str(Path(__file__).resolve().parent)
PDF_DIR = os.path.join(OUT_DIR, "pdf")
os.makedirs(PDF_DIR, exist_ok=True)
SOFFICE = os.environ.get("SOFFICE_BIN", shutil.which("soffice") or "/Applications/LibreOffice.app/Contents/MacOS/soffice")
SCENE_PNG = os.path.join(OUT_DIR, "fig1a_scene.png")

# P1 Classic Elsevier OR Palette (identical to Figs. 4-7)
NAVY = RGBColor(0x1B, 0x34, 0x57)
SLATE = RGBColor(0x40, 0x48, 0x52)
OCHRE = RGBColor(0xBF, 0x84, 0x2F)
TEAL = RGBColor(0x29, 0x89, 0x81)
CRIMSON = RGBColor(0xA6, 0x4A, 0x59)
INK = RGBColor(0x20, 0x21, 0x24)
MUTED = RGBColor(0x5F, 0x67, 0x70)
BORDER = RGBColor(0xB8, 0xC2, 0xCC)
BG_NAVY = RGBColor(0xEB, 0xF0, 0xF6)
BG_SLATE = RGBColor(0xF3, 0xF5, 0xF7)
BG_OCHRE = RGBColor(0xFB, 0xF3, 0xE4)
BG_TEAL = RGBColor(0xE8, 0xF4, 0xF2)
BG_CRIMSON = RGBColor(0xFA, 0xEC, 0xEE)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT_NAME = "Times New Roman"


def new_deck(height_in):
    prs = Presentation()
    prs.slide_width = Inches(6.50)
    prs.slide_height = Inches(height_in)
    blank_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank_layout)
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = WHITE
    return prs, slide


def disable_shadow(shape):
    shape.shadow.inherit = False
    spPr = shape._element.spPr
    effectLst = spPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}effectLst")
    if effectLst is not None:
        spPr.remove(effectLst)
    spPr.append(OxmlElement("a:effectLst"))
    # Zero out theme effectRef so LibreOffice Impress never adds drop shadows
    style = shape._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
    if style is not None:
        eff = style.find("{http://schemas.openxmlformats.org/drawingml/2006/main}effectRef")
        if eff is not None:
            eff.set("idx", "0")


def set_line_dash(shape, dash_val):
    """dash_val: 'dash', 'sysDot', 'dashDot', 'solid'."""
    ln = shape.line._get_or_add_ln()
    prst = OxmlElement("a:prstDash")
    prst.set("val", dash_val)
    ln.append(prst)


def set_arrow(connector, tail=True, head=False, size="med"):
    """Attach clean triangular arrowhead to connector."""
    ln = connector.line._get_or_add_ln()
    if tail:
        t = OxmlElement("a:tailEnd")
        t.set("type", "triangle")
        t.set("w", size)
        t.set("len", size)
        ln.append(t)
    if head:
        h = OxmlElement("a:headEnd")
        h.set("type", "triangle")
        h.set("w", size)
        h.set("len", size)
        ln.append(h)


def add_text(slide, x, y, w, h, lines, size=8.0, bold=False, italic=False,
             color=INK, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE,
             margin=(0.02, 0.02, 0.01, 0.01)):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(margin[0])
    tf.margin_right = Inches(margin[1])
    tf.margin_top = Inches(margin[2])
    tf.margin_bottom = Inches(margin[3])
    if isinstance(lines, str):
        lines = [lines]
    for idx, spec in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_before = Pt(0)
        p.space_after = Pt(0)
        if isinstance(spec, str):
            r = p.add_run()
            r.text = spec
            r.font.name = FONT_NAME
            r.font.size = Pt(size)
            r.font.bold = bold
            r.font.italic = italic
            r.font.color.rgb = color
        else:
            # list of run dicts: [{"text":..., "bold":..., "italic":..., "color":..., "size":...}]
            for rd in spec:
                r = p.add_run()
                r.text = rd["text"]
                r.font.name = FONT_NAME
                r.font.size = Pt(rd.get("size", size))
                r.font.bold = rd.get("bold", bold)
                r.font.italic = rd.get("italic", italic)
                r.font.color.rgb = rd.get("color", color)
    return tb


def add_box(slide, x, y, w, h, lines=None, fill=WHITE, edge=SLATE, lw=0.75,
            shape_type=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08, dash=None,
            size=8.0, bold=False, color=INK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
            margin=(0.04, 0.04, 0.02, 0.02)):
    sh = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    disable_shadow(sh)
    if shape_type == MSO_SHAPE.ROUNDED_RECTANGLE and len(sh.adjustments) > 0:
        sh.adjustments[0] = radius
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid()
        sh.fill.fore_color.rgb = fill
    if edge is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = edge
        sh.line.width = Pt(lw)
        if dash:
            set_line_dash(sh, dash)
    if lines is not None:
        tf = sh.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = valign
        tf.margin_left = Inches(margin[0])
        tf.margin_right = Inches(margin[1])
        tf.margin_top = Inches(margin[2])
        tf.margin_bottom = Inches(margin[3])
        if isinstance(lines, str):
            lines = [lines]
        for idx, spec in enumerate(lines):
            p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
            p.alignment = align
            p.space_before = Pt(0)
            p.space_after = Pt(0)
            if isinstance(spec, str):
                r = p.add_run()
                r.text = spec
                r.font.name = FONT_NAME
                r.font.size = Pt(size)
                r.font.bold = bold
                r.font.color.rgb = color
            else:
                for rd in spec:
                    r = p.add_run()
                    r.text = rd["text"]
                    r.font.name = FONT_NAME
                    r.font.size = Pt(rd.get("size", size))
                    r.font.bold = rd.get("bold", bold)
                    r.font.italic = rd.get("italic", False)
                    r.font.color.rgb = rd.get("color", color)
    return sh


def add_line(slide, x1, y1, x2, y2, color=SLATE, lw=0.85, arrow_end=False, arrow_start=False, dash=None, arrow_size="sm"):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    disable_shadow(c)
    c.line.color.rgb = color
    c.line.width = Pt(lw)
    if dash:
        set_line_dash(c, dash)
    if arrow_end or arrow_start:
        set_arrow(c, tail=arrow_end, head=arrow_start, size=arrow_size)
    return c


def add_polyline_arrow(slide, pts, color=SLATE, lw=0.80, dash=None, arrow_end=True, arrow_size="sm"):
    """Draw orthogonal routed arrow from sequence of (x, y) inch points."""
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        is_last = (i == len(pts) - 2)
        add_line(slide, x1, y1, x2, y2, color=color, lw=lw, dash=dash,
                 arrow_end=(arrow_end and is_last), arrow_size=arrow_size)


def export_pdf_and_png(pptx_path, pdf_stem):
    subprocess.run(
        [SOFFICE, "--headless", "--convert-to", "pdf:impress_pdf_Export", "--outdir", PDF_DIR, pptx_path],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    generated_pdf = os.path.join(PDF_DIR, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf")
    target_pdf = os.path.join(PDF_DIR, f"{pdf_stem}.pdf")
    if generated_pdf != target_pdf:
        os.replace(generated_pdf, target_pdf)
    print(f"Exported {target_pdf}")


# ==============================================================================
# FIG. 1 (Option 1A): Blender 3D Studio Scene + Native PPTX Theorem 1(a) Mechanism
# ==============================================================================
def build_fig1():
    prs, slide = new_deck(2.42)

    # Panel Titles (9 pt bold Times New Roman, 0-based slot h = 0 for H = 1)
    add_text(slide, 0.08, 0.04, 2.95, 0.22, [
        [{"text": "(a) Synchronized mission (single slot ", "bold": True},
         {"text": "h", "bold": True, "italic": True},
         {"text": " = 0)", "bold": True}],
    ], size=9.0, color=INK)
    add_text(slide, 3.16, 0.04, 3.26, 0.22, "(b) Eligibility path and physical-copy costs (Theorem 1a)",
             size=9.0, bold=True, color=INK)

    # Subtle vertical divider between panels
    add_line(slide, 3.06, 0.08, 3.06, 2.34, color=BORDER, lw=0.55)

    # --- Panel (a): Embed Blender 3D Scene (1800 x 1240 => aspect 1.4516) ---
    # Width 2.84 in -> Height 1.956 in placed cleanly at (0.10, 0.34)
    slide.shapes.add_picture(SCENE_PNG, Inches(0.10), Inches(0.36), width=Inches(2.84))

    # Crisp minimal callouts over white margins of Blender scene (zero silhouette overlap!)
    # Top bracket "Same slot h = 1" spanning both stations
    add_line(slide, 1.00, 0.36, 2.52, 0.36, color=NAVY, lw=0.65)
    add_line(slide, 1.00, 0.36, 1.00, 0.42, color=NAVY, lw=0.65)
    add_line(slide, 2.52, 0.36, 2.52, 0.42, color=NAVY, lw=0.65)
    add_box(slide, 1.38, 0.26, 0.76, 0.19, "Same slot", fill=WHITE, edge=None, size=8.0, bold=True, color=NAVY, margin=(0.01,0.01,0.0,0.0))

    # Station labels with crisp leader stubs
    add_text(slide, 0.10, 0.43, 0.94, 0.34, [
        [{"text": "Station ", "bold": True}, {"text": "u", "bold": True, "italic": True}],
        [{"text": "needs ", "color": MUTED}, {"text": "p", "bold": True, "italic": True, "color": NAVY}],
    ], size=8.0, color=INK)
    add_line(slide, 0.88, 0.60, 1.12, 0.68, color=SLATE, lw=0.55)

    add_text(slide, 2.02, 0.43, 1.00, 0.34, [
        [{"text": "Station ", "bold": True}, {"text": "v", "bold": True, "italic": True}],
        [{"text": "needs ", "color": MUTED}, {"text": "p", "bold": True, "italic": True, "color": NAVY}, {"text": " or ", "color": MUTED}, {"text": "q", "bold": True, "italic": True, "color": TEAL}],
    ], size=8.0, align=PP_ALIGN.RIGHT, color=INK)
    add_line(slide, 2.45, 0.78, 2.34, 0.98, color=SLATE, lw=0.55)

    # Robot copy labels positioned cleanly beneath each robot in open white floor space
    add_text(slide, 0.08, 1.56, 0.88, 0.34, [
        [{"text": "p₁", "bold": True, "color": NAVY}],
        [{"text": "fee = 0", "color": MUTED}],
    ], size=8.0, align=PP_ALIGN.CENTER)

    add_text(slide, 0.78, 1.94, 0.88, 0.34, [
        [{"text": "p₂", "bold": True, "color": OCHRE}],
        [{"text": "fee = K", "color": OCHRE, "bold": True}],
    ], size=8.0, align=PP_ALIGN.CENTER)

    add_text(slide, 1.88, 1.98, 0.95, 0.34, [
        [{"text": "q₁", "bold": True, "color": TEAL}],
        [{"text": "fee = 1", "color": TEAL, "bold": True}],
    ], size=8.0, align=PP_ALIGN.CENTER)

    # --- Panel (b) Top: Crisp Undirected Bipartite Eligibility Path u — p — v — q ---
    add_text(slide, 3.18, 0.28, 3.20, 0.18, "Eligibility graph (tasks = squares, profiles = circles):",
             size=8.0, color=MUTED)

    cy = 0.67
    xs = [3.50, 4.35, 5.20, 6.05]
    # Undirected edges first (behind nodes)
    add_line(slide, xs[0] + 0.16, cy, xs[1] - 0.16, cy, color=SLATE, lw=0.90)
    add_line(slide, xs[1] + 0.16, cy, xs[2] - 0.16, cy, color=SLATE, lw=0.90)
    add_line(slide, xs[2] + 0.16, cy, xs[3] - 0.16, cy, color=SLATE, lw=0.90)

    # Nodes: u (square), p (circle), v (square), q (circle)
    add_box(slide, xs[0] - 0.16, cy - 0.16, 0.32, 0.32, [[{"text": "u", "bold": True, "italic": True}]],
            fill=BG_SLATE, edge=SLATE, lw=0.85, shape_type=MSO_SHAPE.RECTANGLE, size=8.5, color=INK)
    add_box(slide, xs[1] - 0.16, cy - 0.16, 0.32, 0.32, [[{"text": "p", "bold": True, "italic": True, "color": WHITE}]],
            fill=NAVY, edge=NAVY, lw=0.85, shape_type=MSO_SHAPE.OVAL, size=8.5)
    add_box(slide, xs[2] - 0.16, cy - 0.16, 0.32, 0.32, [[{"text": "v", "bold": True, "italic": True}]],
            fill=BG_SLATE, edge=SLATE, lw=0.85, shape_type=MSO_SHAPE.RECTANGLE, size=8.5, color=INK)
    add_box(slide, xs[3] - 0.16, cy - 0.16, 0.32, 0.32, [[{"text": "q", "bold": True, "italic": True, "color": WHITE}]],
            fill=TEAL, edge=TEAL, lw=0.85, shape_type=MSO_SHAPE.OVAL, size=8.5)

    # Micro annotations under profiles
    add_text(slide, xs[1] - 0.38, 0.85, 0.76, 0.16, "2 copies", size=8.0, color=NAVY, align=PP_ALIGN.CENTER)
    add_text(slide, xs[3] - 0.38, 0.85, 0.76, 0.16, "1 copy", size=8.0, color=TEAL, align=PP_ALIGN.CENTER)

    # --- Panel (b) Bottom: Side-by-Side Physical-Copy Occupancy Table ---
    tx, ty = 3.18, 1.07
    col_ws = [1.14, 1.04, 1.04]
    row_hs = [0.24, 0.25, 0.25, 0.25, 0.27]

    # Header bar
    headers = ["Physical copy (fee)", "Team-first (v→p)", "Joint (v→q)"]
    hdr_colors = [INK, CRIMSON, NAVY]
    cx = tx
    for cw, htxt, hcol in zip(col_ws, headers, hdr_colors):
        add_box(slide, cx, ty, cw, row_hs[0], htxt, fill=BG_SLATE, edge=None,
                shape_type=MSO_SHAPE.RECTANGLE, size=8.0, bold=True, color=hcol, margin=(0.02,0.02,0.0,0.0))
        cx += cw
    add_line(slide, tx, ty, tx + sum(col_ws), ty, color=INK, lw=0.85)
    add_line(slide, tx, ty + row_hs[0], tx + sum(col_ws), ty + row_hs[0], color=SLATE, lw=0.65)

    # Data rows
    rows_data = [
        ("p₁  (fee = 0)", "u  (0)", "u  (0)", WHITE, WHITE, INK, INK),
        ("p₂  (fee = K)", "v  (K)", "—", BG_OCHRE, WHITE, OCHRE, MUTED),
        ("q₁  (fee = 1)", "—", "v  (1)", WHITE, BG_TEAL, MUTED, TEAL),
    ]
    ry = ty + row_hs[0]
    for idx, (c0, c1, c2, f1, f2, col1, col2) in enumerate(rows_data):
        rh = row_hs[idx + 1]
        add_box(slide, tx, ry, col_ws[0], rh, c0, fill=WHITE, edge=None,
                shape_type=MSO_SHAPE.RECTANGLE, size=8.0, color=INK, align=PP_ALIGN.LEFT, margin=(0.05,0.02,0.0,0.0))
        add_box(slide, tx + col_ws[0], ry, col_ws[1], rh, c1, fill=f1, edge=None,
                shape_type=MSO_SHAPE.RECTANGLE, size=8.0, bold=(f1 != WHITE), color=col1, margin=(0.02,0.02,0.0,0.0))
        add_box(slide, tx + col_ws[0] + col_ws[1], ry, col_ws[2], rh, c2, fill=f2, edge=None,
                shape_type=MSO_SHAPE.RECTANGLE, size=8.0, bold=(f2 != WHITE), color=col2, margin=(0.02,0.02,0.0,0.0))
        ry += rh
        add_line(slide, tx, ry, tx + sum(col_ws), ry, color=BORDER, lw=0.45)

    # Total row
    rh = row_hs[4]
    add_line(slide, tx, ry, tx + sum(col_ws), ry, color=SLATE, lw=0.65)
    add_box(slide, tx, ry, col_ws[0], rh, "Total cost (K > 1)", fill=WHITE, edge=None,
            shape_type=MSO_SHAPE.RECTANGLE, size=8.0, bold=True, color=INK, align=PP_ALIGN.LEFT, margin=(0.05,0.02,0.0,0.0))
    add_box(slide, tx + col_ws[0], ry, col_ws[1], rh, "Cost = K", fill=BG_CRIMSON, edge=None,
            shape_type=MSO_SHAPE.RECTANGLE, size=8.0, bold=True, color=CRIMSON, margin=(0.02,0.02,0.0,0.0))
    add_box(slide, tx + col_ws[0] + col_ws[1], ry, col_ws[2], rh, "Cost = 1", fill=BG_NAVY, edge=None,
            shape_type=MSO_SHAPE.RECTANGLE, size=8.0, bold=True, color=NAVY, margin=(0.02,0.02,0.0,0.0))
    add_line(slide, tx, ry + rh, tx + sum(col_ws), ry + rh, color=INK, lw=0.85)

    pptx_path = os.path.join(OUT_DIR, "fig1_scenario.pptx")
    prs.save(pptx_path)
    export_pdf_and_png(pptx_path, "fig1_scenario")


# ==============================================================================
# FIG. 2 (Option 2A): Exact Forest Pricing Kernel & Certified RF-B&P(1)+CC v2 Loop
# ==============================================================================
def build_fig2():
    prs, slide = new_deck(3.16)

    # Panel headers
    add_text(slide, 0.08, 0.05, 2.22, 0.22, "(a) Implicit-team forest pricing kernel",
             size=9.0, bold=True, color=INK)
    add_text(slide, 2.44, 0.05, 3.98, 0.22, "(b) Certified RF-B&P(1)+CC v2 node loop",
             size=9.0, bold=True, color=INK)
    add_line(slide, 2.36, 0.08, 2.36, 3.08, color=BORDER, lw=0.55)

    # --- Panel (a): Vertical Pricing Kernel (x in [0.10, 2.26]) ---
    px, pw = 0.14, 2.08
    # 1. Input block
    add_box(slide, px, 0.42, pw, 0.46, [
        [{"text": "Block tasks & private-skill", "bold": True}],
        [{"text": "signatures (implicit team menu)", "color": MUTED}],
    ], fill=BG_SLATE, edge=SLATE, lw=0.80, size=8.0)

    add_line(slide, px + pw / 2, 0.88, px + pw / 2, 1.08, color=NAVY, lw=0.90, arrow_end=True)

    # 2. Outer Pricing Core Domain
    add_box(slide, px, 1.08, pw, 1.12, None, fill=BG_NAVY, edge=NAVY, lw=0.85, radius=0.05)
    add_text(slide, px + 0.04, 1.12, pw - 0.08, 0.20, "Exact forest pricing DP (Theorems 5–6)",
             size=8.0, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
    add_text(slide, px + 0.06, 1.33, pw - 0.12, 0.30, "Reduced costs from duals, clique\nprices, and node seat bans",
             size=8.0, color=INK, align=PP_ALIGN.CENTER)
    # Level-1 dashed sub-band inside pricing core
    add_box(slide, px + 0.10, 1.68, pw - 0.20, 0.44, [
        [{"text": "Level-1 block (", "bold": True, "color": TEAL}, {"text": "τ ≤ 1", "bold": True, "italic": True, "color": TEAL}, {"text": " per block):", "bold": True, "color": TEAL}],
        [{"text": "condition on ≤1 deletion task", "color": INK}],
    ], fill=WHITE, edge=TEAL, lw=0.75, dash="dash", size=8.0)

    add_line(slide, px + pw / 2, 2.20, px + pw / 2, 2.40, color=NAVY, lw=0.90, arrow_end=True)

    # 3. Output Physical Schedule Column mini-table
    add_box(slide, px, 2.40, pw, 0.66, None, fill=WHITE, edge=NAVY, lw=0.80, radius=0.05)
    add_text(slide, px + 0.04, 2.42, pw - 0.08, 0.19, "Priced physical schedule column",
             size=8.0, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
    add_line(slide, px + 0.08, 2.62, px + pw - 0.08, 2.62, color=BORDER, lw=0.55)
    add_text(slide, px + 0.08, 2.65, pw - 0.16, 0.18, [
        [{"text": "Task   |   Slot ", "bold": True, "color": SLATE},
         {"text": "h", "bold": True, "italic": True, "color": SLATE},
         {"text": "   |   Named copy ", "bold": True, "color": SLATE},
         {"text": "r", "bold": True, "italic": True, "color": SLATE}],
    ], size=8.0, align=PP_ALIGN.CENTER)
    add_text(slide, px + 0.08, 2.83, pw - 0.16, 0.18, [
        [{"text": "u", "italic": True}, {"text": ", "}, {"text": "v", "italic": True},
         {"text": "  |  0 ≤ "}, {"text": "h", "italic": True}, {"text": " < "}, {"text": "H", "italic": True},
         {"text": "  |  p₁, q₁ (cost "}, {"text": "c", "italic": True}, {"text": ")"}],
    ], size=8.0, color=INK, align=PP_ALIGN.CENTER)

    # --- Panel (b): Certified Node Loop (x in [2.46, 6.40]) ---
    # Top outer return path sits cleanly BELOW panel title (y=0.40) with single-line badge!
    y_top = 0.62
    bh_top = 0.46
    rmp_x, rmp_w = 2.52, 1.04
    scl_x, scl_w = 3.74, 0.94
    prc_x, prc_w = 4.86, 1.28

    add_box(slide, rmp_x, y_top, rmp_w, bh_top, [
        [{"text": "Node RMP", "bold": True, "color": NAVY}],
        [{"text": "propose duals", "color": MUTED}],
    ], fill=BG_NAVY, edge=NAVY, lw=0.85, size=8.0)

    add_box(slide, scl_x, y_top, scl_w, bh_top, [
        [{"text": "Rationalize", "bold": True}],
        [{"text": "grid D = 252,000", "color": MUTED}],
    ], fill=BG_SLATE, edge=SLATE, lw=0.75, size=8.0)

    add_box(slide, prc_x, y_top, prc_w, bh_top, [
        [{"text": "Exact restricted", "bold": True, "color": WHITE}],
        [{"text": "block pricing", "bold": True, "color": WHITE}],
    ], fill=NAVY, edge=NAVY, lw=0.85, size=8.0)

    add_line(slide, rmp_x + rmp_w, y_top + bh_top / 2, scl_x, y_top + bh_top / 2, color=NAVY, lw=0.85, arrow_end=True)
    add_line(slide, scl_x + scl_w, y_top + bh_top / 2, prc_x, y_top + bh_top / 2, color=NAVY, lw=0.85, arrow_end=True)

    # Top outer return path: priced columns back to RMP (zero collision with panel title!)
    add_polyline_arrow(
        slide,
        [(prc_x + prc_w / 2, y_top), (prc_x + prc_w / 2, 0.42), (rmp_x + rmp_w / 2, 0.42), (rmp_x + rmp_w / 2, y_top)],
        color=TEAL, lw=0.85, arrow_end=True,
    )
    add_box(slide, 3.44, 0.31, 1.72, 0.20, "Negative-RC column → RMP", fill=WHITE, edge=None,
            size=8.0, bold=True, color=TEAL, margin=(0.01,0.01,0.0,0.0))

    # Downward arrow from Exact Pricing -> Certified Rational Lower Bound
    add_line(slide, prc_x + prc_w / 2, y_top + bh_top, prc_x + prc_w / 2, 1.28, color=NAVY, lw=0.90, arrow_end=True)
    add_box(slide, 4.74, 1.28, 1.50, 0.42, [
        [{"text": "Certified rational LB", "bold": True, "color": NAVY}],
        [{"text": "replayable dual certificate", "color": MUTED}],
    ], fill=WHITE, edge=NAVY, lw=0.85, size=8.0)

    # Arrow from Certified LB left into Seat-Conflict Branching
    add_line(slide, 4.74, 1.49, 4.52, 1.49, color=SLATE, lw=0.85, arrow_end=True)

    # Branching box (shifted slightly right so left feedback arrow has clean vertical lane!)
    add_box(slide, 2.98, 1.26, 1.54, 0.46, [
        [{"text": "Seat conflict on (", "bold": True, "color": CRIMSON},
         {"text": "r", "bold": True, "italic": True, "color": CRIMSON},
         {"text": ", ", "bold": True, "color": CRIMSON},
         {"text": "h", "bold": True, "italic": True, "color": CRIMSON},
         {"text": ")", "bold": True, "color": CRIMSON}],
        [{"text": "forbid block A  |  forbid block B", "color": INK}],
    ], fill=BG_CRIMSON, edge=CRIMSON, lw=0.80, size=8.0)

    # Refinement box directly below Branching box
    add_line(slide, 3.75, 1.72, 3.75, 1.88, color=OCHRE, lw=0.85, arrow_end=True)
    add_box(slide, 2.90, 1.88, 1.72, 0.44, [
        [{"text": "Row refinement & cuts", "bold": True, "color": OCHRE}],
        [{"text": "disaggregate (", "color": INK}, {"text": "r", "italic": True, "color": INK},
         {"text": ",", "color": INK}, {"text": "h", "italic": True, "color": INK},
         {"text": ") + clique cuts", "color": INK}],
    ], fill=BG_OCHRE, edge=OCHRE, lw=0.80, size=8.0)

    # Outer left feedback arrow from Refinement back up to Node RMP (clean lane x=2.52!)
    add_polyline_arrow(
        slide,
        [(2.90, 2.10), (2.52, 2.10), (2.52, 1.08)],
        color=OCHRE, lw=0.85, arrow_end=True,
    )
    add_text(slide, 2.56, 1.38, 0.40, 0.36, "child\nnode", size=8.0, bold=True, color=OCHRE, align=PP_ALIGN.LEFT)

    # Downward arrow from Certified LB -> Dual Certificate Evaluation Footer (generous gap above badges!)
    add_line(slide, 5.50, 1.70, 5.50, 2.48, color=NAVY, lw=0.85, arrow_end=True)
    add_text(slide, 5.56, 1.92, 0.84, 0.34, "evaluate\nnode closure", size=8.0, color=MUTED, align=PP_ALIGN.LEFT)

    # Clean teal branch at y=2.39 (0.07 in BELOW Row refinement bottom at 2.32, zero grazing!)
    add_polyline_arrow(
        slide,
        [(5.50, 2.39), (3.44, 2.39), (3.44, 2.48)],
        color=TEAL, lw=0.80, arrow_end=True,
    )

    # Bottom dual non-mutually-exclusive certificate badges
    add_box(slide, 2.48, 2.48, 1.92, 0.58, [
        [{"text": "child_lp_closed", "bold": True, "color": TEAL}],
        [{"text": "node primal mix or integer", "color": INK}],
        [{"text": "matches rational dual LB", "color": MUTED}],
    ], fill=BG_TEAL, edge=TEAL, lw=0.80, size=8.0, margin=(0.03,0.03,0.01,0.01))

    add_box(slide, 4.48, 2.48, 1.92, 0.58, [
        [{"text": "child_fathomed_ub", "bold": True, "color": NAVY}],
        [{"text": "⌈valid rational LB⌉ ≥ global UB", "color": INK}],
        [{"text": "(both flags may hold jointly)", "color": MUTED}],
    ], fill=BG_NAVY, edge=NAVY, lw=0.80, size=8.0, margin=(0.03,0.03,0.01,0.01))

    pptx_path = os.path.join(OUT_DIR, "fig2_architecture.pptx")
    prs.save(pptx_path)
    export_pdf_and_png(pptx_path, "fig2_architecture")


# ==============================================================================
# FIG. 3 (Option 3A): Dual-Mode Operational Resilience (Shared Event Axis)
# ==============================================================================
def build_fig3():
    prs, slide = new_deck(2.68)

    # Shared vertical event-alignment line (Failure occurs at x = 2.82 in)
    x_fail = 2.82
    add_line(slide, x_fail, 0.26, x_fail, 2.34, color=CRIMSON, lw=0.85, dash="dash")
    add_box(slide, x_fail - 0.56, 0.04, 1.12, 0.22, "×  Failure event", fill=BG_CRIMSON, edge=CRIMSON,
            lw=0.70, radius=0.10, size=8.0, bold=True, color=CRIMSON, margin=(0.02,0.02,0.0,0.0))

    # --- TOP LANE: REACTIVE INCREMENTAL REPAIR (Theorem 11) ---
    y1 = 0.42
    h1 = 0.56
    add_box(slide, 0.08, y1, 0.86, h1, [
        [{"text": "Reactive", "bold": True, "color": NAVY}],
        [{"text": "(Theorem 11)", "color": MUTED}],
    ], fill=BG_NAVY, edge=NAVY, lw=0.80, size=8.0)

    add_box(slide, 1.06, y1 + 0.04, 1.48, h1 - 0.08, [
        [{"text": "Active forest schedule", "bold": True}],
        [{"text": "cached tree DP tables", "color": MUTED}],
    ], fill=BG_SLATE, edge=SLATE, lw=0.75, size=8.0)

    add_line(slide, 2.54, y1 + h1 / 2, 3.06, y1 + h1 / 2, color=NAVY, lw=0.90, arrow_end=True)

    add_box(slide, x_fail - 0.11, y1 + h1 / 2 - 0.11, 0.22, 0.22, "×", fill=WHITE, edge=CRIMSON,
            lw=0.85, shape_type=MSO_SHAPE.OVAL, size=8.5, bold=True, color=CRIMSON, margin=(0,0,0,0))

    add_box(slide, 3.06, y1 + 0.04, 1.56, h1 - 0.08, [
        [{"text": "Ancestor-path refresh", "bold": True, "color": NAVY}],
        [{"text": "local DP + root merge", "color": MUTED}],
    ], fill=BG_NAVY, edge=NAVY, lw=0.80, size=8.0)

    add_line(slide, 4.62, y1 + h1 / 2, 4.78, y1 + h1 / 2, color=NAVY, lw=0.90, arrow_end=True)

    add_box(slide, 4.78, y1 + 0.04, 1.62, h1 - 0.08, [
        [{"text": "Exact re-opt. schedule", "bold": True, "color": TEAL}],
        [{"text": "slot & team may change", "color": INK}],
    ], fill=BG_TEAL, edge=TEAL, lw=0.80, size=8.0)

    add_text(slide, 4.30, y1 + h1 + 0.03, 2.12, 0.18, "Suite D repair kernel med.: 0.65 ms",
             size=8.0, bold=True, color=NAVY, align=PP_ALIGN.RIGHT)

    # Horizontal divider with generous vertical breathing room
    add_line(slide, 0.08, 1.24, 6.40, 1.24, color=BORDER, lw=0.55)

    # --- BOTTOM LANE: PROACTIVE GAMMA-ROBUSTNESS (Theorems 12-15) ---
    y2 = 1.58
    h2 = 0.58
    add_box(slide, 0.08, y2, 0.86, h2, [
        [{"text": "Proactive", "bold": True, "color": OCHRE}],
        [{"text": "(Thms. 12–15)", "color": MUTED}],
    ], fill=BG_OCHRE, edge=OCHRE, lw=0.80, size=8.0)

    # Crisp single-line Pre-Commitment label cleanly ABOVE amber bracket (zero wrap/collision!)
    add_text(slide, 0.86, 1.31, 1.88, 0.18, "Pre-commit: fix slots & profiles",
             size=8.0, bold=True, color=OCHRE, align=PP_ALIGN.CENTER)
    add_line(slide, 1.06, 1.51, 2.54, 1.51, color=OCHRE, lw=0.85)
    add_line(slide, 1.06, 1.51, 1.06, 1.57, color=OCHRE, lw=0.85)
    add_line(slide, 2.54, 1.51, 2.54, 1.57, color=OCHRE, lw=0.85)

    add_box(slide, 1.06, y2 + 0.04, 1.48, h2 - 0.08, [
        [{"text": "Committed schedule", "bold": True}],
        [{"text": "slots h & profile teams fixed", "color": MUTED}],
    ], fill=BG_OCHRE, edge=OCHRE, lw=0.80, size=8.0)

    add_line(slide, 2.54, y2 + h2 / 2, 3.06, y2 + h2 / 2, color=OCHRE, lw=0.90, arrow_end=True)

    add_box(slide, x_fail - 0.11, y2 + h2 / 2 - 0.11, 0.22, 0.22, "×", fill=WHITE, edge=CRIMSON,
            lw=0.85, shape_type=MSO_SHAPE.OVAL, size=8.5, bold=True, color=CRIMSON, margin=(0,0,0,0))

    # Persistent failure persistence bracket cleanly aligned at y=1.51
    add_text(slide, 3.04, 1.31, 3.38, 0.18, "Same persistent failure set F (|F| ≤ Γ) holds across horizon",
             size=8.0, bold=True, color=CRIMSON, align=PP_ALIGN.CENTER)
    add_line(slide, 3.06, 1.51, 6.40, 1.51, color=CRIMSON, lw=0.80)
    add_line(slide, 3.06, 1.51, 3.06, 1.57, color=CRIMSON, lw=0.80)
    add_line(slide, 6.40, 1.51, 6.40, 1.57, color=CRIMSON, lw=0.80)

    add_box(slide, 3.06, y2 + 0.04, 1.56, h2 - 0.08, [
        [{"text": "Same-slot recourse", "bold": True, "color": OCHRE}],
        [{"text": "swap to surviving copy", "color": INK}],
    ], fill=WHITE, edge=OCHRE, lw=0.80, size=8.0)

    add_line(slide, 4.62, y2 + h2 / 2, 4.78, y2 + h2 / 2, color=OCHRE, lw=0.90, arrow_end=True)

    add_box(slide, 4.78, y2 + 0.01, 1.62, h2 - 0.02, [
        [{"text": "R1", "bold": True, "color": NAVY}, {"text": ": min nom. (survive)", "color": INK}],
        [{"text": "R2", "bold": True, "color": TEAL}, {"text": ": worst, ≤1/profile", "color": INK}],
        [{"text": "MULTI", "bold": True, "color": CRIMSON}, {"text": ": worst, multi-loss", "color": INK}],
    ], fill=BG_SLATE, edge=SLATE, lw=0.75, size=8.0, align=PP_ALIGN.LEFT, margin=(0.06,0.02,0.01,0.01))

    # --- SHARED BOTTOM EVENT-ORDER AXIS ---
    y_ax = 2.36
    add_line(slide, 1.06, y_ax, 6.38, y_ax, color=INK, lw=0.75, arrow_end=True, arrow_size="sm")
    add_text(slide, 1.06, 2.41, 1.48, 0.20, "1. Plan / Commit", size=8.0, bold=True, color=SLATE, align=PP_ALIGN.CENTER)
    add_text(slide, 2.26, 2.41, 1.12, 0.20, "2. Observe failure", size=8.0, bold=True, color=CRIMSON, align=PP_ALIGN.CENTER)
    add_text(slide, 3.55, 2.41, 2.70, 0.20, "3. Operational recourse (event order →)", size=8.0, bold=True, color=SLATE, align=PP_ALIGN.CENTER)

    pptx_path = os.path.join(OUT_DIR, "fig3_resilience.pptx")
    prs.save(pptx_path)
    export_pdf_and_png(pptx_path, "fig3_resilience")


if __name__ == "__main__":
    build_fig1()
    build_fig2()
    build_fig3()
    print("All three native PPTX COR figures exported cleanly.")
