#!/usr/bin/env python3
"""Fill JGI 42×36 poster — clean 4-column layout with non-overlapping figures."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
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
HDR = RGBColor(0x44, 0x68, 0x7D)
BORDER = RGBColor(0xB0, 0xB0, 0xB0)
PANEL = RGBColor(0xFF, 0xFF, 0xFF)

BAR_H = 0.46
PAD = 0.14
GAP = 0.22

# Column geometry (inches)
COL_X = [1.25, 11.35, 21.45, 31.55]
COL_W = 9.55
Y0 = 5.55
Y_FOOTER = 31.10
FOOTER_H = 1.50
CONTENT_H = Y_FOOTER - Y0 - 0.12  # small bottom breathing room before footer


def _run(p, text, *, size, bold=False, color=BLACK):
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    r.font.name = "Calibri"


def _textbox(slide, left, top, width, height, lines, *, size=11):
    sh = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = sh.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.03)
    tf.margin_bottom = Inches(0.03)
    first = True
    for item in lines:
        text, kw = item if isinstance(item, tuple) else (item, {})
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(kw.get("space_after", 5))
        p.line_spacing = 1.12
        _run(
            p, text,
            size=kw.get("size", size),
            bold=kw.get("bold", False),
            color=kw.get("color", BLACK),
        )
    return sh


def _section_card(slide, left, top, width, height, title):
    panel = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height),
    )
    panel.fill.solid()
    panel.fill.fore_color.rgb = PANEL
    panel.line.color.rgb = BORDER
    panel.line.width = Pt(1.0)

    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(BAR_H),
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = HDR
    bar.line.color.rgb = HDR
    bar.line.width = Pt(1.0)
    tf = bar.text_frame
    tf.clear()
    tf.margin_left = Inches(0.08)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    _run(p, title, size=12.5, bold=True, color=WHITE)

    cl = left + PAD
    ct = top + BAR_H + PAD
    cw = width - 2 * PAD
    ch = height - BAR_H - 2 * PAD
    return cl, ct, cw, ch


def _fit_picture(slide, path: Path, left, top, box_w, box_h):
    """Place image centered in box, preserving aspect ratio."""
    if not path.is_file():
        return None
    iw, ih = Image.open(path).size
    aspect = iw / ih
    box_aspect = box_w / box_h
    if aspect >= box_aspect:
        pic_w = box_w
        pic_h = box_w / aspect
    else:
        pic_h = box_h
        pic_w = box_h * aspect
    pic_l = left + (box_w - pic_w) / 2
    pic_t = top + (box_h - pic_h) / 2
    return slide.shapes.add_picture(
        str(path), Inches(pic_l), Inches(pic_t), Inches(pic_w), Inches(pic_h),
    )


def _text_card(slide, col, top, height, title, lines, *, size=11):
    cl, ct, cw, ch = _section_card(slide, col, top, COL_W, height, title)
    _textbox(slide, cl, ct, cw, ch, lines, size=size)


def _figure_card(slide, col, top, height, title, fig_path, caption, *, caption_h=0.88):
    cl, ct, cw, ch = _section_card(slide, col, top, COL_W, height, title)
    gap = 0.20
    fig_h = max(ch - caption_h - gap, 1.0)
    _fit_picture(slide, fig_path, cl, ct, cw, fig_h)
    cap_top = ct + fig_h + gap
    _textbox(
        slide, cl, cap_top, cw, caption_h,
        [(caption, {"size": 9.5, "color": MUTED, "space_after": 0})],
        size=9.5,
    )


def _blank_card(slide, left, top, width, height, title):
    cl, ct, cw, ch = _section_card(slide, left, top, width, height, title)
    return cl, ct, cw, ch


def _hide(sh):
    sh.left = Emu(0)
    sh.top = Emu(0)
    sh.width = Emu(1)
    sh.height = Emu(1)
    if sh.has_text_frame:
        sh.text_frame.clear()


def _audit(slide):
    """Flag figure/caption overlaps within the same result card (same column)."""
    items = []
    for sh in slide.shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            items.append(("pic", sh.left, sh.top, sh.top + sh.height, sh.name))
        elif sh.has_text_frame:
            t = sh.text_frame.text.strip()
            if t and not (len(t) < 55 and t.isupper()):
                if any(k in t for k in ("accuracy", "ΔF1", "DIAMOND", "787", "precision", "0.92")):
                    items.append(("cap", sh.left, sh.top, sh.top + sh.height, t[:36]))
    bad = []
    pics = [x for x in items if x[0] == "pic"]
    caps = [x for x in items if x[0] == "cap"]
    for _, pl, pt, pb, pn in pics:
        for _, cl, ct, cb, txt in caps:
            if abs(pl - cl) > Emu(int(0.5 * 914400)):
                continue
            if pb > ct + Emu(int(0.03 * 914400)):
                bad.append((pn, (pb - ct) / 914400, txt))
    return bad


def main():
    prs = Presentation(str(TPL))
    slide = prs.slides[0]
    by = {s.name: s for s in slide.shapes}

    for name, sh in list(by.items()):
        if name in {"Title 35", "Text Placeholder 51"}:
            continue
        if sh.has_text_frame:
            _hide(sh)

    c = COL_X
    # ---- Column 1: context ----
    h_intro, h_bg, h_obj = 5.8, 6.8, CONTENT_H - 5.8 - 6.8 - 2 * GAP
    y = Y0
    _text_card(slide, c[0], y, h_intro, "INTRODUCTION", [
        ("Annotating microbial genes still depends on transferring labels from related sequences.",
         {"space_after": 6}),
        ("We tested GenomeOcean MoE routing fingerprints against amino-acid composition and DIAMOND search.",
         {"space_after": 6}),
        ("Core question: where does MoE add real value for product annotation?",
         {"space_after": 0}),
    ], size=11)
    y += h_intro + GAP
    _text_card(slide, c[0], y, h_bg, "BACKGROUND", [
        ("Three signals share one rule: nearest-neighbor label transfer from a labeled atlas.",
         {"space_after": 5}),
        ("• Amino-acid composition", {"space_after": 3}),
        ("• GenomeOcean MoE routing fingerprints", {"space_after": 3}),
        ("• DIAMOND protein sequence search", {"space_after": 5}),
        ("Controls: leave-genus holdout and hard identity masking.", {"space_after": 0}),
    ], size=11)
    y += h_bg + GAP
    _text_card(slide, c[0], y, h_obj, "OBJECTIVES & DATA", [
        ("Objectives:", {"bold": True, "space_after": 4}),
        ("1. Compare MoE vs composition on held-out tests.", {"space_after": 3}),
        ("2. Test residual / concatenated MoE gains.", {"space_after": 3}),
        ("3. Quantify DIAMOND strength and neighbor gaps.", {"space_after": 3}),
        ("4. Evaluate selective DIAMOND on sealed genomes.", {"space_after": 7}),
        ("Data:", {"bold": True, "space_after": 4}),
        ("Phase 1C: 20-genome panel, 4 held-out queries.", {"space_after": 3}),
        ("Phase 2: 150 genus-disjoint genomes (75 dev / 75 confirm).", {"space_after": 0}),
    ], size=10.5)

    # ---- Column 2: methods + reserved figure space ----
    cl, ct, cw, ch = _section_card(slide, c[1], Y0, COL_W, CONTENT_H, "METHODS")
    text_h = ch * 0.38
    _textbox(slide, cl, ct, cw, text_h, [
        ("Phase 1C metrics:", {"bold": True, "space_after": 4}),
        ("• G1: top-10 accuracy (leave-genus, hard identity).", {"space_after": 3}),
        ("• G2: macro-F1 residual probe (comp / MoE / comp+MoE).", {"space_after": 3}),
        ("• G3: DIAMOND family reference with neighbor checks.", {"space_after": 6}),
        ("Phase 2 product:", {"bold": True, "space_after": 4}),
        ("• DIAMOND-first selective call / abstain on sealed panel.", {"space_after": 3}),
        ("• Gap genes: paired MoE vs composition comparison.", {"space_after": 0}),
    ], size=10.5)

    reserve_gap = 0.20
    reserve_top = ct + text_h + reserve_gap
    reserve_h = ch - text_h - reserve_gap
    reserve = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(cl), Inches(reserve_top), Inches(cw), Inches(reserve_h),
    )
    reserve.fill.solid()
    reserve.fill.fore_color.rgb = WHITE
    reserve.line.color.rgb = BORDER
    reserve.line.dash_style = 5
    reserve.line.width = Pt(1.0)
    tf = reserve.text_frame
    tf.clear()
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    _run(p, "Reserved for methods figure", size=13, bold=True, color=MUTED)

    # ---- Column 3: results 1–3 ----
    h_r = (CONTENT_H - 2 * GAP) / 3
    y = Y0
    _figure_card(
        slide, c[2], y, h_r,
        "RESULT 1 — COMPOSITION BEATS MOE",
        ASSETS / "fig1_moe_vs_composition.png",
        "Pooled top-10 accuracy: composition 0.85 vs MoE 0.75 on every query genome.",
        caption_h=0.72,
    )
    y += h_r + GAP
    _figure_card(
        slide, c[2], y, h_r,
        "RESULT 2 — NO RESIDUAL LIFT",
        ASSETS / "fig2_composition_plus_moe.png",
        "Comp.+MoE ΔF1 = +0.005 (not established); MoE alone is far below composition.",
        caption_h=0.72,
    )
    y += h_r + GAP
    _figure_card(
        slide, c[2], y, h_r,
        "RESULT 3 — DIAMOND STRONG BUT INCOMPLETE",
        ASSETS / "fig3_sequence_search_reference.png",
        "DIAMOND 0.92 vs composition 0.31 vs MoE 0.05; ~40% lack full neighbor sets.",
        caption_h=0.72,
    )

    # ---- Column 4: results 4–5 + conclusions ----
    h4a, h4b = 7.6, 8.2
    h4c = CONTENT_H - h4a - h4b - 2 * GAP
    y = Y0
    _figure_card(
        slide, c[3], y, h4a,
        "RESULT 4 — MOE NICHE IS LIMITED",
        ASSETS / "fig4_moe_unique_wins.png",
        "Composition-only wins 787 vs MoE-only 283 among disagreements.",
        caption_h=0.72,
    )
    y += h4a + GAP
    _figure_card(
        slide, c[3], y, h4b,
        "RESULT 5 — SEALED CONFIRMATION",
        ASSETS / "fig5_diamond_selective_pass.png",
        "Selective DIAMOND: ~0.98 precision, ~0.85 coverage. Gap genes (n=21,420): MoE 39% vs comp 51%.",
        caption_h=0.95,
    )
    y += h4b + GAP
    _text_card(slide, c[3], y, h4c, "CONCLUSIONS", [
        ("1. MoE routing does not beat composition for held-out annotation.", {"space_after": 5}),
        ("2. Adding MoE does not establish residual lift.", {"space_after": 5}),
        ("3. DIAMOND-first selective annotation is the strongest product path.", {"space_after": 5}),
        ("4. On DIAMOND gaps, composition beats MoE under current rules.", {"space_after": 0}),
    ], size=11)

    # ---- Footer: blank acknowledgements & references ----
    foot_w = c[2] - c[0] - GAP
    _blank_card(slide, c[0], Y_FOOTER, foot_w, FOOTER_H, "ACKNOWLEDGEMENTS")
    ref_left = c[2] + GAP
    ref_w = (42.0 - 1.25) - ref_left
    _blank_card(slide, ref_left, Y_FOOTER, ref_w, FOOTER_H, "REFERENCES")

    while len(prs.slides) > 1:
        rId = prs.slides._sldIdLst[-1].rId
        prs.part.drop_rel(rId)
        del prs.slides._sldIdLst[-1]

    prs.save(str(OUT))
    bad = _audit(prs.slides[0])
    for pn, overlap, txt in bad:
        print(f"WARN fig/caption overlap {pn}: {overlap:.2f}\" ({txt})")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB) content_overlaps={len(bad)}")


if __name__ == "__main__":
    main()
