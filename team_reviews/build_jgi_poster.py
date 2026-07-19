#!/usr/bin/env python3
"""Build a JGI-style landscape poster (PDF) for the GenomeOcean MoE annotator project.

Output: team_reviews/JGI_poster_genomeocean_moe.pdf (36 in × 24 in)
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import Color, HexColor, white, black
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image,
    KeepTogether, HRFlowable, Frame, PageTemplate, BaseDocTemplate,
    FrameBreak, NextPageTemplate,
)
from reportlab.platypus.doctemplate import PageTemplate, BaseDocTemplate
from reportlab.pdfgen import canvas

REPO = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "JGI_poster_genomeocean_moe.pdf"
FIGS = REPO / "phase0" / "reports" / "figures"
ASSETS = Path(__file__).resolve().parent / "poster_assets"

# JGI-ish slate from slide template
JGI = HexColor("#386079")
JGI_DARK = HexColor("#1F3A4A")
JGI_LIGHT = HexColor("#E8EEF2")
ACCENT = HexColor("#C45C26")  # terracotta accent for section rules (not purple)
MUTED = HexColor("#4A5560")
CARD = HexColor("#F7F9FB")
LINE = HexColor("#CED2D7")

W = 36 * inch
H = 24 * inch
MARGIN = 0.45 * inch
GUTTER = 0.28 * inch
HEADER_H = 2.15 * inch
FOOTER_H = 1.35 * inch


def _styles():
    return {
        "title": ParagraphStyle(
            "title", fontName="Helvetica-Bold", fontSize=28, leading=32,
            textColor=white, alignment=TA_LEFT,
        ),
        "subtitle": ParagraphStyle(
            "subtitle", fontName="Helvetica", fontSize=12, leading=15,
            textColor=HexColor("#D6E2EA"), alignment=TA_LEFT,
        ),
        "author": ParagraphStyle(
            "author", fontName="Helvetica", fontSize=11, leading=14,
            textColor=white, alignment=TA_LEFT,
        ),
        "h": ParagraphStyle(
            "h", fontName="Helvetica-Bold", fontSize=13, leading=16,
            textColor=JGI_DARK, spaceBefore=2, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body", fontName="Helvetica", fontSize=8.5, leading=11,
            textColor=black, alignment=TA_JUSTIFY, spaceAfter=3,
        ),
        "bullet": ParagraphStyle(
            "bullet", fontName="Helvetica", fontSize=8.5, leading=11,
            textColor=black, leftIndent=8, spaceAfter=2,
        ),
        "small": ParagraphStyle(
            "small", fontName="Helvetica", fontSize=7.5, leading=9.5,
            textColor=MUTED, alignment=TA_LEFT,
        ),
        "figcap": ParagraphStyle(
            "figcap", fontName="Helvetica-Oblique", fontSize=7, leading=9,
            textColor=MUTED, alignment=TA_CENTER, spaceBefore=2,
        ),
        "kpi": ParagraphStyle(
            "kpi", fontName="Helvetica-Bold", fontSize=10, leading=12,
            textColor=JGI_DARK, alignment=TA_CENTER,
        ),
        "kpi_sub": ParagraphStyle(
            "kpi_sub", fontName="Helvetica", fontSize=7, leading=9,
            textColor=MUTED, alignment=TA_CENTER,
        ),
        "ack": ParagraphStyle(
            "ack", fontName="Helvetica", fontSize=8, leading=10.5,
            textColor=black, alignment=TA_LEFT,
        ),
    }


def _section(title: str, styles) -> list:
    return [
        Paragraph(title.upper(), styles["h"]),
        HRFlowable(width="100%", thickness=2, color=JGI, spaceAfter=6),
    ]


def _card_table(flowables, width):
    inner = Table([[flowables]], colWidths=[width - 12])
    inner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CARD),
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return inner


def draw_header_footer(c: canvas.Canvas, doc):
    # Header bar
    c.setFillColor(JGI)
    c.rect(0, H - HEADER_H, W, HEADER_H, fill=1, stroke=0)
    c.setFillColor(JGI_DARK)
    c.rect(0, H - HEADER_H, W, 0.12 * inch, fill=1, stroke=0)

    logo = ASSETS / "jgi_logo.png"
    if logo.is_file():
        c.drawImage(
            str(logo), W - 3.2 * inch, H - HEADER_H + 0.35 * inch,
            width=2.6 * inch, height=1.15 * inch, mask="auto",
            preserveAspectRatio=True, anchor="c",
        )

    styles = _styles()
    title = Paragraph(
        "Coverage-aware functional annotation of microbial genes:<br/>"
        "GenomeOcean MoE routing vs composition, and a DIAMOND-first Phase 2 product",
        styles["title"],
    )
    w, h = title.wrap(W - 4.2 * inch - MARGIN, HEADER_H)
    title.drawOn(c, MARGIN, H - 0.55 * inch - h)

    authors = Paragraph(
        "Anthony Wang<sup>1</sup> &nbsp;&nbsp;|&nbsp;&nbsp; "
        "Joint Genome Institute / Berkeley Lab &nbsp;&nbsp;|&nbsp;&nbsp; "
        "GenomeOcean MoE annotator project &nbsp;&nbsp;|&nbsp;&nbsp; "
        "July 2026",
        styles["author"],
    )
    aw, ah = authors.wrap(W - 4.2 * inch - MARGIN, 0.6 * inch)
    authors.drawOn(c, MARGIN, H - HEADER_H + 0.28 * inch)

    # Footer bar
    c.setFillColor(JGI_LIGHT)
    c.rect(0, 0, W, FOOTER_H, fill=1, stroke=0)
    c.setStrokeColor(JGI)
    c.setLineWidth(2)
    c.line(0, FOOTER_H, W, FOOTER_H)


def build():
    styles = _styles()
    col_w = (W - 2 * MARGIN - 2 * GUTTER) / 3.0
    body_top = H - HEADER_H - 0.2 * inch
    body_bottom = FOOTER_H + 0.15 * inch
    body_h = body_top - body_bottom

    doc = BaseDocTemplate(
        str(OUT), pagesize=(W, H),
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=HEADER_H + 0.15 * inch, bottomMargin=FOOTER_H + 0.1 * inch,
    )

    frames = [
        Frame(MARGIN, body_bottom, col_w, body_h, id="c1",
              leftPadding=0, rightPadding=4, topPadding=0, bottomPadding=0),
        Frame(MARGIN + col_w + GUTTER, body_bottom, col_w, body_h, id="c2",
              leftPadding=4, rightPadding=4, topPadding=0, bottomPadding=0),
        Frame(MARGIN + 2 * (col_w + GUTTER), body_bottom, col_w, body_h, id="c3",
              leftPadding=4, rightPadding=0, topPadding=0, bottomPadding=0),
    ]
    doc.addPageTemplates([PageTemplate(id="poster", frames=frames, onPage=draw_header_footer)])

    story = []

    # ========== COL 1 ==========
    story += _section("Background", styles)
    story.append(Paragraph(
        "Large language models trained on genomes (GenomeOcean) expose "
        "<b>mixture-of-experts (MoE) routing fingerprints</b> — which experts fire "
        "for each gene. A natural product hypothesis is that genes with similar "
        "routing geometry share function, so we can annotate unlabeled CDS by "
        "<b>nearest-neighbor label transfer</b> from a labeled atlas.",
        styles["body"],
    ))
    story.append(Paragraph(
        "We compare MoE routing views against a strong control: "
        "<b>BC3_aa</b> (20-D amino-acid composition). Evaluation uses honest "
        "controls: <b>leave_genus</b> (query genus banned from the atlas) and "
        "<b>hard identity</b> (MMseqs cluster-70 mates removed before kNN).",
        styles["body"],
    ))
    story.append(Paragraph(
        "Related work in the group asks whether routing fingerprints cluster "
        "with biology (UMAP/Leiden). This project asks the product question: "
        "does that geometry yield a <b>better functional annotator</b> than "
        "composition under the same splits?",
        styles["body"],
    ))

    story += _section("Research questions", styles)
    for q in [
        "<b>RQ1 (Phase 1C G1):</b> Does frozen MoE routing (primary view "
        "<font face='Courier'>F7_pca20</font>) beat BC3_aa on leave_genus · hard · hit@10?",
        "<b>RQ2 (G2):</b> After BC3, does a linear PCA residual probe add lift?",
        "<b>RQ3:</b> Is there an exploratory MoE-only niche (win/harm) worth "
        "confirming on a sealed panel?",
        "<b>RQ4 (Phase 2):</b> Can a <b>DIAMOND-first</b> selective annotator "
        "meet broad precision–coverage, with MoE only on DIAMOND gaps?",
    ]:
        story.append(Paragraph("• " + q, styles["bullet"]))

    story += _section("Overarching goal", styles)
    story.append(Paragraph(
        "Deliver an <b>honest, coverage-aware microbial CDS annotator</b>: "
        "prefer methods that raise coverage without breaking a precision floor, "
        "and never ship MoE above composition from Phase 1C alone.",
        styles["body"],
    ))
    story.append(Paragraph(
        "Phase 0–1 answered <b>replace BC3 with MoE routing = No</b>. "
        "Phase 2 reframes the product as <b>DIAMOND → (optional MoE on gaps) → BC3</b>, "
        "with Pass/Fail locked to <b>broad</b> precision–coverage on a "
        "genus-disjoint 75/75 development–confirmation panel.",
        styles["body"],
    ))

    story += _section("Methods (brief)", styles)
    story.append(Paragraph(
        "<b>Panel (Phase 1C):</b> 20 reference genomes; primary metric hit@10; "
        "paired Δ(MoE−BC3) with genome-aware CIs.",
        styles["body"],
    ))
    story.append(Paragraph(
        "<b>Views:</b> MoE routing stacks (F2/F7) and dim-matched "
        "<font face='Courier'>F7_pca20</font>; control BC3_aa; "
        "DIAMOND blastp as sequence-search reference (G3).",
        styles["body"],
    ))
    story.append(Paragraph(
        "<b>Phase 2 panel:</b> 150 genus-disjoint genomes (75 development / "
        "75 sealed confirmation); CDS extract → broad labels → MMseqs "
        "90/70/50 → DIAMOND-dev (leave_genus, hard) with bitscore/qcov "
        "for fail-closed gap rules.",
        styles["body"],
    ))
    story.append(Paragraph(
        "<b>Gap rule (prereg):</b> abstain OR post-mask &lt; k OR bitscore/cover "
        "below development-locked thresholds. MoE/GO Pass requires "
        "<font face='Courier'>gap_gate.beats_bc3</font> and confirmation CI_lo &gt; 0.",
        styles["body"],
    ))

    story.append(FrameBreak())

    # ========== COL 2 ==========
    story += _section("Results — Phase 1C", styles)

    # KPI strip
    kpi_data = [
        [Paragraph("<b>G1</b>", styles["kpi"]),
         Paragraph("<b>G2</b>", styles["kpi"]),
         Paragraph("<b>Δ hit@10</b>", styles["kpi"])],
        [Paragraph("FAIL", styles["kpi"]),
         Paragraph("FAIL", styles["kpi"]),
         Paragraph("−0.100", styles["kpi"])],
        [Paragraph("geometry vs BC3", styles["kpi_sub"]),
         Paragraph("residual probe", styles["kpi_sub"]),
         Paragraph("F7_pca20 − BC3", styles["kpi_sub"])],
    ]
    kpi = Table(kpi_data, colWidths=[col_w / 3.0 - 4] * 3)
    kpi.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), JGI_LIGHT),
        ("BOX", (0, 0), (-1, -1), 1, JGI),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(kpi)
    story.append(Spacer(1, 6))

    story.append(Paragraph(
        "Primary confirmatory setting: leave_genus · hard · broad · n=5,063 queries. "
        "<font face='Courier'>F7_pca20</font> hit@10 = <b>0.754</b> vs BC3 = <b>0.853</b> "
        "(Δ=−0.0995, 95% CI [−0.112, −0.088]). No MoE view beat BC3; "
        "genome W/L/T = 0/4/0. Residual PCA-20 probe (G2) did not establish lift "
        "(CI includes 0).",
        styles["body"],
    ))

    fig3 = FIGS / "fig3_moe_vs_bc3_final.png"
    if fig3.is_file():
        story.append(Image(str(fig3), width=col_w - 8, height=(col_w - 8) * 999 / 1271))
        story.append(Paragraph(
            "Fig. MoE views vs BC3_aa across settings (Phase 0/1 summary figure).",
            styles["figcap"],
        ))

    story.append(Paragraph("<b>Win/harm niche (exploratory, not product lock)</b>", styles["body"]))
    story.append(Paragraph(
        "On MoE-only vs BC3-only contrasts (<font face='Courier'>F7_pca20</font> · "
        "broad · hard): MoE-only 283, BC3-only 787, both 3,533. "
        "Multi-metric MoE wins on <b>4/4</b> query genomes — a niche that "
        "motivates Phase 2 confirmation of DIAMOND→MoE→BC3, <b>not</b> a "
        "reversal of G1 Fail. Science-lead tip AW/2026-07-17: planning/coding "
        "only; locked MoE gap view = <font face='Courier'>F7_pca20</font>.",
        styles["body"],
    ))

    wh = [
        ["Cell", "MoE-only", "BC3-only", "Both", "Multi wins"],
        ["F7_pca20 · broad · hard", "283", "787", "3533", "283 (4/4 gen.)"],
    ]
    wt = Table(wh, colWidths=[1.55 * inch, 0.7 * inch, 0.7 * inch, 0.55 * inch, 1.0 * inch])
    wt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), JGI),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("BACKGROUND", (0, 1), (-1, 1), CARD),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(wt)
    story.append(Spacer(1, 6))

    fig2 = FIGS / "fig2_moe_views_broad_final.png"
    if fig2.is_file():
        story.append(Image(str(fig2), width=col_w - 8, height=(col_w - 8) * 946 / 1358))
        story.append(Paragraph(
            "Fig. MoE feature-view ranking on broad labels (F7 family highlighted in prior decks).",
            styles["figcap"],
        ))

    story.append(FrameBreak())

    # ========== COL 3 ==========
    story += _section("Results — Phase 2 status", styles)
    story.append(Paragraph(
        "Frozen panel SHA <font face='Courier'>0ee71c34…</font> · "
        "150 genomes · genus-disjoint · Phase 1C genera excluded.",
        styles["body"],
    ))
    p2 = [
        ["Stage", "Status", "Key number"],
        ["Genome download", "Done", "150 FASTA + 150 GFF"],
        ["CDS extract", "Done", "575,500 CDS / 562,550 eligible"],
        ["Broad labels", "Done", "575,500 labeled"],
        ["Identity 90/70/50", "Done", "562,550 with cluster_70"],
        ["DIAMOND-dev", "Running", "leave_genus · hard · bitscore+qcov"],
        ["Calibrate / confirm", "Next", "dev-locked thresholds; sealed 75"],
    ]
    pt = Table(p2, colWidths=[1.35 * inch, 0.75 * inch, 2.35 * inch])
    pt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), JGI),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("BACKGROUND", (0, 1), (-1, -1), CARD),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(pt)
    story.append(Spacer(1, 6))

    fig9 = FIGS / "fig9_phase_progress.png"
    if fig9.is_file():
        story.append(Image(str(fig9), width=col_w - 8, height=(col_w - 8) * 1057 / 1767))
        story.append(Paragraph(
            "Fig. Phase progress overview (prior team status figure).",
            styles["figcap"],
        ))

    story += _section("Discussion & next steps", styles)
    story.append(Paragraph(
        "<b>What we can say:</b> Frozen MoE routing is not a primary replacement "
        "for composition under honest genus/identity controls. Composition remains "
        "the stronger default kNN annotator on this panel. An exploratory MoE-only "
        "niche exists and is locked as a <b>confirmation hypothesis</b> "
        "(DIAMOND_MoE_BC3 / F7_pca20), not a deployment decision.",
        styles["body"],
    ))
    story.append(Paragraph(
        "<b>What we cannot say yet:</b> Phase 2 product Pass/Fail; MoE above BC3 "
        "on DIAMOND gaps; GO-hidden or protein-LM as Pass gates.",
        styles["body"],
    ))
    story.append(Paragraph("<b>Immediate next steps</b>", styles["body"]))
    for s in [
        "Finish DIAMOND-dev → calibrate selective thresholds (development only).",
        "Evaluate-dev on broad precision–coverage; freeze gap_rule_sha256.",
        "One-shot DIAMOND-confirm on sealed 75 genomes (no retune).",
        "Extract MoE/GO-hidden only on formal gaps; attach gap_gate vs BC3.",
        "Write coder’s summary for reviewer before any product wording.",
    ]:
        story.append(Paragraph("• " + s, styles["bullet"]))

    story.append(Spacer(1, 8))
    story += _section("Acknowledgements", styles)
    story.append(Paragraph(
        "<b>[PLACEHOLDER — AW to fill]</b><br/><br/>"
        "We thank ________________________________ for guidance and discussion; "
        "________________________________ for infrastructure and compute on LRC/Dori; "
        "and ________________________________ for collaboration on GenomeOcean / "
        "routing analyses. Funding: ________________________________. "
        "Any opinions are those of the authors.",
        styles["ack"],
    ))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Contact / repo: genomeocean-moe-j · branch retrieval-based-pipeline-awang · "
        "Artifacts: phase0/reports/geometry_residual_decision.md, moe_win_harm_audit.md, "
        "phase2_coverage_aware_preregistration.md",
        styles["small"],
    ))

    # Footer content drawn in onPage; also put a thin ack reminder in footer via canvas? 
    # Add footer text in draw_header_footer
    def _on_page(c, doc):
        draw_header_footer(c, doc)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 7.5)
        c.drawString(
            MARGIN, 0.55 * inch,
            "Disclaimer: Phase 1C results do not authorize MoE routing as a product annotator. "
            "Phase 2 confirmation is required before DIAMOND→MoE→BC3 product claims.",
        )
        c.drawRightString(
            W - MARGIN, 0.55 * inch,
            "JGI / Berkeley Lab  ·  Poster draft 2026-07-19",
        )

    doc.pageTemplates[0].onPage = _on_page
    doc.build(story)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
