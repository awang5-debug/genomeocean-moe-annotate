#!/usr/bin/env python3
"""Fill JGI 42×36 poster using Beto-style dense 4-column layout.

Layout inspired by: team_reviews/Go-MoE Poster_Beto example.pdf
  Col1 Context/RQ · Col2 Methods · Col3 Results (figures) · Col4 Conclusions
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

HERE = Path(__file__).resolve().parent
TPL = HERE / "JGI_Poster_Horizontal_42x36_Feb2025.pptx"
OUT = HERE / "JGI_Poster_GenomeOcean_MoE_42x36.pptx"
ASSETS = HERE / "poster_assets"

BLACK = RGBColor(0x1A, 0x1A, 0x1A)
MUTED = RGBColor(0x4A, 0x55, 0x60)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
# Match JGI template / Beto example: header #44687D, light panel border
HDR = RGBColor(0x44, 0x68, 0x7D)
BORDER = RGBColor(0xB0, 0xB0, 0xB0)
PANEL = RGBColor(0xFF, 0xFF, 0xFF)
BAR_H = 0.48  # inches — section title bar
PAD = 0.12    # inches — inner padding from side lines


def _run(p, text, *, size, bold=False, color=BLACK):
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    r.font.name = "Calibri"


def fill(shape, lines, *, default_size=12):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    try:
        tf.auto_size = None
    except Exception:
        pass
    first = True
    for item in lines:
        text, kw = item if isinstance(item, tuple) else (item, {})
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(kw.get("space_after", 4))
        if p.runs:
            try:
                p.clear()
            except Exception:
                pass
        _run(p, text, size=kw.get("size", default_size),
             bold=kw.get("bold", False), color=kw.get("color", BLACK))


def section_card(slide, left, top, width, height, title):
    """Template-style section: white panel + side/bottom border + top blue bar.

    Returns (content_left, content_top, content_width, content_height) in inches.
    """
    # Outer enclosed panel (side + bottom lines)
    panel = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height),
    )
    panel.fill.solid()
    panel.fill.fore_color.rgb = PANEL
    panel.line.color.rgb = BORDER
    panel.line.width = Pt(1.0)

    # Top blue title bar (flush with panel top / sides)
    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(BAR_H),
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = HDR
    bar.line.color.rgb = HDR
    bar.line.width = Pt(1.0)
    tf = bar.text_frame
    tf.clear()
    tf.word_wrap = False
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    _run(p, "  " + title, size=13, bold=True, color=WHITE)

    # Content inset inside the enclosing lines
    cl = left + PAD
    ct = top + BAR_H + PAD
    cw = width - 2 * PAD
    ch = height - BAR_H - 2 * PAD
    return cl, ct, cw, ch


def box(slide, left, top, width, height, lines, *, size=12):
    sh = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    fill(sh, lines, default_size=size)
    return sh


def pic(slide, path: Path, left, top, width, height):
    if path.is_file():
        return slide.shapes.add_picture(
            str(path), Inches(left), Inches(top), Inches(width), Inches(height),
        )
    return None


def hide(sh):
    sh.left = Emu(0)
    sh.top = Emu(0)
    sh.width = Emu(1)
    sh.height = Emu(1)
    if sh.has_text_frame:
        sh.text_frame.clear()


def main():
    prs = Presentation(str(TPL))
    slide = prs.slides[0]
    by = {s.name: s for s in slide.shapes}

    # Title band (keep template placeholders)
    fill(by["Title 35"], [
        ("When do language-model routing signals help annotate microbial genes "
         "and when is sequence search enough?",
         {"size": 24, "bold": True, "space_after": 0}),
    ])
    fill(by["Text Placeholder 51"], [
        ("Anthony Wang  ·  Joint Genome Institute / Berkeley Lab  ·  July 2026",
         {"size": 15, "space_after": 2}),
        ("Phase 1C benchmark + Phase 2 sealed confirmation panel",
         {"size": 12, "color": MUTED, "space_after": 0}),
    ])
    # Collapse template text placeholders; keep title/header only.
    hide(by["Text Placeholder 50"])
    for name, sh in list(by.items()):
        if name in {"Title 35", "Text Placeholder 51"}:
            continue
        if sh.has_text_frame:
            hide(sh)

    # Geometry — equal columns.
    c = [1.25, 11.35, 21.45, 31.55]
    w = 9.55
    gap = 0.18
    y0 = 5.55
    y_end = 32.25

    def card_box(left, top, height, title, lines, *, size=12):
        cl, ct, cw, ch = section_card(slide, left, top, w, height, title)
        box(slide, cl, ct, cw, ch, lines, size=size)

    # ========== COL 1: INTRO / BACKGROUND ==========
    h1, h2, h3, h4 = 6.2, 7.0, 5.0, 7.8
    y = y0
    card_box(c[0], y, h1, "INTRO", [
        ("Microbial gene annotation still depends on finding related genes with known functions.",
         {"space_after": 5}),
        ("We tested GenomeOcean MoE routing fingerprints against amino-acid composition and DIAMOND sequence search.",
         {"space_after": 5}),
        ("Core question: where, if anywhere, does MoE add real value for product annotation?",
         {"space_after": 0}),
    ])
    y += h1 + gap
    card_box(c[0], y, h2, "BACKGROUND", [
        ("Three representation families share one annotation rule: nearest-neighbor label transfer from a labeled atlas.",
         {"space_after": 4}),
        ("1) Amino-acid composition (BC3_aa).", {"space_after": 2}),
        ("2) GenomeOcean MoE routing fingerprints.", {"space_after": 2}),
        ("3) DIAMOND protein sequence search.", {"space_after": 5}),
        ("Evaluation controls: leave_genus split and hard identity masking.", {"space_after": 0}),
    ])
    y += h2 + gap
    card_box(c[0], y, h3, "QUESTIONS", [
        ("1. Does MoE beat composition?", {"space_after": 3}),
        ("2. Does adding MoE to composition help?", {"space_after": 3}),
        ("3. How strong is DIAMOND, and where is coverage missing?", {"space_after": 3}),
        ("4. On DIAMOND gaps, does MoE beat composition?", {"space_after": 0}),
    ])
    y += h3 + gap
    card_box(c[0], y, y_end - y, "DATASETS", [
        ("Phase 1C benchmark: 20-genome panel; 4 held-out query genomes; controls = leave_genus + hard identity.",
         {"space_after": 5}),
        ("Phase 2 product panel: 150 genomes (75 development / 75 sealed confirmation), genus-disjoint.",
         {"space_after": 5}),
        ("Phase 2 sealed DIAMOND confirm passed precision-coverage.",
         {"space_after": 0}),
    ])

    # ========== COL 2: METHODS (with reserved white space) ==========
    cl, ct, cw, ch = section_card(slide, c[1], y0, w, y_end - y0, "METHODS")
    methods_text_h = ch * 0.46
    box(slide, cl, ct, cw, methods_text_h, [
        ("Phase 1C metrics:", {"bold": True, "space_after": 3}),
        ("• G1: broad top-10 retrieval accuracy under leave_genus + hard identity.", {"space_after": 2}),
        ("• G2: macro-F1 residual probe (composition vs MoE vs composition+MoE).", {"space_after": 2}),
        ("• G3: family-level DIAMOND reference with post-mask neighbor checks.", {"space_after": 5}),
        ("Phase 2 product metric:", {"bold": True, "space_after": 3}),
        ("• Sealed-panel broad precision and coverage for selective DIAMOND.", {"space_after": 2}),
        ("• Gap-arm comparison on DIAMOND-abstained genes: MoE vs composition.", {"space_after": 2}),
        ("• Report disagreement counts and genome-clustered confidence interval.", {"space_after": 0}),
    ], size=12)
    # Reserved white space for user-added methods figure.
    reserved_top = ct + methods_text_h + 0.24
    reserved_h = ch - methods_text_h - 0.24
    reserve = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(cl), Inches(reserved_top), Inches(cw), Inches(reserved_h),
    )
    reserve.fill.solid()
    reserve.fill.fore_color.rgb = WHITE
    reserve.line.color.rgb = BORDER
    reserve.line.dash_style = 5
    reserve.line.width = Pt(1.25)
    tf = reserve.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    _run(p, "Reserved for methods figure", size=14, bold=True, color=MUTED)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE

    # ========== COL 3: RESULTS (top) ==========
    h_r1, h_r2, h_r3 = 8.8, 8.8, 8.8
    y = y0
    cl, ct, cw, ch = section_card(slide, c[2], y, w, h_r1, "RESULT 1 — COMPOSITION BEATS MOE")
    pic(slide, ASSETS / "fig1_moe_vs_composition.png", cl, ct, cw, ch - 0.85)
    box(slide, cl, ct + ch - 0.8, cw, 0.8, [
        ("Pooled top-10 accuracy: composition 0.85 vs MoE 0.75; composition wins on every query genome.",
         {"size": 10, "color": MUTED, "space_after": 0}),
    ], size=10)
    y += h_r1 + gap
    cl, ct, cw, ch = section_card(slide, c[2], y, w, h_r2, "RESULT 2 — NO RESIDUAL LIFT")
    pic(slide, ASSETS / "fig2_composition_plus_moe.png", cl, ct, cw, ch - 0.85)
    box(slide, cl, ct + ch - 0.8, cw, 0.8, [
        ("Macro-F1: composition 0.186, MoE 0.073, composition+MoE 0.191 (Δ +0.005, not established).",
         {"size": 10, "color": MUTED, "space_after": 0}),
    ], size=10)
    y += h_r2 + gap
    cl, ct, cw, ch = section_card(slide, c[2], y, w, y_end - y, "RESULT 3 — DIAMOND STRONG BUT INCOMPLETE")
    pic(slide, ASSETS / "fig3_sequence_search_reference.png", cl, ct, cw, ch - 0.85)
    box(slide, cl, ct + ch - 0.8, cw, 0.8, [
        ("Family top-10: DIAMOND 0.92 vs composition 0.31 vs MoE 0.05; 40% of queries lacked full usable neighbors.",
         {"size": 10, "color": MUTED, "space_after": 0}),
    ], size=10)

    # ========== COL 4: RESULTS + CONCLUSIONS ==========
    h4a, h4b, h4c, h4d = 7.3, 7.8, 6.0, 4.9
    y = y0
    cl, ct, cw, ch = section_card(slide, c[3], y, w, h4a, "RESULT 4 — MOE NICHE IS LIMITED")
    pic(slide, ASSETS / "fig4_moe_unique_wins.png", cl, ct, cw, ch - 0.82)
    box(slide, cl, ct + ch - 0.78, cw, 0.78, [
        ("Disagreements: composition-only 787 vs MoE-only 283; MoE has a niche but remains smaller.",
         {"size": 10, "color": MUTED, "space_after": 0}),
    ], size=10)
    y += h4a + gap
    cl, ct, cw, ch = section_card(slide, c[3], y, w, h4b, "RESULT 5 — PHASE 2 SEALED CONFIRMATION")
    pic(slide, ASSETS / "fig5_diamond_selective_pass.png", cl, ct, cw, ch - 0.98)
    box(slide, cl, ct + ch - 0.92, cw, 0.92, [
        ("Selective DIAMOND: ~0.98 precision at ~0.85 coverage (pass). Gap genes (n=21,420): MoE 39% vs composition 51%; Δ(MoE−comp) ≈ −0.13, CI excludes 0.",
         {"size": 10, "color": MUTED, "space_after": 0}),
    ], size=10)
    y += h4b + gap
    card_box(c[3], y, h4c, "CONCLUSIONS", [
        ("1. MoE routing does not beat amino-acid composition for held-out nearest-neighbor annotation.",
         {"space_after": 4}),
        ("2. Adding MoE to composition does not establish residual lift.",
         {"space_after": 4}),
        ("3. DIAMOND-first selective annotation is the strongest product path.",
         {"space_after": 4}),
        ("4. On DIAMOND gap genes, composition beats MoE under current rules.",
         {"space_after": 0}),
    ], size=11.5)
    y += h4c + gap
    card_box(c[3], y, h4d, "NEXT STEPS / ACKNOWLEDGEMENTS", [
        ("Gap confirmation is complete; any further MoE work needs a new hypothesis, not product placement above composition.",
         {"space_after": 5}),
        ("Acknowledgements: [AW to fill names, compute support, collaborators, funding].",
         {"size": 11, "space_after": 0}),
    ])

    while len(prs.slides) > 1:
        rId = prs.slides._sldIdLst[-1].rId
        prs.part.drop_rel(rId)
        del prs.slides._sldIdLst[-1]

    prs.save(str(OUT))

    # overlap audit (ignore collapsed placeholders)
    rects = []
    for sh in prs.slides[0].shapes:
        if sh.width < Emu(50000) or sh.height < Emu(50000):
            continue
        if sh.has_text_frame or sh.shape_type == MSO_SHAPE_TYPE.PICTURE or sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
            rects.append((getattr(sh, "name", "?"), sh.left, sh.top, sh.left + sh.width, sh.top + sh.height))
    n_ov = 0
    for i, (n1, l1, t1, r1, b1) in enumerate(rects):
        for n2, l2, t2, r2, b2 in rects[i + 1:]:
            if l1 < r2 and l2 < r1 and t1 < b2 and t2 < b1:
                ol = (min(r1, r2) - max(l1, l2)) / 914400
                ot = (min(b1, b2) - max(t1, t2)) / 914400
                if ol > 0.2 and ot > 0.2:
                    # headers touching body by <0.05 is ok; flag real overlaps
                    if ot > 0.25:
                        n_ov += 1
                        print(f"WARN {n1} x {n2} {ol:.2f}x{ot:.2f}")
    print(f"wrote {OUT} ({OUT.stat().st_size/1024:.0f} KB) overlaps_flagged={n_ov}")


if __name__ == "__main__":
    main()
