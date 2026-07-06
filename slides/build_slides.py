#!/usr/bin/env python3
"""
build_slides.py — Generate editable .pptx explainer slides for the
Pittsburgh Tree Canopy project (data pipeline + front-end stack).

Every element is a real PowerPoint shape/textbox/connector, so when the
deck is imported into Google Slides each object stays natively editable
(no flattened images). Slides are full 16:9 so they drop straight into
the existing deck.

Run:  slidevenv/bin/python slides/build_slides.py
Output: slides/tree-canopy-slides.pptx
"""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
def C(hexstr):
    return RGBColor(int(hexstr[0:2], 16), int(hexstr[2:4], 16), int(hexstr[4:6], 16))

INK      = C("14211A")
SUBTLE   = C("6B7280")
MUTED    = C("94A3B8")
WHITE    = C("FFFFFF")
BRAND    = C("22B43A")   # vivid brand green (accent)
CARD_BG  = C("FFFFFF")
CARD_LN  = C("ECEEED")

# category palette (fill, line)
SRC   = (C("E7EBEE"), C("7E909C"))
STAGE = (C("D8F3DD"), C("1F9D38"))
STAGEBADGE = C("1F9D38")
GEO   = (C("D7E6FF"), C("2F6FE0"))
PM    = (C("EADDFF"), C("7C3AED"))
WEB   = (C("C7F0E7"), C("0D9488"))
MINT_BG = C("EEF7EE")
MINT_TT = C("3F7A4E")

HEAD_FONT = "Poppins"
BODY_FONT = "Arial"

# dependency-arrow colors
DEP = {2: C("1F9D38"), 3: C("7C3AED"), 4: C("2F6FE0"), 5: C("E05A9C")}


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------
def _set_dash(line, val="dash"):
    ln = line._get_or_add_ln()
    for e in ln.findall(qn("a:prstDash")):
        ln.remove(e)
    d = ln.makeelement(qn("a:prstDash"), {"val": val})
    ln.append(d)


def _arrow_end(line, kind="triangle", w="med", length="med"):
    ln = line._get_or_add_ln()
    te = ln.makeelement(qn("a:tailEnd"), {"type": kind, "w": w, "len": length})
    ln.append(te)


def _no_line(shape):
    shape.line.fill.background()


def rrect(slide, x, y, w, h, fill, line=None, line_w=1.25, radius=0.10,
          dash=None, shadow=False):
    sp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                Inches(x), Inches(y), Inches(w), Inches(h))
    try:
        sp.adjustments[0] = radius
    except Exception:
        pass
    if fill is None:
        sp.fill.background()
    else:
        sp.fill.solid()
        sp.fill.fore_color.rgb = fill
    if line is None:
        sp.line.fill.background()
    else:
        sp.line.color.rgb = line
        sp.line.width = Pt(line_w)
        if dash:
            _set_dash(sp.line, dash)
    sp.shadow.inherit = False
    return sp


def _fmt_run(run, text, size, color, bold, font, italic=False):
    run.text = text
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.name = font
    f.color.rgb = color


def textbox(slide, x, y, w, h, lines, align=PP_ALIGN.LEFT,
            anchor=MSO_ANCHOR.TOP, wrap=True, left_pad=0.05, top_pad=0.03,
            line_spacing=1.0, space_after=0):
    """lines = list of paragraphs; each paragraph = list of run-dicts:
       {text,size,color,bold,font,italic}."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.vertical_anchor = anchor
    tf.margin_left = Inches(left_pad)
    tf.margin_right = Inches(left_pad)
    tf.margin_top = Inches(top_pad)
    tf.margin_bottom = Inches(top_pad)
    for i, para in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if line_spacing:
            p.line_spacing = line_spacing
        if space_after:
            p.space_after = Pt(space_after)
        for rd in para:
            r = p.add_run()
            _fmt_run(r, rd["text"], rd["size"], rd.get("color", INK),
                     rd.get("bold", False), rd.get("font", BODY_FONT),
                     rd.get("italic", False))
    return tb


def R(text, size, color=INK, bold=False, font=BODY_FONT, italic=False):
    return {"text": text, "size": size, "color": color, "bold": bold,
            "font": font, "italic": italic}


def box_with_text(slide, x, y, w, h, fill, line, title, sub=None,
                  title_size=11.5, sub_size=9, radius=0.12, dash=None,
                  text_left=0.10, title_color=INK, badge=None):
    rrect(slide, x, y, w, h, fill, line, radius=radius, dash=dash)
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(text_left)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.line_spacing = 1.0
    r = p.add_run()
    _fmt_run(r, title, title_size, title_color, True, BODY_FONT)
    if sub:
        p2 = tf.add_paragraph()
        p2.line_spacing = 1.0
        r2 = p2.add_run()
        _fmt_run(r2, sub, sub_size, C("5B6B62"), False, BODY_FONT)
    if badge:
        bw, bh = 0.30, 0.24
        by = y + h / 2 - bh / 2
        rrect(slide, x + 0.08, by, bw, bh, STAGEBADGE, radius=0.30)
        bt = slide.shapes.add_textbox(Inches(x + 0.08), Inches(by),
                                      Inches(bw), Inches(bh))
        btf = bt.text_frame
        btf.word_wrap = False
        btf.vertical_anchor = MSO_ANCHOR.MIDDLE
        btf.margin_left = 0; btf.margin_right = 0
        btf.margin_top = 0; btf.margin_bottom = 0
        bp = btf.paragraphs[0]
        bp.alignment = PP_ALIGN.CENTER
        br = bp.add_run()
        _fmt_run(br, badge, 9, WHITE, True, HEAD_FONT)
    return tb


def ortho_arrow(slide, pts, color, width=2.0):
    """pts: list of (x_in, y_in) in inches. Draws a routed polyline with an
    arrowhead on the final point."""
    sx, sy = pts[0]
    fb = slide.shapes.build_freeform(Emu(int(Inches(sx))), Emu(int(Inches(sy))),
                                     scale=1)
    fb.add_line_segments([(int(Inches(px)), int(Inches(py)))
                          for px, py in pts[1:]], close=False)
    shp = fb.convert_to_shape()
    shp.fill.background()
    shp.line.color.rgb = color
    shp.line.width = Pt(width)
    shp.line.round = True
    _arrow_end(shp.line)
    shp.shadow.inherit = False
    return shp


def chevron(slide, x, y, color=C("CBD5CF"), size=0.26):
    sp = slide.shapes.add_shape(MSO_SHAPE.CHEVRON, Inches(x), Inches(y),
                                Inches(size), Inches(size * 1.15))
    sp.fill.solid(); sp.fill.fore_color.rgb = color
    sp.line.fill.background()
    sp.shadow.inherit = False
    return sp


def oval(slide, x, y, w, h, fill, line=None, line_w=1.0, alpha=None):
    sp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y),
                                Inches(w), Inches(h))
    if fill is None:
        sp.fill.background()
    else:
        sp.fill.solid(); sp.fill.fore_color.rgb = fill
    if line is None:
        sp.line.fill.background()
    else:
        sp.line.color.rgb = line; sp.line.width = Pt(line_w)
    sp.shadow.inherit = False
    return sp


def line_seg(slide, pts, color, width=1.5, arrow=False, round_=True):
    sx, sy = pts[0]
    fb = slide.shapes.build_freeform(Emu(int(Inches(sx))), Emu(int(Inches(sy))),
                                     scale=1)
    fb.add_line_segments([(int(Inches(px)), int(Inches(py)))
                          for px, py in pts[1:]], close=False)
    shp = fb.convert_to_shape()
    shp.fill.background()
    shp.line.color.rgb = color
    shp.line.width = Pt(width)
    shp.line.round = round_
    if arrow:
        _arrow_end(shp.line)
    shp.shadow.inherit = False
    return shp


def pill(slide, x, y, text, fill=INK, txtcolor=WHITE, size=9, font=HEAD_FONT):
    w = 0.24 + 0.078 * len(text)
    rrect(slide, x, y, w, 0.26, fill, radius=0.5)
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(0.26))
    tf = tb.text_frame; tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); _fmt_run(r, text, size, txtcolor, True, font)
    return w


def chip(slide, x, y, text, size=10, w=None, fill=WHITE, line=C("CBD5CF"),
         txt=INK):
    if w is None:
        w = 0.22 + 0.086 * len(text)
    rrect(slide, x, y, w, 0.30, fill, line, line_w=1.25, radius=0.28)
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(0.30))
    tf = tb.text_frame; tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); _fmt_run(r, text, size, txt, True, BODY_FONT)
    return w


def ctext(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.MIDDLE):
    """centered multi-paragraph text (no box). paras = list of run-lists."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = Inches(0.04); tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02); tf.margin_bottom = Inches(0.02)
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        p.line_spacing = 1.0
        for rd in para:
            r = p.add_run()
            _fmt_run(r, rd["text"], rd["size"], rd.get("color", INK),
                     rd.get("bold", False), rd.get("font", BODY_FONT),
                     rd.get("italic", False))
    return tb


# warm "operation" palette used in detail slides
OP = (C("FEF3C7"), C("F59E0B"))
LOSS = (C("FEE2E2"), C("EF4444"))
GAIN = (C("DCFCE7"), C("22C55E"))


# ---------------------------------------------------------------------------
# Slide chrome (header tag, title, subtitle, footer)
# ---------------------------------------------------------------------------
def add_chrome(slide, title_parts, section, subtitle):
    # top-left brand tag
    textbox(slide, 0.55, 0.28, 6.0, 0.3,
            [[R("→ ", 11, BRAND, True, BODY_FONT),
              R("Squirrel Hill Urban Coalition", 11, BRAND, True, BODY_FONT)]])
    # top-right section label
    textbox(slide, 7.0, 0.30, 5.75, 0.3,
            [[R(section, 11, MUTED, True, BODY_FONT)]],
            align=PP_ALIGN.RIGHT)
    # title with accent parts
    runs = [R(t, 26, col, True, HEAD_FONT) for (t, col) in title_parts]
    textbox(slide, 0.5, 0.58, 12.3, 0.6, [runs])
    # subtitle
    textbox(slide, 0.52, 1.16, 12.3, 0.4,
            [[R(subtitle, 12, SUBTLE, False, BODY_FONT)]])
    # footer
    textbox(slide, 0.55, 7.16, 9.0, 0.28,
            [[R("Pittsburgh Tree Canopy Explorer", 8.5, MUTED, False, BODY_FONT)]])


def new_slide(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    # white background
    rrect(s, -0.1, -0.1, 13.53, 7.7, WHITE, radius=0)
    return s


def legend_row(slide, x, y, items):
    """items: list of (fill,line,label). Renders swatch+label inline."""
    cx = x
    for fill, line, label in items:
        rrect(slide, cx, y + 0.02, 0.17, 0.17, fill, line, line_w=1.25,
              radius=0.28)
        w = 0.16 + 0.072 * len(label)
        textbox(slide, cx + 0.24, y - 0.03, w, 0.3,
                [[R(label, 9.5, C("4B5563"), False, BODY_FONT)]],
                wrap=False)
        cx += 0.24 + w + 0.14
    return cx


# ===========================================================================
# SLIDE 1 — Master overview
# ===========================================================================
def slide_overview(prs):
    s = new_slide(prs)
    add_chrome(s,
               [("How the ", INK), ("data pipeline", BRAND), (" works", INK)],
               "Data pipeline · overview",
               "Source GIS data → 8 processing stages (each with its filter/join) "
               "→ output formats → the web map.")

    col_title = lambda x, y, w, t: textbox(
        s, x, y, w, 0.24, [[R(t, 9, MUTED, True, HEAD_FONT)]])

    top = 1.72
    # ---- Source column
    sx, sw = 0.55, 2.45
    col_title(sx, top, sw, "SOURCE (GDB + SHP)")
    src_items = [
        ("Canopy Change GDB", "3.3M polygons · Change 1/2/3 · EPSG:2272"),
        ("Boundary layers (GDB)", "hoods, parks, districts, munis + acres"),
        ("Street centerlines", "Shapefile · EPSG:4269"),
    ]
    sy = top + 0.30
    sh_h = 0.86
    for t, sub in src_items:
        box_with_text(s, sx, sy, sw, sh_h, SRC[0], SRC[1], t, sub,
                      title_size=11, sub_size=8.5)
        sy += sh_h + 0.14

    # ---- Stage column
    gx, gw = 3.55, 3.35
    col_title(gx, top, gw, "PIPELINE STAGES — ARROWS = DEPENDENCIES")
    stages = [
        ("01", "Boundary metrics", "Select fields · derive loss% & net-change"),
        ("02", "Mature trees", "Filter ≥0.04 ac · loss(3)/gain(2) · tree/grove"),
        ("03", "Tile mature trees", "tippecanoe → PMTiles (zoom 12–18)"),
        ("04", "Street buffer", "Reproject 4269→2272 · 50 ft buffer · dissolve"),
        ("05", "Street ∩ canopy", "Overlay canopy × buffer · per-street & per-zone"),
        ("06", "Tag in-buffer", "Flag mature trees inside buffer · re-tile"),
        ("07", "Full canopy change", "All 3.3M polys · classify · PMTiles (z10–18)"),
        ("08", "Exemplar losses", "Median loss in buffer per zone → SVG + centroid"),
    ]
    box_w = 2.55
    stg_h = 0.40
    pitch = 0.505
    gy0 = top + 0.30
    centers = {}
    for i, (num, t, sub) in enumerate(stages):
        yy = gy0 + i * pitch
        dash = "dash" if num == "07" else None
        box_with_text(s, gx, yy, box_w, stg_h, STAGE[0], STAGE[1], t, sub,
                      title_size=10.5, sub_size=8, dash=dash,
                      text_left=0.46, badge=num)
        centers[num] = (gx + box_w, yy + stg_h / 2)

    # dependency arrows in the gutter (chains 02→03→06 and 04→05→08)
    gutter = gx + box_w
    def dep(a, b, depth, colorkey):
        (_, ya) = centers[a]
        (_, yb) = centers[b]
        gxx = gutter + depth
        ortho_arrow(s, [(gutter + 0.02, ya), (gxx, ya), (gxx, yb),
                        (gutter + 0.02, yb)], DEP[colorkey], width=1.75)
    dep("02", "03", 0.16, 2)
    dep("03", "06", 0.34, 3)
    dep("04", "05", 0.16, 4)
    dep("05", "08", 0.34, 5)

    # ---- Outputs column
    ox, ow = 7.35, 2.55
    col_title(ox, top, ow, "OUTPUTS")
    outs = [
        (GEO, "Boundary GeoJSON", "zone stats + street_* + exemplar"),
        (GEO, "Street GeoJSON", "street_stats · buffer · centerlines"),
        (PM, "Mature-tree PMTiles", "losses · gains (+in_street_buffer)"),
        (PM, "Full-canopy PMTiles", "change_class: no-change/gain/loss"),
    ]
    oy = top + 0.30
    oh = 0.64
    for pal, t, sub in outs:
        box_with_text(s, ox, oy, ow, oh, pal[0], pal[1], t, sub,
                      title_size=10.5, sub_size=8.5)
        oy += oh + 0.135

    # ---- Web column
    wx, ww = 10.30, 2.45
    col_title(wx, top, ww, "WEB APP (MAPLIBRE)")
    webs = [
        ("Canopy map layers", "streamed vector tiles"),
        ("Boundary popups", "stats + exemplar + Street View"),
        ("Street search & highlight", None),
        ("Before/After Street View", "from loss centroids"),
    ]
    wy = top + 0.30
    for t, sub in webs:
        box_with_text(s, wx, wy, ww, oh, WEB[0], WEB[1], t, sub,
                      title_size=10.5, sub_size=8.5)
        wy += oh + 0.135

    # ---- inter-column chevrons
    midy = 3.4
    for cxp in (3.06, 6.95, 9.92):
        chevron(s, cxp, midy)

    # ---- legend
    ly = 6.02
    legend_row(s, 0.55, ly, [
        (SRC[0], SRC[1], "Source"),
        (STAGE[0], STAGE[1], "Pipeline stage"),
        (GEO[0], GEO[1], "GeoJSON (small)"),
        (PM[0], PM[1], "PMTiles (streamed)"),
        (WEB[0], WEB[1], "Web app"),
    ])

    # ---- glossary panel
    gpy = 6.30
    rrect(s, 0.55, gpy, 12.2, 0.72, MINT_BG, radius=0.14)
    textbox(s, 0.72, gpy + 0.05, 6, 0.24,
            [[R("KEY TERMS", 9, MINT_TT, True, HEAD_FONT)]])
    terms = [
        ("GDB", "Esri geodatabase (source GIS file)"),
        ("GeoJSON", "plain-text map data; small files"),
        ("PMTiles", "map sliced into streamable tiles"),
        ("tippecanoe", "turns GeoJSON into PMTiles"),
        ("Buffer", "50 ft zone around each street"),
        ("Dissolve", "merge overlapping shapes"),
        ("Overlay/clip", "cut shapes to measure inside"),
        ("Centroid", "center point (Street View link)"),
        ("EPSG:2272", "coord system in feet (areas)"),
        ("Change 1/2/3", "no-change / gain / loss"),
        ("Shapefile", "common GIS vector file"),
        ("MapLibre", "draws the interactive web map"),
    ]
    tcols = 4
    tw = 12.2 / tcols
    for i, (term, dfn) in enumerate(terms):
        r = i % 3
        c = i // 3
        tx = 0.72 + c * tw
        ty = gpy + 0.28 + r * 0.155
        textbox(s, tx, ty, tw - 0.1, 0.18,
                [[R(term + " — ", 8, INK, True, BODY_FONT),
                  R(dfn, 8, C("3F5147"), False, BODY_FONT)]],
                line_spacing=1.0)
    return s


SLIDE_CX = 6.667
AR = C("AAB2AE")
ORANGE = (C("FFE7CC"), C("F97316"))
VIOLET = (C("EADDFF"), C("7C3AED"))
BLUE = (C("D7E6FF"), C("2F6FE0"))


def funnel_box(slide, cx, y, w, h, pal, tag, tagcolor, title, sub,
               title_size=12.5):
    x = cx - w / 2
    rrect(slide, x, y, w, h, pal[0], pal[1], radius=0.16)
    paras = []
    if tag:
        paras.append([R(tag, 7.5, tagcolor, True, HEAD_FONT)])
    paras.append([R(title, title_size, INK, True, BODY_FONT)])
    if sub:
        paras.append([R(sub, 9, C("5B6B62"), False, BODY_FONT)])
    ctext(slide, x, y, w, h, paras)


# ===========================================================================
# SLIDE 2 — Mature-tree filtering (funnel)
# ===========================================================================
def slide_mature(prs):
    s = new_slide(prs)
    add_chrome(s,
               [("Filtering 3.3M polygons into ", INK), ("mature trees", BRAND)],
               "Data pipeline · Stage 02",
               "How raw canopy-change polygons become the individual tree & grove "
               "features shown on the map.")
    cx = SLIDE_CX
    amber = C("B45309")

    def down(y1, y2, dx=0.0):
        line_seg(s, [(cx + dx, y1), (cx + dx, y2)], AR, width=2.0, arrow=True)

    funnel_box(s, cx, 1.66, 5.3, 0.66, SRC, "SOURCE · GDB",
               C("475569"), "3,300,000 canopy-change polygons",
               "each pre-classified  Change = 1 (no-change) · 2 (gain) · 3 (loss)")
    down(2.34, 2.5)
    funnel_box(s, cx, 2.52, 4.9, 0.62, OP, "FILTER 1 · CHANGE CLASS", amber,
               "Keep Change = 2 (gain) and Change = 3 (loss)",
               "discard Change = 1 no-change polygons")
    down(3.16, 3.32)
    funnel_box(s, cx, 3.34, 4.3, 0.62, OP, "FILTER 2 · SIZE THRESHOLD", amber,
               "Keep polygons ≥ 0.04 acres",
               "drops slivers & noise — keeps mature, meaningful trees")
    down(3.98, 4.14)
    funnel_box(s, cx, 4.16, 3.8, 0.62, OP, "CLASSIFY · SIZE_CATEGORY", amber,
               "tree  vs  grove",
               "tree = 0.04–0.069 ac · grove = ≥ 0.07 ac")

    # split to two outputs
    ctext(s, cx - 1.4, 4.86, 2.8, 0.2,
          [[R("split by change class", 8.5, SUBTLE, True, HEAD_FONT)]])
    lcx, gcx = 4.35, 8.98
    line_seg(s, [(cx - 0.2, 4.83), (cx - 0.2, 5.06), (lcx, 5.06), (lcx, 5.32)],
             LOSS[1], width=2.0, arrow=True)
    line_seg(s, [(cx + 0.2, 4.83), (cx + 0.2, 5.06), (gcx, 5.06), (gcx, 5.32)],
             GAIN[1], width=2.0, arrow=True)

    funnel_box(s, lcx, 5.34, 3.7, 0.66, LOSS, None, None,
               "~99,159 loss polygons",
               "mature_tree_losses → PMTiles (Stage 03)")
    funnel_box(s, gcx, 5.34, 3.7, 0.66, GAIN, None, None,
               "~127,000 gain polygons",
               "mature_tree_gains → PMTiles (Stage 03)")

    # size-category chips under each output
    def chips_under(center, pairs):
        total = sum(0.22 + 0.086 * len(t) for t, _, _ in pairs) + 0.14 * (len(pairs) - 1)
        xx = center - total / 2
        for t, f, l in pairs:
            w = chip(s, xx, 6.14, t, size=9, fill=f, line=l)
            xx += w + 0.14
    chips_under(lcx, [("tree · red", C("FEE2E2"), C("E74C3C")),
                      ("grove · dark red", C("FCA5A5"), C("922B21"))])
    chips_under(gcx, [("tree · green", C("DCFCE7"), C("22C55E")),
                      ("grove · dk green", C("86EFAC"), C("166534"))])

    ctext(s, 1.5, 6.64, 10.33, 0.4,
          [[R("Each output feature also stores its ", 9.5, SUBTLE),
            R("centroid", 9.5, INK, True),
            R(" (for the Street View before/after) plus an ", 9.5, SUBTLE),
            R("in_street_buffer", 9.5, INK, True),
            R(" flag added in Stage 06.", 9.5, SUBTLE)]])
    return s


# ===========================================================================
# SLIDE 3 — Street buffer + canopy overlay
# ===========================================================================
def _card(slide, x, y, w, h, pal, title, cap, icon_h=0.72):
    rrect(slide, x, y, w, h, pal[0], pal[1], radius=0.14)
    ctext(slide, x, y + h - 0.52, w, 0.5,
          [[R(title, 10.5, INK, True, BODY_FONT)],
           [R(cap, 8.5, C("5B6B62"))]] if cap else
          [[R(title, 10.5, INK, True, BODY_FONT)]],
          anchor=MSO_ANCHOR.TOP)
    return x, y, w, h


def slide_streets(prs):
    s = new_slide(prs)
    add_chrome(s,
               [("Measuring ", INK), ("street-tree", BRAND),
                (" canopy change", INK)],
               "Data pipeline · Stages 04–05",
               "Build a 50 ft zone around every street, then intersect it with "
               "canopy change to measure gain/loss.")

    # ---- Stage 04 row
    pill(s, 0.7, 1.6, "STAGE 04 · BUILD THE STREET ZONE", fill=STAGE[1])
    ry, rh, cw = 1.98, 1.28, 2.5
    xs = [0.7, 3.62, 6.54, 9.46]
    for cxx in xs[:-1]:
        chevron(s, cxx + cw + 0.05, ry + 0.42)
    # card 1: centerlines
    _card(s, xs[0], ry, cw, rh, SRC, "Street centerlines", "Shapefile · EPSG:4269")
    line_seg(s, [(xs[0]+0.4, ry+0.75), (xs[0]+1.2, ry+0.28), (xs[0]+2.0, ry+0.62)],
             C("475569"), 1.6)
    # card 2: reproject
    _card(s, xs[1], ry, cw, rh, OP, "Reproject", "so 50 ft is true feet")
    ctext(s, xs[1], ry+0.18, cw, 0.5,
          [[R("4269 → 2272", 13, C("92400E"), True, HEAD_FONT)],
           [R("feet, not degrees", 8, SUBTLE)]], anchor=MSO_ANCHOR.TOP)
    # card 3: buffer
    _card(s, xs[2], ry, cw, rh, OP, "50 ft buffer", "each segment")
    line_seg(s, [(xs[2]+0.4, ry+0.62), (xs[2]+1.25, ry+0.30), (xs[2]+2.0, ry+0.55)],
             C("93C5FD"), 11)
    line_seg(s, [(xs[2]+0.4, ry+0.62), (xs[2]+1.25, ry+0.30), (xs[2]+2.0, ry+0.55)],
             C("1D4ED8"), 1.6)
    # card 4: dissolve
    _card(s, xs[3], ry, cw, rh, OP, "Dissolve", "→ one buffer area")
    oval(s, xs[3]+0.7, ry+0.2, 1.1, 0.5, C("BFDBFE"), C("1D4ED8"), 1.4)

    # ---- Stage 05 row
    pill(s, 0.7, 3.62, "STAGE 05 · OVERLAY WITH CANOPY CHANGE  (~10–30 MIN)",
         fill=STAGE[1])
    ry2, rh2 = 4.0, 1.28
    # canopy card
    _card(s, 0.7, ry2, 2.35, rh2, SRC, "Canopy change polygons", "2015 → 2020")
    for (ox, oy, d) in [(1.0, 4.2, 0.28), (1.55, 4.35, 0.34), (2.15, 4.22, 0.26),
                        (1.35, 4.62, 0.22)]:
        oval(s, ox, oy, d, d, C("86EFAC"), C("166534"), 0.8)
    ctext(s, 3.05, ry2+0.45, 0.5, 0.4, [[R("✕", 16, SUBTLE, True)]])
    # overlay card (wide)
    _card(s, 3.6, ry2, 3.5, rh2, OP, "Overlay (clip)",
          "keep canopy inside buffer · recompute area (ft²)")
    oval(s, 4.4, ry2+0.16, 1.9, 0.62, C("EFF6FF"), C("1D4ED8"), 1.2)
    for (ox, oy, d) in [(4.8, ry2+0.28, 0.3), (5.4, ry2+0.24, 0.24),
                        (5.85, ry2+0.34, 0.2)]:
        oval(s, ox, oy, d, d, C("22C55E"), C("166534"), 0.7)
    chevron(s, 7.2, ry2 + 0.42)
    # two outputs stacked
    box_with_text(s, 7.65, ry2, 5.0, 0.58, WEB[0], WEB[1],
                  "Per-street → street_stats.geojson",
                  "~5,158 named streets · search, highlight & per-street stats",
                  title_size=10.5, sub_size=8.5)
    box_with_text(s, 7.65, ry2 + 0.68, 5.0, 0.58, STAGE[0], STAGE[1],
                  "Per-zone → street_* columns",
                  "added to boundary GeoJSON · street-tree-only stats per zone",
                  title_size=10.5, sub_size=8.5)

    ctext(s, 0.7, 5.7, 11.93, 0.7,
          [[R("At corners where two named streets meet, the shared canopy is "
              "split and attributed to both — minor double-counting that's fine "
              "for visualization.", 9.5, SUBTLE)],
           [R("The dissolved buffer area is also exported for Stage 06 "
              "(tagging mature trees as in / out of the street zone).", 9.5,
              SUBTLE)]], anchor=MSO_ANCHOR.TOP)
    return s


# ===========================================================================
# SLIDE 4 — Exemplar selection
# ===========================================================================
def slide_exemplar(prs):
    s = new_slide(prs)
    add_chrome(s,
               [("Picking a ", INK), ("representative loss", BRAND),
                (" for each area", INK)],
               "Data pipeline · Stage 08",
               "Choose one street-tree loss per boundary and bake it into the "
               "map popup — the clickable before/after hook.")

    cardy, cardh = 1.78, 4.7
    # ---- card 1: inputs
    x1, w1 = 0.7, 3.15
    rrect(s, x1, cardy, w1, cardh, C("F8FAFC"), C("CBD5E1"), radius=0.12)
    ctext(s, x1, cardy + 0.12, w1, 0.3,
          [[R("Inputs, per boundary", 11, INK, True, BODY_FONT)]],
          anchor=MSO_ANCHOR.TOP)
    # boundary polygon
    bx, by, bw, bh = x1 + 0.35, cardy + 0.7, 2.45, 2.5
    rrect(s, bx, by, bw, bh, C("EEF2FF"), C("6366F1"), 1.4, radius=0.4)
    line_seg(s, [(bx+0.3, by+1.7), (bx+1.2, by+1.1), (bx+2.1, by+1.5)],
             C("93C5FD"), 12)
    for (ox, oy, d) in [(bx+0.5, by+1.5, 0.18), (bx+0.95, by+1.15, 0.3),
                        (bx+1.5, by+1.35, 0.22), (bx+1.85, by+1.5, 0.42),
                        (bx+1.15, by+0.6, 0.26)]:
        oval(s, ox, oy, d, d, C("EF4444"), C("7F1D1D"), 0.7)
    ctext(s, x1 + 0.1, cardy + cardh - 0.8, w1 - 0.2, 0.7,
          [[R("boundary + 50 ft street buffer + mature loss polygons",
              9, C("5B6B62"))],
           [R("(Stages 01 / 04 / 02)", 8.5, MUTED)]], anchor=MSO_ANCHOR.TOP)
    chevron(s, x1 + w1 + 0.08, cardy + cardh / 2 - 0.15)

    # ---- card 2: rank & pick median
    x2, w2 = 4.35, 4.75
    rrect(s, x2, cardy, w2, cardh, OP[0], OP[1], radius=0.12)
    ctext(s, x2, cardy + 0.12, w2, 0.6,
          [[R("Rank candidate losses by size → pick the median", 11, INK, True)],
           [R("candidates = mature losses (≥0.04 ac) inside this boundary's "
              "street buffer", 8.5, C("5B6B62"))]], anchor=MSO_ANCHOR.TOP)
    # increasing circles on a baseline
    base = cardy + 2.35
    circ = [("0.04", 0.20, False), ("0.05", 0.30, False),
            ("0.08  ★ median", 0.5, True), ("0.22", 0.66, False),
            ("1.6  ✕ outlier", 0.84, False)]
    cxx = x2 + 0.45
    for label, d, picked in circ:
        oval(s, cxx, base - d, d, d,
             C("EF4444") if picked else C("FCA5A5"),
             C("065F46") if picked else C("7F1D1D"), 2.5 if picked else 0.8)
        ctext(s, cxx + d/2 - 0.7, base + 0.06, 1.4, 0.24,
              [[R(label, 8, C("047857") if picked else SUBTLE,
                  picked, BODY_FONT)]])
        cxx += d + 0.42
    # rule callout
    rrect(s, x2 + 0.25, cardy + 2.95, w2 - 0.5, 0.85, C("EAF7EC"),
          C("1F9D38"), 1.4, radius=0.16)
    ctext(s, x2 + 0.4, cardy + 3.03, w2 - 0.8, 0.7,
          [[R("Why median, not largest?  ", 9.5, C("065F46"), True),
            R("The biggest losses are usually bulldozed lots or forest "
              "patches — not the residential street trees we want to feature.",
              9.5, C("3F5147"))]], anchor=MSO_ANCHOR.TOP)
    ctext(s, x2 + 0.25, cardy + cardh - 0.5, w2 - 0.5, 0.4,
          [[R("Overrides (exemplar_overrides.yaml): ", 8.5, INK, True),
            R("pin a specific loss or blocklist poor Street View spots.",
              8.5, C("5B6B62"))]], anchor=MSO_ANCHOR.TOP)
    chevron(s, x2 + w2 + 0.08, cardy + cardh / 2 - 0.15)

    # ---- card 3: bake + popup
    x3, w3 = 9.4, 3.25
    rrect(s, x3, cardy, w3, cardh, WEB[0], WEB[1], radius=0.12)
    ctext(s, x3, cardy + 0.12, w3, 0.7,
          [[R("Bake into boundary properties", 11, INK, True)],
           [R("svg_path · centroid · acres · size_category · nearest_street",
              8.3, C("5B6B62"))]], anchor=MSO_ANCHOR.TOP)
    # popup mock
    px, pw = x3 + 0.5, 2.25
    py = cardy + 1.15
    rrect(s, px, py, pw, 2.4, WHITE, C("D1D5DB"), 1.0, radius=0.10)
    rrect(s, px, py, pw, 0.42, C("0F766E"), radius=0.10)
    ctext(s, px + 0.12, py + 0.03, pw - 0.24, 0.36,
          [[R("Squirrel Hill North", 10, WHITE, True)]], anchor=MSO_ANCHOR.MIDDLE)
    ctext(s, px + 0.12, py + 0.5, pw - 0.24, 0.5,
          [[R("Net canopy change: −4.2%", 9, INK)],
           [R("Loss 38.1 ac · Gain 21.7 ac", 8.5, SUBTLE)]],
          anchor=MSO_ANCHOR.TOP)
    line_seg(s, [(px + 0.15, py + 1.28), (px + pw - 0.15, py + 1.28)],
             C("D1D5DB"), 1.0)
    oval(s, px + pw/2 - 0.42, py + 1.4, 0.84, 0.55, C("EF4444"), C("7F1D1D"), 1.6)
    pill(s, px + pw/2 - 0.78, py + 2.02, "See before/after ›", fill=C("0F766E"),
         size=8.5)
    ctext(s, x3 + 0.1, cardy + cardh - 0.42, w3 - 0.2, 0.36,
          [[R("Clicking the silhouette opens Street View at the centroid.",
              8.3, C("5B6B62"))]], anchor=MSO_ANCHOR.TOP)
    return s


# ===========================================================================
# SLIDE 5 — Front-end technology stack
# ===========================================================================
def slide_stack(prs):
    s = new_slide(prs)
    add_chrome(s,
               [("The web map's ", INK), ("technology stack", BRAND)],
               "Web app · architecture",
               "A static single-page app — no backend server. Top = what the "
               "user touches, bottom = how it's hosted.")
    layers = [
        (BLUE, "USER INTERFACE", ["React 19", "react-map-gl", "Vite 5 (build)"],
         "App UI & state — map controls, popups, legend, search, mobile bottom-sheet."),
        (VIOLET, "MAP RENDERING", ["MapLibre GL JS", "WebGL · GPU"],
         "Open-source vector map engine (no API key). Draws 100K+ polygons on the GPU at 60 fps."),
        (STAGE, "GEOSPATIAL MATH", ["Turf.js", "along · bearing · nearest-point"],
         "Browser-side geometry — positions the Street View camera along the nearest street."),
        (ORANGE, "DATA DELIVERY", ["PMTiles", "GeoJSON"],
         "Big canopy datasets as streamed PMTiles; small boundary/street data as plain GeoJSON."),
        (WEB, "INTEGRATIONS", ["Google Street View", "html-to-image", "QR codes"],
         "Before/after Street View imagery, plus shareable snapshot images and QR links."),
        (SRC, "HOSTING", ["Static files", "no backend", "portable (base './')"],
         "Deploys as plain files to any host (e.g. WordPress) — nothing server-side, huge scale."),
    ]
    y = 1.66
    bh, gap = 0.75, 0.115
    for pal, name, chips, cap in layers:
        rrect(s, 0.55, y, 12.2, bh, pal[0], pal[1], 1.4, radius=0.13)
        ctext(s, 0.7, y, 1.75, bh,
              [[R(name, 9.5, INK, True, HEAD_FONT)]], anchor=MSO_ANCHOR.MIDDLE)
        cxx = 2.55
        for ct in chips:
            w = chip(s, cxx, y + 0.11, ct, size=10)
            cxx += w + 0.12
        textbox(s, 2.55, y + 0.44, 10.0, 0.28,
                [[R(cap, 9, C("42524A"), False, BODY_FONT)]], wrap=False)
        y += bh + gap

    ctext(s, 0.55, 6.95, 12.2, 0.3,
          [[R("Everything above “Hosting” runs entirely in the visitor's "
              "browser — that's what makes it deployable anywhere and free of "
              "per-request server cost.", 9, SUBTLE, italic=True)]])
    return s


# ===========================================================================
# SLIDE 6 — Fast even on mobile
# ===========================================================================
def slide_performance(prs):
    s = new_slide(prs)
    add_chrome(s,
               [("Fast", BRAND), (" even on mobile", INK)],
               "Web app · performance",
               "The canopy data is huge, yet the map loads instantly on a phone "
               "over cellular. Here's the trick.")

    ry, rh = 1.9, 1.85
    # card 1: big file (cylinder)
    x1, w1 = 0.7, 2.55
    rrect(s, x1, ry, w1, rh, ORANGE[0], ORANGE[1], radius=0.14)
    ccx = x1 + w1/2
    oval(s, ccx-0.5, ry+0.28, 1.0, 0.24, C("FDBA74"), C("C2410C"), 1.0)
    rrect(s, ccx-0.5, ry+0.4, 1.0, 0.5, C("FED7AA"), radius=0)
    line_seg(s, [(ccx-0.5, ry+0.4), (ccx-0.5, ry+0.9)], C("C2410C"), 1.0)
    line_seg(s, [(ccx+0.5, ry+0.4), (ccx+0.5, ry+0.9)], C("C2410C"), 1.0)
    oval(s, ccx-0.5, ry+0.78, 1.0, 0.24, C("FDBA74"), C("C2410C"), 1.0)
    ctext(s, x1, ry+rh-0.75, w1, 0.7,
          [[R("One big PMTiles file", 10.5, INK, True)],
           [R("full canopy ≈714 MB · 3.3M polygons · on a plain static host",
              8.3, C("5B6B62"))]], anchor=MSO_ANCHOR.TOP)

    # arrow + caption
    line_seg(s, [(x1+w1+0.05, ry+rh/2), (x1+w1+0.72, ry+rh/2)], AR, 2.2, arrow=True)
    ctext(s, x1+w1+0.0, ry+rh/2-0.72, 0.85, 0.6,
          [[R("HTTP range request: just this view's tiles", 7.3, SUBTLE)]])

    # card 2: few tiles
    x2, w2 = 4.02, 2.55
    rrect(s, x2, ry, w2, rh, OP[0], OP[1], radius=0.14)
    gx0, gy0, cell = x2+w2/2-0.6, ry+0.28, 0.4
    for r in range(3):
        for c in range(3):
            fillc = C("F59E0B") if (r == 1 and c == 1) else C("FEF3C7")
            rrect(s, gx0+c*cell, gy0+r*cell, cell-0.06, cell-0.06, fillc,
                  C("92400E"), 0.75, radius=0.08)
    ctext(s, x2, ry+rh-0.75, w2, 0.7,
          [[R("A few tiles — KB, not MB", 10.5, INK, True)],
           [R("browser fetches only the byte ranges it needs", 8.3, C("5B6B62"))]],
          anchor=MSO_ANCHOR.TOP)
    chevron(s, x2+w2+0.06, ry+rh/2-0.15)

    # card 3: GPU
    x3, w3 = 7.34, 2.55
    rrect(s, x3, ry, w3, rh, VIOLET[0], VIOLET[1], radius=0.14)
    rrect(s, x3+w3/2-0.55, ry+0.32, 1.1, 0.6, C("DDD6FE"), C("6D28D9"), 1.2,
          radius=0.14)
    ctext(s, x3+w3/2-0.55, ry+0.32, 1.1, 0.6,
          [[R("GPU", 13, C("5B21B6"), True, HEAD_FONT)]])
    ctext(s, x3, ry+rh-0.75, w3, 0.7,
          [[R("MapLibre draws on the GPU", 10.5, INK, True)],
           [R("vector tiles rendered & restyled at 60 fps", 8.3, C("5B6B62"))]],
          anchor=MSO_ANCHOR.TOP)
    chevron(s, x3+w3+0.06, ry+rh/2-0.15)

    # card 4: phone
    x4, w4 = 10.66, 1.97
    rrect(s, x4, ry, w4, rh, WEB[0], WEB[1], radius=0.14)
    phx = x4+w4/2-0.32
    rrect(s, phx, ry+0.2, 0.64, 0.82, WHITE, C("0F766E"), 2.0, radius=0.16)
    for r in range(2):
        for c in range(2):
            rrect(s, phx+0.11+c*0.22, ry+0.38+r*0.24, 0.18, 0.2, C("14B8A6"),
                  radius=0.05)
    ctext(s, x4, ry+rh-0.72, w4, 0.68,
          [[R("Smooth on cellular", 10, INK, True)],
           [R("only the visible tiles ever load", 8, C("5B6B62"))]],
          anchor=MSO_ANCHOR.TOP)

    # bottom principles
    principles = [
        ("Vector, not images",
         "Tiles are geometry — crisp at any zoom, recolored instantly, far smaller than picture tiles."),
        ("Detail scales with zoom",
         "At city-wide zoom the smallest polygons are dropped, so wide views stay light and readable."),
        ("GPU rendering",
         "WebGL draws 100K+ shapes in parallel — pan & zoom stay at 60 fps."),
        ("No server, no database",
         "Just files + HTTP range requests. Nothing to run, scale, or pay per request."),
        ("Built for mobile",
         "Touch controls & a bottom-sheet UI; only on-screen tiles download, so it's light on data."),
    ]
    py, ph = 4.28, 1.7
    pw = (12.2 - 4 * 0.2) / 5
    px = 0.55
    for title, desc in principles:
        rrect(s, px, py, pw, ph, C("FAFAFA"), C("E5E7EB"), 1.25, radius=0.13)
        textbox(s, px + 0.12, py + 0.12, pw - 0.24, ph - 0.24,
                [[R(title, 10, INK, True, HEAD_FONT)],
                 [R(desc, 8.7, C("42524A"))]], line_spacing=1.05, space_after=3)
        px += pw + 0.2

    ctext(s, 0.55, 6.98, 12.2, 0.3,
          [[R("Same idea for the mature-tree layers (~92–105 MB each): the "
              "phone only downloads the handful of tiles under the current "
              "map view.", 9, SUBTLE, italic=True)]])
    return s


# ===========================================================================
def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide_overview(prs)
    slide_mature(prs)
    slide_streets(prs)
    slide_exemplar(prs)
    slide_stack(prs)
    slide_performance(prs)
    out = "slides/tree-canopy-slides.pptx"
    prs.save(out)
    print("wrote", out)


if __name__ == "__main__":
    build()
