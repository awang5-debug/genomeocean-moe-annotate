#!/usr/bin/env python3
"""Fill official JGI 42×36 poster template with non-overlapping content.

Uses the branded slide chrome from
JGI_Poster_Horizontal_42x36_Feb2025.pptx and places content in measured
boxes so text/figures do not stack.
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TPL = HERE / "JGI_Poster_Horizontal_42x36_Feb2025.pptx"
OUT = HERE / "JGI_Poster_GenomeOcean_MoE_42x36.pptx"
FIGS = REPO / "phase0" / "reports" / "figures"

BLACK = RGBColor(0x1A, 0x1A, 0x1A)
MUTED = RGBColor(0x4A, 0x55, 0x60)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HEADER_BG = RGBColor(0x2E, 0x7D, 0x32)  # template green-ish headers


def _run(p, text, *, size, bold=False, color=BLACK):
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"
    return run


def set_lines(shape, lines, *, size=14, color=BLACK):
    """lines: str or (str, kwargs)."""
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = None
    first = True
    for item in lines:
        if isinstance(item, tuple):
            text, kw = item
        else:
            text, kw = item, {}
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(kw.get("space_after", 6))
        p.level = 0
        # clear any default run
        if p.runs:
            p.clear()
        _run(
            p, text,
            size=kw.get("size", size),
            bold=kw.get("bold", False),
            color=kw.get("color", color),
        )


def add_box(slide, left, top, width, height, lines, *, size=14, fill=None):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    try:
        tf.auto_size = None
    except Exception:
        pass
    set_lines(box, lines, size=size)
    if fill is not None:
        box.fill.solid()
        box.fill.fore_color.rgb = fill
    return box


def add_header_bar(slide, left, top, width, title):
    # thin title bar matching template section headers
    shape = slide.shapes.add_shape(
        1,  # MSO_SHAPE.RECTANGLE
        Inches(left), Inches(top), Inches(width), Inches(0.48),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(0x1F, 0x6B, 0x3A)
    shape.line.fill.background()
    tf = shape.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    _run(p, "  " + title, size=14, bold=True, color=WHITE)
    return shape


def hide_placeholder(shape):
    """Collapse unused template placeholders so they cannot cover content."""
    shape.left = Emu(0)
    shape.top = Emu(0)
    shape.width = Emu(1)
    shape.height = Emu(1)
    if shape.has_text_frame:
        shape.text_frame.clear()


def main():
    prs = Presentation(str(TPL))
    slide = prs.slides[0]
    by = {sh.name: sh for sh in slide.shapes}

    # Keep title / author / goal band; clear other placeholders.
    set_lines(by["Title 35"], [
        ("Coverage-aware functional annotation of microbial genes: "
         "GenomeOcean MoE routing vs composition, and a DIAMOND-first Phase 2 product",
         {"size": 26, "bold": True, "space_after": 0}),
    ])
    set_lines(by["Text Placeholder 51"], [
        ("Anthony Wang  ·  Joint Genome Institute / Berkeley Lab  ·  July 2026",
         {"size": 16, "space_after": 4}),
        ("Phase 1C closeout + Phase 2 panel (150 genomes) in progress  ·  "
         "branch retrieval-based-pipeline-awang",
         {"size": 13, "color": MUTED, "space_after": 0}),
    ])
    set_lines(by["Text Placeholder 50"], [
        ("Goal: an honest coverage-aware CDS annotator. Prefer methods that raise coverage "
         "without breaking a precision floor. Do not ship MoE above composition from Phase 1C "
         "alone. Phase 2 frame: DIAMOND-first; MoE only on formal gaps "
         "(hypothesis DIAMOND→MoE(F7_pca20)→BC3 — tip = planning/coding, not product lock).",
         {"size": 14, "space_after": 0}),
    ])

    for name, sh in list(by.items()):
        if name in {"Title 35", "Text Placeholder 50", "Text Placeholder 51"}:
            continue
        if sh.has_text_frame:
            hide_placeholder(sh)

    # Column geometry (inches) — 4-col template, margins ~1.25"
    c1, c2, c3, c4 = 1.30, 11.30, 21.30, 31.30
    cw = 9.40
    y0 = 6.55  # below intro band
    y_footer = 32.4

    # ----- Col 1: Background + RQs -----
    add_header_bar(slide, c1, y0, cw, "BACKGROUND")
    add_box(slide, c1, y0 + 0.55, cw, 8.0, [
        ("GenomeOcean MoE models expose routing fingerprints (which experts fire per gene). "
         "A product hypothesis is that similar routing implies similar function, so unlabeled "
         "CDS can be annotated by nearest-neighbor label transfer from a labeled atlas.",
         {"space_after": 8}),
        ("We compare MoE routing views to a strong control: BC3_aa (20-D amino-acid composition). "
         "Evaluation uses leave_genus (query genus banned from the atlas) and hard identity "
         "(MMseqs cluster-70 mates removed before kNN).",
         {"space_after": 8}),
        ("Related work asks whether routing clusters with biology. This project asks whether "
         "that geometry yields a better functional annotator than composition under the same splits.",
         {"space_after": 0}),
    ], size=13)

    add_header_bar(slide, c1, 15.4, cw, "RESEARCH QUESTIONS")
    add_box(slide, c1, 15.95, cw, 15.8, [
        ("RQ1 (Phase 1C · G1). Does frozen MoE routing (primary view F7_pca20) beat BC3_aa "
         "on leave_genus · hard · hit@10 (broad labels)?",
         {"space_after": 7}),
        ("RQ2 (G2). After BC3, does a preregistered linear PCA residual probe add lift?",
         {"space_after": 7}),
        ("RQ3. Is there an exploratory MoE-only niche (win/harm) worth confirming on a sealed panel?",
         {"space_after": 7}),
        ("RQ4 (Phase 2). Can a DIAMOND-first selective annotator meet broad precision–coverage, "
         "with MoE only on DIAMOND gaps?",
         {"space_after": 10}),
        ("Binding decision from Phase 0–1C: replace BC3 with MoE routing = No "
         "(G1 Fail; G2 did not establish residual lift). Phase 2 tests a DIAMOND-first product "
         "on a genus-disjoint 75/75 development–confirmation panel.",
         {"space_after": 0}),
    ], size=13)

    # ----- Col 2: Methods -----
    add_header_bar(slide, c2, y0, cw, "METHODS")
    add_box(slide, c2, y0 + 0.55, cw, y_footer - (y0 + 0.55), [
        ("Phase 1C panel: 20 reference genomes. Primary metric: hit@10. "
         "Paired Δ = MoE − BC3 with confidence intervals. "
         "Confirmatory view: F7_pca20. Control: BC3_aa. "
         "DIAMOND blastp is a sequence-search reference (G3), not a Pass gate.",
         {"space_after": 8}),
        ("Win rule (G1): Δ>0 with CI_lo>0 (and preregistered sign test). "
         "Confirmatory endpoint = broad function; family metrics are supporting only.",
         {"space_after": 8}),
        ("Phase 2 panel (frozen): 150 genus-disjoint genomes "
         "(75 development / 75 sealed confirmation). Phase 1C genera excluded. "
         "panel_sha256 = 0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449.",
         {"space_after": 8}),
        ("Phase 2 processing (LRC): CDS extract → broad labels → MMseqs identity "
         "90/70/50 → DIAMOND-dev (leave_genus, hard) with bitscore + query cover "
         "for fail-closed gap rules.",
         {"space_after": 8}),
        ("Counts: 575,500 CDS rows; 562,550 eligible; all eligible have cluster_70; "
         "all rows have broad labels.",
         {"space_after": 8}),
        ("Gap rule (prereg): abstain OR post-mask < k OR bitscore/cover below "
         "development-locked thresholds. MoE/GO Pass requires gap_gate.beats_bc3 "
         "and confirmation CI_lo > 0. Locked MoE gap view: F7_pca20.",
         {"space_after": 0}),
    ], size=13)

    # ----- Col 3: Results (text top, figures below — no overlap) -----
    add_header_bar(slide, c3, y0, cw, "RESULTS — PHASE 1C")
    add_box(slide, c3, y0 + 0.55, cw, 6.6, [
        ("G1 FAIL (leave_genus · hard · broad · n=5,063). "
         "F7_pca20 hit@10 = 0.7537 vs BC3_aa = 0.8532; "
         "Δ = −0.0995; 95% CI [−0.1118, −0.0875]. Genome W/L/T = 0/4/0.",
         {"space_after": 7}),
        ("G2 FAIL. Linear PCA-20 residual probe did not establish lift (CI includes 0).",
         {"space_after": 7}),
        ("Win/harm (exploratory, not a product lock) — F7_pca20 · broad · hard: "
         "MoE-only 283; BC3-only 787; both 3,533; neither 460. "
         "Multi-metric MoE wins on 4/4 query genomes. "
         "Science-lead tip AW/2026-07-17: planning/coding only.",
         {"space_after": 0}),
    ], size=13)

    # Single figure with clear caption space (avoid stacking two large plots)
    fig3 = FIGS / "fig3_moe_vs_bc3_final.png"
    if fig3.is_file():
        slide.shapes.add_picture(
            str(fig3), Inches(c3), Inches(14.0), width=Inches(cw), height=Inches(9.5),
        )
    add_box(slide, c3, 23.7, cw, 2.2, [
        ("Figure. Earlier Phase 0/1 summary: MoE vs BC3_aa across settings "
         "(directionally consistent with G1). Phase 1C confirmatory numbers above "
         "use F7_pca20 specifically (hit@10 0.7537 vs 0.8532).",
         {"size": 11, "color": MUTED, "space_after": 0}),
    ], size=11)

    add_header_bar(slide, c3, 26.2, cw, "RESULTS — PHASE 2 STATUS")
    add_box(slide, c3, 26.75, cw, 5.4, [
        ("Genome download: done (150 FASTA + 150 GFF).", {"space_after": 4}),
        ("CDS extract: done (575,500 / 562,550 eligible).", {"space_after": 4}),
        ("Broad labels: done (575,500).", {"space_after": 4}),
        ("Identity clusters 90/70/50: done (562,550 with cluster_70).", {"space_after": 4}),
        ("DIAMOND-dev: running on LRC (leave_genus · hard · bitscore+qcov).", {"space_after": 4}),
        ("Calibrate / evaluate-dev / confirm: next after DIAMOND-dev.", {"space_after": 0}),
    ], size=13)

    # ----- Col 4: Discussion / Next / Ack -----
    add_header_bar(slide, c4, y0, cw, "DISCUSSION")
    add_box(slide, c4, y0 + 0.55, cw, 8.0, [
        ("What we can say: frozen MoE routing is not a primary replacement for composition "
         "under honest genus/identity controls. BC3_aa remains the stronger default kNN "
         "annotator on this panel.",
         {"space_after": 8}),
        ("An exploratory MoE-only niche exists and motivates a Phase 2 confirmation arm "
         "(DIAMOND_MoE_BC3 / F7_pca20). That tip is not a deployment decision and does "
         "not reverse G1 Fail.",
         {"space_after": 8}),
        ("What we cannot say yet: Phase 2 product Pass/Fail; MoE above BC3 on DIAMOND gaps; "
         "GO-hidden or protein-LM as Pass gates.",
         {"space_after": 0}),
    ], size=13)

    add_header_bar(slide, c4, 15.4, cw, "NEXT STEPS")
    add_box(slide, c4, 15.95, cw, 10.5, [
        ("1. Finish DIAMOND-dev; calibrate selective thresholds on development only.",
         {"space_after": 6}),
        ("2. Evaluate-dev on broad precision–coverage; freeze gap_rule_sha256.",
         {"space_after": 6}),
        ("3. One-shot DIAMOND-confirm on sealed 75 genomes (no retune).",
         {"space_after": 6}),
        ("4. MoE/GO-hidden only on formal gaps; attach gap_gate vs BC3.",
         {"space_after": 6}),
        ("5. Coder’s summary → reviewer critique before any product wording.",
         {"space_after": 0}),
    ], size=13)

    add_header_bar(slide, c4, 27.0, cw, "ACKNOWLEDGEMENTS")
    add_box(slide, c4, 27.55, cw, 4.5, [
        ("[PLACEHOLDER — AW to fill]", {"bold": True, "space_after": 6}),
        ("We thank ________________ for guidance; ________________ for LRC/Dori "
         "compute; and ________________ for GenomeOcean / routing collaboration. "
         "Funding: ________________.",
         {"space_after": 6}),
        ("Institutional DOE/JGI contract acknowledgement remains in the template footer.",
         {"size": 11, "color": MUTED, "space_after": 0}),
    ], size=12)

    # Keep only slide 0
    while len(prs.slides) > 1:
        rId = prs.slides._sldIdLst[-1].rId
        prs.part.drop_rel(rId)
        del prs.slides._sldIdLst[-1]

    prs.save(str(OUT))

    # Overlap check
    rects = []
    for sh in prs.slides[0].shapes:
        if sh.width < Emu(1000) or sh.height < Emu(1000):
            continue
        if sh.has_text_frame or sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            rects.append((sh.name or "shape", sh.left, sh.top,
                          sh.left + sh.width, sh.top + sh.height))
    overlaps = 0
    for i, (n1, l1, t1, r1, b1) in enumerate(rects):
        for n2, l2, t2, r2, b2 in rects[i + 1:]:
            if l1 < r2 and l2 < r1 and t1 < b2 and t2 < b1:
                ol = (min(r1, r2) - max(l1, l2)) / 914400
                ot = (min(b1, b2) - max(t1, t2)) / 914400
                if ol > 0.15 and ot > 0.15:
                    overlaps += 1
                    print(f"WARN overlap {n1} x {n2} ({ol:.2f}x{ot:.2f} in)")
    print(f"wrote {OUT} ({OUT.stat().st_size/1024:.0f} KB); overlaps={overlaps}")


if __name__ == "__main__":
    main()
