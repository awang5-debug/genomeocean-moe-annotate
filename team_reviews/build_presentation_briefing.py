#!/usr/bin/env python3
"""Build a substantial presentation briefing PDF for the GenomeOcean MoE poster.

Focus: poster story + Figures 1, 2, 4, 5 (user-selected panels).
Output: team_reviews/poster_presentation_briefing.pdf
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "poster_assets"
OUT = HERE / "poster_presentation_briefing.pdf"

JGI = HexColor("#44687D")
MUTED = HexColor("#4A5560")
LINE = HexColor("#CED2D7")
CARD = HexColor("#F4F7F9")


def styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=18, leading=22, textColor=JGI, spaceAfter=6, alignment=TA_LEFT,
        ),
        "subtitle": ParagraphStyle(
            "subtitle", parent=base["Normal"], fontName="Helvetica",
            fontSize=10.5, leading=14, textColor=MUTED, spaceAfter=14,
        ),
        "h1": ParagraphStyle(
            "h1", parent=base["Heading1"], fontName="Helvetica-Bold",
            fontSize=13.5, leading=17, textColor=JGI, spaceBefore=14, spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=11.5, leading=14, textColor=JGI, spaceBefore=10, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica",
            fontSize=10, leading=13.5, textColor=black, alignment=TA_JUSTIFY,
            spaceAfter=7,
        ),
        "bullet": ParagraphStyle(
            "bullet", parent=base["Normal"], fontName="Helvetica",
            fontSize=10, leading=13, textColor=black, leftIndent=8, spaceAfter=3,
        ),
        "talk": ParagraphStyle(
            "talk", parent=base["Normal"], fontName="Helvetica-Oblique",
            fontSize=9.5, leading=12.5, textColor=MUTED, leftIndent=6,
            borderPadding=4, spaceAfter=8,
        ),
        "cap": ParagraphStyle(
            "cap", parent=base["Normal"], fontName="Helvetica-Oblique",
            fontSize=9, leading=11.5, textColor=MUTED, alignment=TA_CENTER,
            spaceBefore=3, spaceAfter=10,
        ),
        "kpi": ParagraphStyle(
            "kpi", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=9.5, leading=12, textColor=JGI, alignment=TA_CENTER,
        ),
        "small": ParagraphStyle(
            "small", parent=base["Normal"], fontName="Helvetica",
            fontSize=8.5, leading=11, textColor=MUTED, spaceAfter=4,
        ),
        "warn": ParagraphStyle(
            "warn", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=9.5, leading=12.5, textColor=HexColor("#8B3A1F"),
            spaceBefore=4, spaceAfter=6,
        ),
    }


def hr():
    return HRFlowable(width="100%", thickness=1.2, color=JGI, spaceBefore=2, spaceAfter=8)


def fig(path: Path, max_w=6.6 * inch, max_h=3.4 * inch):
    if not path.is_file():
        return Paragraph(f"[Missing figure: {path.name}]", styles()["small"])
    from PIL import Image as PILImage
    iw, ih = PILImage.open(path).size
    aspect = iw / ih
    w = max_w
    h = w / aspect
    if h > max_h:
        h = max_h
        w = h * aspect
    return Image(str(path), width=w, height=h)


def bullets(items, s):
    return ListFlowable(
        [ListItem(Paragraph(x, s["bullet"]), leftIndent=12, bulletColor=JGI) for x in items],
        bulletType="bullet", start="•", leftIndent=10, spaceBefore=2, spaceAfter=6,
    )


def kpi_row(cells, s):
    data = [[Paragraph(c, s["kpi"]) for c in cells]]
    t = Table(data, colWidths=[1.7 * inch] * len(cells))
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CARD),
        ("BOX", (0, 0), (-1, -1), 0.8, JGI),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return t


def build():
    s = styles()
    story = []

    story.append(Paragraph(
        "Presentation Briefing: GenomeOcean MoE Routing for Microbial Gene Annotation",
        s["title"],
    ))
    story.append(Paragraph(
        "Speaker prep document for the JGI 42×36 poster · Figures 1, 2, 4, and 5 · July 2026<br/>"
        "Read this before presenting. It is deliberately longer than the poster text.",
        s["subtitle"],
    ))
    hr()

    # ========== 1. ONE-MINUTE PITCH ==========
    story.append(Paragraph("1. One-minute pitch", s["h1"]))
    story.append(Paragraph(
        "We asked whether routing fingerprints from GenomeOcean — a mixture-of-experts "
        "language model trained on genomic data — can improve microbial gene annotation "
        "relative to a simple amino-acid composition baseline, and how both compare with "
        "classical protein sequence search (DIAMOND). The short answer is staged: "
        "<b>composition beats MoE</b> under honest held-out tests; <b>adding MoE to "
        "composition does not establish a residual gain</b>; MoE has a <b>real but "
        "limited niche</b> of unique wins; and the practical product path is "
        "<b>DIAMOND-first with selective abstention</b>. On genes DIAMOND leaves as gaps, "
        "<b>MoE still underperforms composition</b>. This phase builds on Junho’s prior "
        "benchmark scaffolding and adds sealed confirmation and product-focused tests.",
        s["body"],
    ))
    story.append(Paragraph(
        "Say aloud if interrupted early: “Sequence search first when neighbors exist; "
        "abstain when they don’t; composition beats MoE on the gaps we tested.”",
        s["talk"],
    ))

    # ========== 2. WHY THIS MATTERS ==========
    story.append(Paragraph("2. Why this matters (audience context)", s["h1"]))
    story.append(Paragraph(
        "JGI annotates microbial genomes at scale. Annotation still depends on transferring "
        "functional labels from related sequences in a reference database. Pipelines must "
        "balance accuracy, coverage, and the risk of overcalling when evidence is weak. "
        "Large genomic language models raise a natural product hypothesis: learned "
        "representations might capture functional patterns that composition misses. "
        "GenomeOcean MoE produces <b>routing fingerprints</b> — which expert pathways "
        "activate for each gene sequence. If genes with similar routing share function, "
        "nearest-neighbor label transfer from a labeled atlas could annotate unlabeled CDS.",
        s["body"],
    ))
    story.append(Paragraph(
        "This project tests that product claim under controls that block easy homology "
        "cheats: <b>leave-genus</b> (query genus banned from the atlas) and "
        "<b>hard identity</b> (near-identical cluster mates removed before retrieval). "
        "Phase 0–1 already showed MoE does not <i>replace</i> composition. This poster "
        "locks residual/concat probes, disagreement structure, and a Phase 2 "
        "DIAMOND-first confirmation story.",
        s["body"],
    ))

    # ========== 3. QUESTIONS ==========
    story.append(Paragraph("3. Research / product questions on the poster", s["h1"]))
    story.append(bullets([
        "<b>Q1 (Fig. 1):</b> Does MoE routing beat amino-acid composition on held-out genomes?",
        "<b>Q2 (Fig. 2):</b> After composition is available, does MoE add residual or concatenated lift?",
        "<b>Q3 (Fig. 4):</b> Where MoE and composition disagree, is the MoE-only niche large enough to matter?",
        "<b>Q4 (Fig. 5A):</b> Can a DIAMOND-first selective annotator meet precision–coverage gates on sealed genomes?",
        "<b>Q5 (Fig. 5B):</b> On DIAMOND gap genes, does MoE beat composition?",
    ], s))
    story.append(Paragraph(
        "Note: Figure 3 (DIAMOND family reference vs fingerprints when neighbors exist) "
        "is <b>not</b> on your final poster layout, but its message still supports Fig. 5: "
        "DIAMOND is strong when neighbors exist (~0.92 family top-10) yet ~40% of queries "
        "lack a full usable neighbor set — motivating selective abstention.",
        s["small"],
    ))

    # ========== 4. METHODS ==========
    story.append(Paragraph("4. Methods you must be able to explain", s["h1"]))
    story.append(Paragraph("4.1 Shared annotation rule", s["h2"]))
    story.append(Paragraph(
        "Three representation families share one rule: embed the query, retrieve nearest "
        "neighbors in a labeled atlas, transfer a broad function label. Fingerprint methods "
        "(MoE routing, composition) are scored by <b>top-10 annotation accuracy</b> "
        "(true broad label among neighbors). DIAMOND uses protein alignment as the "
        "retrieval signal. Controls: leave-genus split + hard identity masking.",
        s["body"],
    ))
    story.append(Paragraph("4.2 What was / was not tuned", s["h2"]))
    story.append(bullets([
        "<b>Not tuned for annotation:</b> GenomeOcean MoE weights — routing fingerprints are frozen feature views.",
        "<b>Phase 1C MoE vs composition:</b> held-out query genomes under leave-genus · hard; not a threshold-tuning exercise.",
        "<b>Phase 2 selective DIAMOND:</b> call/abstain thresholds were <b>calibrated on the development panel (75 genomes)</b>, then locked.",
        "<b>Sealed confirmation (75 genomes):</b> never used for that threshold tuning; used once for product Pass/Fail and gap MoE-vs-composition.",
    ], s))
    story.append(Paragraph(
        "Avoid saying “never used for tuning” about the whole study. Prefer: "
        "“thresholds locked on development; confirmation genomes sealed.”",
        s["warn"],
    ))
    story.append(Paragraph("4.3 Datasets (numbers to remember)", s["h2"]))
    story.append(bullets([
        "<b>Phase 1C panel:</b> 20-genome setting; primary MoE vs composition story uses four held-out query genomes plus pooled.",
        "<b>Phase 2 panel:</b> 150 genus-disjoint genomes — 75 development / 75 sealed confirmation.",
        "<b>Gap confirmation:</b> n = 21,420 formal DIAMOND-gap genes with paired MoE and composition outcomes.",
    ], s))

    # ========== 5. FIGURE 1 ==========
    story.append(PageBreak())
    story.append(Paragraph("5. Figure 1 — Composition beats MoE", s["h1"]))
    story.append(fig(ASSETS / "fig1_moe_vs_composition.png"))
    story.append(Paragraph(
        "Fig. 1. (A) Top-10 annotation accuracy for MoE routing vs amino-acid composition "
        "on four held-out genomes and pooled. (B) Per-genome accuracy difference "
        "(composition − MoE).",
        s["cap"],
    ))

    story.append(Paragraph("5.1 What the figure shows", s["h2"]))
    story.append(Paragraph(
        "<b>Panel A</b> is a grouped bar chart. Dark teal = MoE routing; gray-blue = "
        "amino-acid composition. Genomes abbreviated: C. cres. (Caulobacter crescentus), "
        "L. plant. (Lactiplantibacillus plantarum), S. aur. (Staphylococcus aureus), "
        "S. pneum. (Streptococcus pneumoniae), plus Pooled. A dotted line separates "
        "individual genomes from the pooled summary. <b>Panel B</b> shows the same "
        "composition − MoE differences as horizontal bars — all positive, meaning "
        "composition is ahead everywhere.",
        s["body"],
    ))

    story.append(Paragraph("5.2 Key numbers (memorize)", s["h2"]))
    story.append(kpi_row([
        "MoE pooled<br/>0.754",
        "Composition pooled<br/>0.853",
        "Typical gap<br/>~0.09–0.10",
        "Genome W/L<br/>0 / 4 for MoE",
    ], s))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Per-genome MoE accuracies ≈ 0.741, 0.762, 0.777, 0.746. "
        "Composition ≈ 0.841, 0.857, 0.868, 0.858. The gap is not a single-genome quirk.",
        s["body"],
    ))

    story.append(Paragraph("5.3 Claim this figure supports", s["h2"]))
    story.append(Paragraph(
        "Under leave-genus / hard-identity nearest-neighbor annotation, MoE routing "
        "fingerprints should <b>not</b> replace composition as a primary annotator. "
        "Composition is consistently stronger.",
        s["body"],
    ))

    story.append(Paragraph("5.4 How to present it (30–45 seconds)", s["h2"]))
    story.append(Paragraph(
        "“First question: does MoE beat composition? Panel A — same retrieval rule, "
        "two embeddings. Composition is higher on every genome and pooled — about "
        "0.85 versus 0.75. Panel B just shows those differences: always positive for "
        "composition. So MoE is interesting as a learned signal, but it does not win "
        "the primary annotator comparison under these controls.”",
        s["talk"],
    ))

    story.append(Paragraph("5.5 Likely questions / answers", s["h2"]))
    story.append(bullets([
        "<b>Is MoE undertrained?</b> We evaluate frozen routing fingerprints, not a newly trained annotator head. The product question is whether the existing routing signal helps under honest splits.",
        "<b>Why leave-genus?</b> Without it, same-genus near-homologs can inflate accuracy and hide whether the representation generalizes.",
        "<b>Broad vs family labels?</b> Primary MoE vs composition story here is broad top-10 accuracy; DIAMOND reference elsewhere uses family labels.",
    ], s))

    # ========== 6. FIGURE 2 ==========
    story.append(PageBreak())
    story.append(Paragraph("6. Figure 2 — No established residual lift", s["h1"]))
    story.append(fig(ASSETS / "fig2_composition_plus_moe.png", max_h=3.6 * inch))
    story.append(Paragraph(
        "Fig. 2. Macro-averaged F1 for composition, MoE alone, and composition + MoE. "
        "Brackets show pairwise differences.",
        s["cap"],
    ))

    story.append(Paragraph("6.1 What the figure shows", s["h2"]))
    story.append(Paragraph(
        "Single-panel vertical bars with error bars. Three methods: Composition, MoE, "
        "Comp. + MoE. Brackets annotate Δ values without overlapping the bars: "
        "Composition → MoE Δ ≈ −0.113; Composition → Comp.+MoE Δ ≈ +0.005.",
        s["body"],
    ))

    story.append(Paragraph("6.2 Key numbers", s["h2"]))
    story.append(kpi_row([
        "Composition F1<br/>0.186 ± 0.028",
        "MoE F1<br/>0.073 ± 0.012",
        "Comp.+MoE F1<br/>0.191 ± 0.027",
        "Residual Δ<br/>+0.005 (not established)",
    ], s))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "“Not established” means the 95% confidence interval for the residual "
        "difference includes zero — you cannot claim a reliable gain from adding MoE.",
        s["body"],
    ))

    story.append(Paragraph("6.3 Claim this figure supports", s["h2"]))
    story.append(Paragraph(
        "Even if MoE loses as a standalone annotator, one might hope it helps "
        "<i>after</i> composition is used (residual / concat). The data do not "
        "establish that lift. MoE alone is far weaker; concat barely moves the needle.",
        s["body"],
    ))

    story.append(Paragraph("6.4 How to present it", s["h2"]))
    story.append(Paragraph(
        "“Second question: maybe MoE helps once composition is already in the model? "
        "MoE alone is much weaker. Concatenating MoE with composition changes "
        "macro-F1 by about +0.005, and that difference is not established — the "
        "confidence interval crosses zero. So residual MoE is not a rescue path under "
        "these probes.”",
        s["talk"],
    ))

    story.append(Paragraph("6.5 Caveats to volunteer", s["h2"]))
    story.append(bullets([
        "This is a preregistered linear / concat style residual probe — not every possible fusion architecture.",
        "Failing residual lift here does not prove no future representation could help; it fails this specific claim.",
        "Do not say “MoE never helps anywhere” — Fig. 4 shows unique MoE wins exist; they are just fewer.",
    ], s))

    # ========== 7. FIGURE 4 ==========
    story.append(PageBreak())
    story.append(Paragraph("7. Figure 4 — MoE niche is real but limited", s["h1"]))
    story.append(fig(ASSETS / "fig4_moe_unique_wins.png"))
    story.append(Paragraph(
        "Fig. 4. (A) Pooled outcome counts for MoE vs composition. "
        "(B) MoE-only vs composition-only unique wins by genome.",
        s["cap"],
    ))

    story.append(Paragraph("7.1 What the figure shows", s["h2"]))
    story.append(Paragraph(
        "<b>Panel A</b> — horizontal bars for Both correct (3533), Comp. only (787), "
        "MoE only (283), Neither (460). Most genes agree (both right or both wrong). "
        "Among disagreements, composition uniquely succeeds more often. "
        "<b>Panel B</b> — per-genome unique wins: MoE-only vs composition-only for the "
        "four query genomes. Composition-only bars are longer on every genome; MoE-only "
        "wins still appear on every genome.",
        s["body"],
    ))

    story.append(Paragraph("7.2 Key numbers", s["h2"]))
    story.append(kpi_row([
        "Both correct<br/>3533",
        "Comp. only<br/>787",
        "MoE only<br/>283",
        "Neither<br/>460",
    ], s))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Per-genome MoE-only ≈ 91, 98, 38, 56. Composition-only ≈ 260, 255, 103, 169. "
        "MoE-only wins replicate across genomes — a niche worth studying, not a reason "
        "to declare MoE primary.",
        s["body"],
    ))

    story.append(Paragraph("7.3 Claim this figure supports", s["h2"]))
    story.append(Paragraph(
        "Disagreement analysis shows MoE is not uniformly dominated gene-by-gene: it "
        "has unique successes. But the unique-win balance favors composition "
        "(~787 vs ~283). Treat MoE as a secondary research question / niche hunt, "
        "not as the default annotator.",
        s["body"],
    ))

    story.append(Paragraph("7.4 How to present it", s["h2"]))
    story.append(Paragraph(
        "“If MoE loses on average, is there still a niche? Panel A: lots of agreement, "
        "and among disagreements composition-only wins outnumber MoE-only. Panel B: "
        "that pattern holds on every genome, but MoE-only wins are non-zero everywhere. "
        "So the niche is real and limited — interesting for follow-up, not enough to "
        "promote MoE over composition.”",
        s["talk"],
    ))

    story.append(Paragraph("7.5 Bridge to next steps (important)", s["h2"]))
    story.append(Paragraph(
        "Fig. 4 niches are MoE vs <b>composition</b> on the Phase 1C held-out setting. "
        "Fig. 5B asks a different niche question: MoE vs composition on "
        "<b>DIAMOND gap genes</b>. Overall on gaps, MoE still loses. A productive next "
        "step is to hunt <b>sub-niches within DIAMOND gaps</b> where MoE uniquely "
        "succeeds — not to claim MoE already fills DIAMOND gaps.",
        s["body"],
    ))

    # ========== 8. FIGURE 5 ==========
    story.append(PageBreak())
    story.append(Paragraph("8. Figure 5 — Product path and gap outcomes", s["h1"]))
    story.append(fig(ASSETS / "fig5_diamond_selective_pass.png"))
    story.append(Paragraph(
        "Fig. 5. (A) Selective DIAMOND outcomes on sealed confirmation genomes. "
        "(B) MoE vs composition disagreement on confirmation DIAMOND gap genes.",
        s["cap"],
    ))

    story.append(Paragraph("8.1 Panel A — selective DIAMOND product gate", s["h2"]))
    story.append(Paragraph(
        "Bars show fractions of genes that are correct calls, incorrect calls, or "
        "abstentions under a coverage-aware DIAMOND-first policy. Thresholds were "
        "locked on development before opening the sealed confirmation panel.",
        s["body"],
    ))
    story.append(kpi_row([
        "Precision among calls<br/>≈ 0.984",
        "Coverage<br/>≈ 0.850",
        "Gates<br/>≥0.85 prec, ≥0.20 cov",
        "Result<br/>PASS",
    ], s))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Correct ≈ coverage × precision ≈ 0.837; incorrect ≈ 0.013; abstain ≈ 0.150. "
        "Most genes get a correct call; a minority are abstained rather than forced.",
        s["body"],
    ))
    story.append(Paragraph(
        "“Product takeaway: lead with sequence search and calibrated abstention. "
        "You can hit high precision with substantial coverage without needing MoE to "
        "win overall.”",
        s["talk"],
    ))

    story.append(Paragraph("8.2 Panel B — MoE on DIAMOND gaps (confirmation)", s["h2"]))
    story.append(Paragraph(
        "Among formal gap genes on the sealed confirmation panel (n = 21,420), "
        "compare MoE vs composition outcomes.",
        s["body"],
    ))
    story.append(kpi_row([
        "Both correct<br/>6792",
        "MoE only<br/>1545",
        "Comp. only<br/>4081",
        "Neither<br/>9002",
    ], s))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Overall correct rates on gaps: MoE ≈ 39%, composition ≈ 51%. "
        "Genome-mean Δ(MoE − composition) ≈ −0.126; 95% CI ≈ [−0.136, −0.117] "
        "excludes zero → MoE does <b>not</b> beat composition on DIAMOND gaps under "
        "these rules (<b>beats_bc3 = False</b>).",
        s["body"],
    ))
    story.append(Paragraph(
        "“Critical distinction: MoE has some unique gap wins (1545), but composition "
        "has more (4081), and overall accuracy favors composition. So MoE is not a "
        "gap-filler product layer yet.”",
        s["talk"],
    ))

    story.append(Paragraph("8.3 Claim boundaries (say these carefully)", s["h2"]))
    story.append(bullets([
        "<b>Do claim:</b> Selective DIAMOND meets sealed precision–coverage gates.",
        "<b>Do claim:</b> On confirmation gaps, composition outperforms MoE overall.",
        "<b>Do not claim:</b> MoE_gap results = shipping DIAMOND→MoE→BC3 as product.",
        "<b>Do not claim:</b> MoE never helps on any gap gene — unique MoE wins exist; they are minority.",
        "<b>Do say next:</b> Find niches where MoE uniquely helps when DIAMOND abstains, then confirm sealed vs composition.",
    ], s))

    # ========== 9. STORY ARC ==========
    story.append(PageBreak())
    story.append(Paragraph("9. Suggested walk order (3–5 minutes)", s["h1"]))
    story.append(bullets([
        "<b>Intro (30s):</b> Annotation = label transfer; MoE routing fingerprints vs composition vs DIAMOND; builds on Junho’s benchmarks.",
        "<b>Fig. 1 (45s):</b> Composition beats MoE everywhere (~0.85 vs 0.75).",
        "<b>Fig. 2 (40s):</b> Residual / concat MoE not established (+0.005, CI includes 0).",
        "<b>Fig. 4 (40s):</b> Niche exists (283 MoE-only) but smaller than composition-only (787).",
        "<b>Fig. 5 (60s):</b> DIAMOND-first product Pass; gaps still favor composition (39% vs 51%).",
        "<b>Close (30s):</b> Product path = DIAMOND + abstention; MoE secondary until niche confirmed.",
    ], s))

    story.append(Paragraph("10. Conclusions + next steps (poster-ready)", s["h1"]))
    story.append(Paragraph(
        "GenomeOcean MoE routing fingerprints should not replace amino-acid composition "
        "as a primary annotator under these test conditions, and concatenated or residual "
        "MoE does not establish reliable gains. Protein sequence search remains the "
        "strongest retrieval signal when neighbors exist, but incomplete coverage requires "
        "selective abstention rather than forced annotation on weak evidence. A "
        "DIAMOND-first selective annotator is a coherent, validated product path and does "
        "not depend on MoE winning overall. MoE does not fill DIAMOND gaps: composition "
        "wins more disagreements and higher overall accuracy on gap genes.",
        s["body"],
    ))
    story.append(Paragraph("<b>Next steps:</b>", s["h2"]))
    story.append(bullets([
        "<b>(1)</b> Operationalize DIAMOND-first with locked call/abstain thresholds and routine precision/coverage monitoring.",
        "<b>(2)</b> Improve gap handling with composition-based fallback and confidence calibration.",
        "<b>(3)</b> Identify niches where MoE uniquely succeeds on DIAMOND gap genes despite losing overall — gene classes, families, or conditions worth a new preregistered tip.",
        "<b>(4)</b> Only promote MoE for those niches after sealed-panel confirmation against composition (and never from exploratory audit alone).",
    ], s))

    story.append(Paragraph("11. Hard numbers cheat sheet", s["h1"]))
    rows = [
        [Paragraph("<b>Topic</b>", s["kpi"]), Paragraph("<b>Number</b>", s["kpi"]),
         Paragraph("<b>Say it as</b>", s["kpi"])],
        [Paragraph("MoE vs comp pooled top-10", s["small"]),
         Paragraph("0.754 vs 0.853", s["small"]),
         Paragraph("Composition ahead by ~0.10", s["small"])],
        [Paragraph("Residual ΔF1 (comp+MoE)", s["small"]),
         Paragraph("+0.005; CI includes 0", s["small"]),
         Paragraph("Not established", s["small"])],
        [Paragraph("Unique wins (Phase 1C)", s["small"]),
         Paragraph("MoE 283 / Comp 787", s["small"]),
         Paragraph("Niche real, limited", s["small"])],
        [Paragraph("Selective DIAMOND confirm", s["small"]),
         Paragraph("~0.98 prec @ ~0.85 cov", s["small"]),
         Paragraph("Product Pass", s["small"])],
        [Paragraph("Gap n (confirm)", s["small"]),
         Paragraph("21,420", s["small"]),
         Paragraph("Sealed gap genes", s["small"])],
        [Paragraph("Gap correct rates", s["small"]),
         Paragraph("MoE 39% / Comp 51%", s["small"]),
         Paragraph("MoE does not fill gaps", s["small"])],
        [Paragraph("Gap Δ (MoE−comp)", s["small"]),
         Paragraph("≈ −0.126; CI &lt; 0", s["small"]),
         Paragraph("beats_bc3 = False", s["small"])],
        [Paragraph("Gap unique (confirm)", s["small"]),
         Paragraph("MoE 1545 / Comp 4081", s["small"]),
         Paragraph("Hunt MoE niches next", s["small"])],
    ]
    t = Table(rows, colWidths=[2.2 * inch, 2.0 * inch, 2.4 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), JGI),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("BACKGROUND", (0, 1), (-1, -1), CARD),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)
    story.append(Spacer(1, 10))

    story.append(Paragraph("12. Phrases to avoid", s["h1"]))
    story.append(bullets([
        "“MoE never helps” — false; unique wins exist (Figs. 4 and 5B).",
        "“We never tuned anything” — false; Phase 2 thresholds tuned on development.",
        "“MoE_gap Pass means ship DIAMOND→MoE→BC3” — false; gap arm ≠ product stack lock.",
        "“DIAMOND is always complete” — false; coverage gaps motivate abstention.",
        "Phase jargon (G1/G2/G3) with a non-team audience — translate to plain English.",
    ], s))

    story.append(Paragraph("13. Files / regenerate", s["h1"]))
    story.append(Paragraph(
        "Poster PPTX: <font face='Courier'>team_reviews/JGI_Poster_GenomeOcean_MoE_42x36.pptx</font><br/>"
        "Figures: <font face='Courier'>team_reviews/poster_assets/fig{1,2,4,5}_*.png</font> "
        "(600 DPI) and matching SVG<br/>"
        "Gap JSON: <font face='Courier'>team_reviews/poster_data_confirm.json</font><br/>"
        "This briefing: <font face='Courier'>team_reviews/poster_presentation_briefing.pdf</font><br/>"
        "Regenerate figures: <font face='Courier'>python team_reviews/build_poster_figures.py</font><br/>"
        "Regenerate this PDF: <font face='Courier'>python team_reviews/build_presentation_briefing.py</font>",
        s["small"],
    ))

    doc = SimpleDocTemplate(
        str(OUT), pagesize=letter,
        leftMargin=0.7 * inch, rightMargin=0.7 * inch,
        topMargin=0.65 * inch, bottomMargin=0.65 * inch,
        title="GenomeOcean MoE Poster Presentation Briefing",
        author="Anthony Wang",
    )
    doc.build(story)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
