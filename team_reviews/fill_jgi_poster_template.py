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
        ("Coverage-aware functional annotation of microbial genes: "
         "GenomeOcean MoE routing vs composition, and a DIAMOND-first Phase 2 product",
         {"size": 24, "bold": True, "space_after": 0}),
    ])
    fill(by["Text Placeholder 51"], [
        ("Anthony Wang  ·  Joint Genome Institute / Berkeley Lab  ·  July 2026",
         {"size": 15, "space_after": 2}),
        ("Phase 1C G1–G3 closeout + Phase 2 panel (150 genomes)  ·  "
         "branch retrieval-based-pipeline-awang",
         {"size": 12, "color": MUTED, "space_after": 0}),
    ])
    # Collapse the wide goal band — move goal into col1 summary to free vertical space
    hide(by["Text Placeholder 50"])
    for name, sh in list(by.items()):
        if name in {"Title 35", "Text Placeholder 51"}:
            continue
        if sh.has_text_frame:
            hide(sh)

    # Geometry — equal columns; each block is an enclosed template-style card
    c = [1.25, 11.35, 21.45, 31.55]
    w = 9.55
    gap = 0.18
    y0 = 5.55
    y_end = 32.25

    def card_box(left, top, height, title, lines, *, size=12):
        cl, ct, cw, ch = section_card(slide, left, top, w, height, title)
        box(slide, cl, ct, cw, ch, lines, size=size)

    # ========== COL 1 ==========
    h1, h2, h3, h4 = 5.9, 5.5, 6.8, 5.7
    y = y0
    card_box(c[0], y, h1, "CONTEXT", [
        ("GenomeOcean MoE exposes routing fingerprints — which experts fire for each gene. "
         "We test whether that geometry supports product-style functional annotation via "
         "nearest-neighbor label transfer from a labeled atlas.",
         {"space_after": 5}),
        ("Strong control: BC3_aa (20-D amino-acid composition). "
         "Honest evaluation: leave_genus + hard identity (MMseqs cluster-70 mates removed).",
         {"space_after": 5}),
        ("Phase 0–1 already answered replace-BC3-with-MoE = No. "
         "Phase 1C asks whether geometry/residuals rescue that result; Phase 2 reframes "
         "the product as DIAMOND-first with MoE only on formal gaps.",
         {"space_after": 0}),
    ])
    y += h1 + gap
    card_box(c[0], y, h2, "SUMMARY", [
        ("G1 FAIL: F7_pca20 loses to BC3 on broad hit@10 "
         "(0.7537 vs 0.8532; Δ=−0.0995).",
         {"space_after": 5}),
        ("G2 FAIL: concatenating F7_pca20 to BC3 does not establish residual lift "
         "(Δ macro-F1=0.0049; CI includes 0).",
         {"space_after": 5}),
        ("G3 incomplete: DIAMOND is a strong sequence reference on family labels, "
         "but 40% of queries lack full post-mask top-10 — descriptive only.",
         {"space_after": 5}),
        ("Implication: do not ship MoE routing as primary annotator; "
         "pursue DIAMOND-first Phase 2 with MoE only on gaps (hypothesis).",
         {"space_after": 0}),
    ])
    y += h2 + gap
    card_box(c[0], y, h3, "RESEARCH QUESTIONS", [
        ("1. Does frozen MoE routing (F7_pca20) beat BC3_aa under leave_genus · hard?",
         {"space_after": 5}),
        ("2. After BC3, does a linear PCA residual/sidecar probe add lift?",
         {"space_after": 5}),
        ("3. As a sequence reference, where does DIAMOND sit vs MoE/BC3 (family)?",
         {"space_after": 5}),
        ("4. Is there an MoE-only niche worth confirming on a sealed Phase 2 panel?",
         {"space_after": 5}),
        ("5. Can a DIAMOND-first selective annotator meet broad precision–coverage "
         "with MoE only on DIAMOND gaps?",
         {"space_after": 0}),
    ])
    y += h3 + gap
    card_box(c[0], y, y_end - y, "PHASE 2 STATUS", [
        ("Panel frozen: 150 genus-disjoint genomes (75/75). SHA 0ee71c34…",
         {"space_after": 4}),
        ("Extract: 575,500 CDS / 562,550 eligible.", {"space_after": 4}),
        ("Labels + identity 90/70/50: done (all eligible have cluster_70).",
         {"space_after": 4}),
        ("DIAMOND-dev: running on LRC (leave_genus · hard · bitscore+qcov).",
         {"space_after": 4}),
        ("Next: calibrate → evaluate-dev → sealed confirm → gap MoE.",
         {"space_after": 0}),
    ])

    # ========== COL 2: METHODS (one tall enclosed card) ==========
    cl, ct, cw, ch = section_card(slide, c[1], y0, w, y_end - y0, "METHODS")
    box(slide, cl, ct, cw, ch, [
        ("Phase 1C panel: 20 reference genomes.", {"bold": True, "space_after": 3}),
        ("Primary metric: retrieval hit@10. Paired Δ = method − BC3 with CIs. "
         "Confirmatory MoE view: F7_pca20. Control: BC3_aa.",
         {"space_after": 7}),
        ("G1 geometry gate: leave_genus · hard · broad · n≥500. "
         "Pass requires Δ>0 and CI_lo>0 (plus preregistered sign test).",
         {"space_after": 7}),
        ("G2 residual probe: leave-one-genome CV; fold-fit PCA-20; "
         "balanced multinomial logistic regression; endpoint broad macro-F1. "
         "Compare BC3 vs F7_pca20 vs concat(BC3, F7_pca20).",
         {"space_after": 7}),
        ("G3 DIAMOND reference: blastp vs same leave_genus family atlas; "
         "over-fetch 1000 targets; post-mask to top-10. "
         "Descriptive reference — not a MoE Pass gate. Incomplete if many "
         "queries have <10 post-mask neighbors.",
         {"space_after": 7}),
        ("Win/harm (exploratory): MoE-only vs BC3-only contrasts on F7_pca20; "
         "multi-metric wins counted per genome. Tip AW/2026-07-17 = planning/"
         "coding for DIAMOND→MoE→BC3 — not a product lock.",
         {"space_after": 7}),
        ("Phase 2 gap rule (prereg): abstain OR post-mask < k OR bitscore/cover "
         "below development-locked thresholds. MoE/GO Pass needs "
         "gap_gate.beats_bc3 and confirmation CI_lo>0.",
         {"space_after": 7}),
        ("Family metrics are supporting only. Confirmatory product endpoint "
         "for Phase 2 is broad precision–coverage.",
         {"space_after": 0}),
    ], size=12)

    # ========== COL 3: RESULTS (one enclosed card; figures inside) ==========
    cl, ct, cw, ch = section_card(slide, c[2], y0, w, y_end - y0, "RESULTS — PHASE 1C")
    # Pack four figures + captions inside the card
    fig_h = 4.85
    cap_h = 0.72
    yy = ct
    for img, caption in [
        (ASSETS / "poster_g1_hit10.png",
         "G1 FAIL. No MoE view beat BC3; genome W/L/T = 0/4/0."),
        (ASSETS / "poster_g2_residual.png",
         "G2 FAIL. Concat macro-F1 0.1908 vs BC3 0.1860; CI includes 0."),
        (ASSETS / "poster_g3_diamond.png",
         "G3 incomplete. DIAMOND hit@10=0.918 (family); not a Pass gate."),
        (ASSETS / "poster_winharm.png",
         "Win/harm exploratory niche — multi-metric MoE wins on 4/4 genomes."),
    ]:
        pic(slide, img, cl, yy, cw, fig_h)
        yy += fig_h + 0.02
        box(slide, cl, yy, cw, cap_h, [
            (caption, {"size": 10, "color": MUTED, "space_after": 0}),
        ], size=10)
        yy += cap_h + 0.08

    # ========== COL 4 ==========
    h_c, h_n = 8.0, 8.0
    y = y0
    card_box(c[3], y, h_c, "CONCLUSIONS", [
        ("Frozen GenomeOcean MoE routing should not replace BC3_aa as a primary "
         "functional annotator under leave_genus · hard.",
         {"space_after": 6}),
        ("Geometry (G1) and residual (G2) probes both Fail; DIAMOND (G3) shows "
         "sequence search can be strong but is incomplete here and is not a MoE gate.",
         {"space_after": 6}),
        ("An exploratory MoE-only niche exists (win/harm; 4/4 genomes) and motivates "
         "a Phase 2 confirmation arm — it does not reverse G1 Fail.",
         {"space_after": 6}),
        ("Product reframing: DIAMOND-first selective annotation; MoE (F7_pca20) "
         "only on formal DIAMOND gaps; BC3 as fallback. Tip = planning/coding only.",
         {"space_after": 0}),
    ])
    y += h_c + gap
    card_box(c[3], y, h_n, "NEXT STEPS", [
        ("1. Finish DIAMOND-dev on the 150-genome panel; lock calibration on "
         "development only.",
         {"space_after": 5}),
        ("2. Evaluate-dev: broad precision–coverage; freeze gap_rule_sha256.",
         {"space_after": 5}),
        ("3. One-shot DIAMOND-confirm on sealed 75 genomes (no retune).",
         {"space_after": 5}),
        ("4. MoE/GO-hidden only on formal gaps; attach gap_gate vs BC3 "
         "(requires CI_lo>0 for Pass).",
         {"space_after": 5}),
        ("5. Coder’s summary → reviewer critique before any product wording.",
         {"space_after": 0}),
    ])
    y += h_n + gap
    card_box(c[3], y, y_end - y, "ACKNOWLEDGEMENTS", [
        ("[PLACEHOLDER — AW to fill]", {"bold": True, "space_after": 6}),
        ("We thank ________________ for guidance; ________________ for LRC/Dori "
         "compute and support; and ________________ for GenomeOcean / routing "
         "collaboration. Funding: ________________.",
         {"space_after": 6}),
        ("Institutional DOE/JGI contract text remains in the template footer.",
         {"size": 11, "color": MUTED, "space_after": 0}),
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
