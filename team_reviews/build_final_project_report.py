#!/usr/bin/env python3
"""Final project report PDF (~5 pages) for GenomeOcean MoE annotation work.

Output: team_reviews/final_project_report.pdf
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).resolve().parent
OUT = HERE / "final_project_report.pdf"

JGI = HexColor("#44687D")
MUTED = HexColor("#4A5560")
LINE = HexColor("#CED2D7")
CARD = HexColor("#F4F7F9")
FAIL = HexColor("#8B3A1F")
PASS = HexColor("#2B6E4F")


def S():
    b = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "t", parent=b["Title"], fontName="Helvetica-Bold", fontSize=15,
            leading=18, textColor=JGI, alignment=TA_LEFT, spaceAfter=4,
        ),
        "sub": ParagraphStyle(
            "s", parent=b["Normal"], fontName="Helvetica", fontSize=9,
            leading=11.5, textColor=MUTED, spaceAfter=8,
        ),
        "h1": ParagraphStyle(
            "h1", parent=b["Heading1"], fontName="Helvetica-Bold", fontSize=11.5,
            leading=14, textColor=JGI, spaceBefore=9, spaceAfter=4,
        ),
        "h2": ParagraphStyle(
            "h2", parent=b["Heading2"], fontName="Helvetica-Bold", fontSize=10,
            leading=12.5, textColor=JGI, spaceBefore=6, spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "body", parent=b["Normal"], fontName="Helvetica", fontSize=9.5,
            leading=12.5, textColor=black, alignment=TA_JUSTIFY, spaceAfter=6,
        ),
        "bullet": ParagraphStyle(
            "bu", parent=b["Normal"], fontName="Helvetica", fontSize=9.2,
            leading=12, textColor=black, spaceAfter=2.5,
        ),
        "small": ParagraphStyle(
            "sm", parent=b["Normal"], fontName="Helvetica", fontSize=8,
            leading=10, textColor=MUTED, spaceAfter=3,
        ),
        "cell": ParagraphStyle(
            "c", parent=b["Normal"], fontName="Helvetica", fontSize=7.8,
            leading=9.5, textColor=black,
        ),
        "cellb": ParagraphStyle(
            "cb", parent=b["Normal"], fontName="Helvetica-Bold", fontSize=7.8,
            leading=9.5, textColor=black,
        ),
        "head": ParagraphStyle(
            "hd", parent=b["Normal"], fontName="Helvetica-Bold", fontSize=7.8,
            leading=9.5, textColor=white,
        ),
    }


def hr():
    return HRFlowable(width="100%", thickness=1.0, color=JGI, spaceBefore=1, spaceAfter=5)


def bullets(items, s):
    return ListFlowable(
        [ListItem(Paragraph(x, s["bullet"]), leftIndent=8, bulletColor=JGI)
         for x in items],
        bulletType="bullet", start="•", leftIndent=8, spaceBefore=1, spaceAfter=4,
    )


def table(rows, widths, s):
    data = []
    for i, row in enumerate(rows):
        style = s["head"] if i == 0 else s["cell"]
        data.append([Paragraph(str(c), style if i == 0 else (
            s["cellb"] if j == 0 else s["cell"])) for j, c in enumerate(row)])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), JGI),
        ("BACKGROUND", (0, 1), (-1, -1), CARD),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def build():
    s = S()
    story = []

    story.append(Paragraph(
        "Final Project Report: GenomeOcean MoE Routing for Microbial Gene Annotation",
        s["title"],
    ))
    story.append(Paragraph(
        "Anthony Wang · Joint Genome Institute / Berkeley Lab · July 2026<br/>"
        "Branch <font face='Courier'>retrieval-based-pipeline-awang</font> · "
        "Builds on Junho’s prior GenomeOcean / MoE benchmark scaffolding · "
        "Phase 0–1C geometry/residual decision + Phase 2 sealed confirmation",
        s["sub"],
    ))
    hr()

    # 1. Executive summary
    story.append(Paragraph("1. Executive summary", s["h1"]))
    story.append(Paragraph(
        "This project asked whether frozen GenomeOcean mixture-of-experts (MoE) "
        "<b>routing fingerprints</b> improve nearest-neighbor functional annotation of "
        "microbial protein-coding genes relative to amino-acid composition "
        "(<font face='Courier'>BC3_aa</font>), and how both compare with classical "
        "protein sequence search (DIAMOND) under honest controls. The locked answer is "
        "staged. <b>(1)</b> MoE routing does not beat composition under leave-genus / "
        "hard-identity retrieval (primary view <font face='Courier'>F7_pca20</font>: "
        "hit@10 0.754 vs 0.853; Δ = −0.100, CI excludes 0). <b>(2)</b> A preregistered "
        "residual / concat probe does not establish reliable lift over composition "
        "(ΔF1 ≈ +0.005; CI includes 0). <b>(3)</b> DIAMOND is far stronger when usable "
        "neighbors exist (~0.92 family hit@10) but ~40% of queries lack a full usable "
        "neighbor set after masking. <b>(4)</b> MoE has a real but limited unique-win "
        "niche versus composition (283 vs 787 on the primary Phase 1C block). "
        "<b>(5)</b> A DIAMOND-first selective annotator <b>Passes</b> sealed confirmation "
        "(~0.98 precision at ~0.85 coverage). <b>(6)</b> On formal DIAMOND gap genes, "
        "MoE still underperforms composition (39% vs 51% correct; Δ ≈ −0.13; "
        "<font face='Courier'>beats_bc3 = False</font>). Product recommendation: "
        "lead with sequence search and calibrated abstention; treat MoE as a secondary "
        "research question until a new niche hypothesis is preregistered and confirmed.",
        s["body"],
    ))

    # 2. Background and goals
    story.append(Paragraph("2. Background and project goals", s["h1"]))
    story.append(Paragraph(
        "Microbial gene annotation still depends on transferring functional labels from "
        "related sequences. At scale, pipelines must balance accuracy, coverage, and "
        "overcalling risk when evidence is weak. GenomeOcean produces MoE routing "
        "fingerprints that record which expert pathways activate for each gene. If "
        "routing geometry tracks function, nearest-neighbor label transfer from a "
        "labeled atlas could annotate unlabeled CDS. Prior work in the group "
        "(Junho and collaborators) established GenomeOcean / MoE benchmark scaffolding "
        "and representation views. This phase tested the <b>product</b> claim under "
        "controls that block trivial homology shortcuts, then reframed the annotator "
        "around DIAMOND-first selective calling after MoE failed as a primary or "
        "residual replacement for composition.",
        s["body"],
    ))
    story.append(Paragraph("<b>Overarching decision question (Phase 1C):</b> should "
        "frozen MoE routing <i>replace</i>, <i>sidecar</i>, or <i>cede</i> to "
        "composition under leave-genus · hard? Phase 0–1 already answered replace = No; "
        "Phase 1C tested geometry rescue and residual value. Phase 2 asked whether a "
        "coverage-aware DIAMOND selective annotator meets sealed precision–coverage "
        "gates, and whether MoE beats composition on DIAMOND gaps.", s["body"]))

    # 3. Methods
    story.append(Paragraph("3. Methods and evaluation design", s["h1"]))
    story.append(Paragraph("3.1 Shared annotation rule", s["h2"]))
    story.append(Paragraph(
        "Three representation families share one rule: embed the query, retrieve "
        "nearest labeled atlas neighbors, transfer a broad (or family) function label. "
        "Fingerprint methods are scored primarily by top-10 annotation accuracy. "
        "Controls: <b>leave-genus</b> (query genus banned from atlas) and "
        "<b>hard identity</b> (near-identical cluster mates removed before kNN). "
        "Primary MoE view locked for confirmation: <font face='Courier'>F7_pca20</font> "
        "(dim-matched PCA of routing features).",
        s["body"],
    ))
    story.append(Paragraph("3.2 What was and was not tuned", s["h2"]))
    story.append(bullets([
        "<b>Not tuned:</b> GenomeOcean MoE LM weights — routing fingerprints are frozen feature views for annotation experiments.",
        "<b>Phase 1C MoE vs composition:</b> held-out query genomes; no product-threshold tuning on those queries.",
        "<b>Phase 2 selective DIAMOND:</b> call/abstain thresholds calibrated on the <b>development</b> 75-genome panel, then locked.",
        "<b>Sealed confirmation:</b> 75 genus-disjoint genomes never used for that threshold calibration; one-shot evaluation.",
    ], s))
    story.append(Paragraph("3.3 Datasets", s["h2"]))
    story.append(bullets([
        "<b>Phase 1C:</b> locked 20-genome panel; primary G1 n = 5,063 leave-genus · hard · broad queries for F7_pca20 vs BC3.",
        "<b>G3 DIAMOND reference:</b> shared intersection n = 7,597 family-labeled queries under leave-genus · hard.",
        "<b>Phase 2:</b> 150 genus-disjoint genomes (75 development / 75 sealed confirmation); Phase 1C genera excluded from panel design.",
        "<b>Gap confirmation:</b> n = 21,420 formal DIAMOND-gap genes with paired MoE and composition outcomes.",
    ], s))

    story.append(Paragraph("3.4 Phase structure", s["h2"]))
    story.append(Paragraph(
        "Work proceeded in locked stages. Phase 0–1 established that MoE routing does "
        "not replace composition under honest splits. Phase 1C preregistered geometry "
        "(G1), residual (G2), and DIAMOND reference (G3) questions, plus an exploratory "
        "win/harm audit that could authorize a confirmation arm for planning but not "
        "product lock. Phase 2 froze a 150-genome genus-disjoint panel, calibrated "
        "selective DIAMOND on development only, evaluated once on sealed confirmation, "
        "and ran a MoE-vs-composition gap comparison on formal DIAMOND-abstained genes "
        "using the locked view <font face='Courier'>F7_pca20</font>.",
        s["body"],
    ))
    story.append(Paragraph(
        "Reviewer practice on this branch: science tips authorize planning/coding; "
        "coder summaries are reviewed before LRC jobs; sealed confirmation genomes are "
        "not retuned after outcomes are seen. Gap confirmation is reported as "
        "<font face='Courier'>confirmation_gap_gate_only</font> — distinct from a "
        "full product stack claim for DIAMOND→MoE→BC3.",
        s["body"],
    ))

    story.append(Paragraph("4. Results", s["h1"]))
    story.append(Paragraph(
        "Results are ordered as locked scientific decisions, not as exploratory "
        "scatter. Each subsection states the question, the preregistered gate where "
        "applicable, the headline numbers, and the decision. Supporting views and "
        "family-label blocks are summarized where they change interpretation; full "
        "tables live in the phase0 reports cited in §8.",
        s["body"],
    ))

    story.append(Paragraph("4.1 G1 — MoE routing does not beat composition (Fail)", s["h2"]))
    story.append(Paragraph(
        "Primary confirmatory setting: leave-genus · hard · broad · "
        "<font face='Courier'>F7_pca20</font> vs <font face='Courier'>BC3_aa</font>. "
        "Win rule required positive Δ with CI_lo &gt; 0 and sign test p &lt; 0.05. "
        "Result: MoE hit@10 = 0.7537 vs composition 0.8532; Δ = −0.0995 "
        "(95% CI [−0.1118, −0.0875]); genome W/L/T = 0/4/0. Supporting PCA ranks "
        "(pca50/96/200), variance-preserving PCA, and block ablations similarly trailed "
        "composition (all Δ negative with CI excluding 0). Macro-label metrics moved in "
        "the same direction. Per-genome poster accuracies: MoE ≈ 0.741 / 0.762 / 0.777 / "
        "0.746; composition ≈ 0.841 / 0.857 / 0.868 / 0.858. "
        "<b>Decision: G1 Fail — do not replace composition with MoE routing.</b>",
        s["body"],
    ))
    story.append(table([
        ["View / setting", "n", "MoE hit@10", "BC3 hit@10", "Δ (MoE−BC3)", "Gate"],
        ["F7_pca20 · leave_genus · hard · broad", "5063", "0.754", "0.853",
         "−0.100 [−0.112, −0.088]", "Fail"],
        ["Poster pooled (4 query genomes)", "—", "0.754", "0.853", "~−0.10", "Fail"],
        ["F7 (full routing; supporting)", "5063", "0.761", "0.853",
         "−0.092 [−0.105, −0.080]", "Fail"],
    ], [2.35*inch, 0.55*inch, 0.85*inch, 0.85*inch, 1.55*inch, 0.55*inch], s))
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        "<b>Interpretation for a cross-lab audience:</b> a sophisticated LM routing "
        "fingerprint loses to a simple amino-acid histogram under the same neighbor "
        "transfer rule and the same anti-cheat splits. That is a strong negative "
        "result for “MoE routing as drop-in annotator,” not a claim that GenomeOcean "
        "is useless for all biology questions.",
        s["body"],
    ))

    story.append(Paragraph("4.2 G2 — Residual / concat MoE does not establish lift (Fail)", s["h2"]))
    story.append(Paragraph(
        "After composition is available, a preregistered residual probe asked whether "
        "MoE still helps. Macro-averaged F1: composition ≈ 0.186, MoE alone ≈ 0.073, "
        "composition+MoE ≈ 0.191. Residual Δ ≈ +0.0049 with CI "
        "[−0.0003, +0.0105] including zero — <b>not established</b>. Poster brackets "
        "show Comp→MoE Δ ≈ −0.113 and Comp→Comp+MoE Δ ≈ +0.005. "
        "<b>Decision: G2 Fail — no residual sidecar claim under this probe.</b> "
        "This does not exhaust every fusion architecture; it fails the preregistered "
        "linear/concat claim that was allowed to decide sidecar vs cede.",
        s["body"],
    ))

    story.append(Paragraph("4.3 G3 — DIAMOND is strong but incomplete (descriptive reference)", s["h2"]))
    story.append(Paragraph(
        "On the shared family-label intersection (n = 7,597), DIAMOND blastp top-10 "
        "family hit@10 = 0.9177 vs composition 0.3084 vs MoE (F7) 0.0477. "
        "Queries with &lt;10 post-mask neighbors: <b>3,072 / 7,597 (~40%)</b>. "
        "G3 status was recorded as incomplete_postmask_shortfall (descriptive; not a "
        "MoE Pass/Fail gate). Precision@10 and MRR@10 show the same ordering. "
        "This motivates selective calling: search is powerful when neighbors exist, "
        "but incomplete coverage requires abstention rather than forced annotation.",
        s["body"],
    ))
    story.append(table([
        ["Method", "n", "Family hit@10", "Precision@10", "MRR@10"],
        ["DIAMOND_blastp", "7597", "0.918", "0.678", "0.882"],
        ["BC3_aa (composition)", "7597", "0.308", "0.062", "0.161"],
        ["F7 (MoE routing)", "7597", "0.048", "0.006", "0.018"],
    ], [2.0*inch, 0.7*inch, 1.2*inch, 1.2*inch, 1.2*inch], s))
    story.append(Spacer(1, 5))

    story.append(Paragraph("4.4 Win/harm niche — real but limited (exploratory)", s["h2"]))
    story.append(Paragraph(
        "Despite G1 Fail, gene-level disagreement shows MoE is not uniformly dominated. "
        "Primary block <font face='Courier'>F7_pca20|broad|hard</font>: both correct "
        "3,533; composition-only 787; MoE-only 283; neither 460. MoE-only multi-metric "
        "wins appear on all four query genomes (C. crescentus 91, L. plantarum 98, "
        "S. aureus 38, S. pneumoniae 56). Family-level blocks show even smaller "
        "MoE-only counts relative to composition-only (e.g., 132 vs 2,177 on "
        "F7_pca20 · family · hard). <b>Banner:</b> exploratory only — does not reverse "
        "G1 Fail; does not authorize routing as a product annotator; niche claims "
        "require Phase 2 confirmation. Science tip authorized Phase 2 confirmation-arm "
        "<b>planning/coding</b> and lock of MoE view <font face='Courier'>F7_pca20</font>, "
        "not a product lock of DIAMOND→MoE→BC3.",
        s["body"],
    ))
    story.append(table([
        ["Block", "MoE-only", "BC3-only", "Both", "Neither", "Genomes w/ MoE multi-wins"],
        ["F7_pca20 · broad · hard", "283", "787", "3533", "460", "4/4"],
        ["F7_pca20 · broad · very_hard", "300", "759", "3508", "496", "4/4"],
        ["F7_pca20 · family · hard", "132", "2177", "166", "5122", "4/4"],
    ], [1.9*inch, 0.8*inch, 0.8*inch, 0.7*inch, 0.75*inch, 1.4*inch], s))
    story.append(Spacer(1, 5))
    story.append(table([
        ["Genome (broad · hard · F7_pca20)", "MoE-only", "BC3-only", "Both", "Neither"],
        ["C. crescentus NA1000", "91", "260", "1162", "178"],
        ["L. plantarum WCFS1", "98", "255", "1157", "138"],
        ["S. aureus NCTC8325", "38", "103", "515", "56"],
        ["S. pneumoniae TIGR4", "56", "169", "699", "88"],
    ], [2.4*inch, 0.95*inch, 0.95*inch, 0.95*inch, 0.95*inch], s))
    story.append(Spacer(1, 5))

    story.append(Paragraph("4.5 Phase 2 — Selective DIAMOND Pass on sealed confirmation", s["h2"]))
    story.append(Paragraph(
        "Product reframing: DIAMOND first always; abstain when search is weak "
        "(development-locked bitscore/coverage / post-mask neighbor rules; missing "
        "fields fail closed). Confirmatory endpoint: broad precision ≥ 0.85 at coverage "
        "≥ 0.20 on sealed genomes, thresholds unchanged from development. Remote-identity "
        "strata are reported for monitoring but are not the Pass gate. "
        "<b>Result: Pass</b> — precision ≈ 0.984 at coverage ≈ 0.850 on sealed "
        "confirmation. Approximate outcome mix: correct ≈ 0.837, incorrect ≈ 0.013, "
        "abstain ≈ 0.150. Most genes receive a correct call; a minority are abstained "
        "rather than forced. This product path does <b>not</b> require MoE to win overall.",
        s["body"],
    ))

    story.append(Paragraph("4.6 Phase 2 gap arm — MoE does not beat composition on DIAMOND gaps", s["h2"]))
    story.append(Paragraph(
        "On formal confirmation-panel DIAMOND gap genes (n = 21,420), paired MoE "
        "(<font face='Courier'>F7_pca20</font> / MoE_gap) vs composition: MoE correct "
        "fraction ≈ 0.389; composition ≈ 0.508. Genome-mean Δ(MoE − composition) ≈ "
        "−0.126 (95% CI [−0.136, −0.117]) excludes 0 → "
        "<font face='Courier'>beats_bc3 = False</font>. Disagreement: both correct "
        "6,792; MoE-only 1,545; composition-only 4,081; neither 9,002. "
        "Development-panel gap evaluation showed the same direction (Δ ≈ −0.121, "
        "n ≈ 21,880). <b>Claim boundary:</b> MoE_gap ≠ shipping DIAMOND_MoE_BC3 as "
        "product. MoE has minority unique gap wins, but composition wins more "
        "disagreements and higher overall gap accuracy. The productive research "
        "follow-up is niche discovery within gaps — not declaring MoE a gap-filler.",
        s["body"],
    ))
    story.append(table([
        ["Gap confirmation metric", "Value"],
        ["n gap genes (paired)", "21,420"],
        ["MoE correct / composition correct", "0.389 / 0.508"],
        ["Δ genome-mean (MoE−comp) [95% CI]", "−0.126 [−0.136, −0.117]"],
        ["Both / MoE-only / Comp-only / Neither", "6792 / 1545 / 4081 / 9002"],
        ["Gap gate vs BC3", "Fail (beats_bc3 = False)"],
        ["Selective DIAMOND sealed", "Pass (~0.98 prec @ ~0.85 cov)"],
        ["Dev gap direction (job 24143689)", "Fail (Δ ≈ −0.121)"],
        ["Confirm gap (job 24143927)", "Fail (Δ ≈ −0.126)"],
    ], [3.4*inch, 3.0*inch], s))
    story.append(Spacer(1, 5))

    # 5. Decision synthesis
    story.append(Paragraph("5. Locked decisions and claim boundaries", s["h1"]))
    story.append(table([
        ["Claim", "Status", "Notes"],
        ["Replace BC3 with MoE routing", "No (G1 Fail)", "CI excludes 0 against MoE"],
        ["Residual / concat MoE sidecar", "Not established (G2 Fail)", "CI includes 0"],
        ["DIAMOND as primary when neighbors exist", "Yes (descriptive)", "Strongest retrieval signal"],
        ["DIAMOND-first selective product", "Pass (sealed)", "Dev-locked thresholds"],
        ["MoE fills DIAMOND gaps vs BC3", "No (confirm Fail)", "39% vs 51%; CI &lt; 0"],
        ["MoE unique niche exists", "Yes, limited", "Needs sealed niche follow-up"],
        ["Ship DIAMOND→MoE→BC3 from audit alone", "Forbidden", "Confirmation + beats_bc3 required"],
    ], [2.5*inch, 1.4*inch, 2.5*inch], s))
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        "Overall Phase 1C decision memo status: <b>fail</b> (G1 Fail / G2 Fail) — "
        "prefer product reframing or a new representation arm. Phase 2 delivered the "
        "reframing: DIAMOND-first selective annotation is coherent and validated; MoE "
        "gap-before-composition is not supported under current rules. Missing or "
        "underpowered stages were never converted into Fail; G3 incompleteness is "
        "descriptive, not a MoE gate.",
        s["body"],
    ))

    # 6. Discussion
    story.append(Paragraph("6. Discussion", s["h1"]))
    story.append(Paragraph(
        "Routing fingerprints are a scientifically interesting learned signal, but under "
        "leave-genus / hard-identity controls they do not outperform a simple 20-D "
        "composition baseline for nearest-neighbor annotation, nor do they establish "
        "residual value after composition. Sequence search remains the right first "
        "move when homologs exist; the hard product problem is incomplete neighbor "
        "coverage, solved here by calibrated abstention rather than by inserting MoE "
        "as a default gap-filler. The MoE-only niche (Phase 1C and minority gap wins) "
        "suggests biology-specific subsets may still reward MoE — but only after "
        "preregistered, sealed confirmation against composition on those subsets.",
        s["body"],
    ))
    story.append(Paragraph(
        "For JGI product design, this is a constructive negative plus a positive path: "
        "negative for “MoE routing first,” positive for “DIAMOND first with honesty about "
        "gaps.” Composition remains the stronger fingerprint fallback on gaps tested so "
        "far. That ordering should be stated clearly to collaborators who expect "
        "foundation-model embeddings to dominate classical baselines by default.",
        s["body"],
    ))
    story.append(Paragraph(
        "<b>Limitations:</b> frozen MoE features (not end-to-end trained annotators); "
        "linear/concat residual probes only; broad-label product gates; gap definition "
        "tied to development-locked DIAMOND rules; confirmation is one sealed panel; "
        "family-label MoE vs composition niches are even less favorable to MoE. "
        "G3 DIAMOND family numbers are descriptive references, not MoE win conditions. "
        "UMAP/Leiden geometry diagnostics were completed as non-Pass metrics and do not "
        "override G1/G2.",
        s["body"],
    ))

    # 7. Conclusions and next steps
    story.append(Paragraph("7. Conclusions and recommended next steps", s["h1"]))
    story.append(Paragraph(
        "GenomeOcean MoE routing fingerprints should not replace amino-acid composition "
        "as a primary annotator under these test conditions, and concatenated or residual "
        "MoE does not establish reliable gains. Protein sequence search remains the "
        "strongest retrieval signal when neighbors exist, but incomplete coverage "
        "requires selective abstention. A DIAMOND-first selective annotator is a "
        "coherent, sealed-validated product path and does not depend on MoE winning "
        "overall. MoE does not fill DIAMOND gaps under current rules.",
        s["body"],
    ))
    story.append(bullets([
        "<b>(1) Productize DIAMOND-first:</b> lock call/abstain thresholds, monitor precision and coverage in production-like runs.",
        "<b>(2) Gap fallback:</b> prefer composition-based fallback and confidence calibration on abstained genes.",
        "<b>(3) Niche hunt:</b> identify gene classes / families / conditions where MoE uniquely succeeds on DIAMOND gaps despite losing overall.",
        "<b>(4) Sealed re-test:</b> only promote MoE for those niches after preregistration and sealed confirmation vs composition.",
        "<b>(5) New representation arm (optional):</b> if MoE routing remains uncompetitive, consider alternative embeddings (e.g., hidden states / protein-LM) under the same honest splits — without reopening failed claims.",
    ], s))

    story.append(Paragraph("8. Key artifacts and provenance", s["h1"]))
    story.append(Paragraph(
        "Decision: <font face='Courier'>phase0/reports/geometry_residual_decision.md</font> · "
        "Retrieval: <font face='Courier'>geometry_retrieval_summary.md</font> · "
        "DIAMOND G3: <font face='Courier'>diamond_family_ceiling.md</font> · "
        "Win/harm: <font face='Courier'>moe_win_harm_audit.md</font> · "
        "Phase 2 prereg: <font face='Courier'>phase2_coverage_aware_preregistration.md</font> · "
        "Gap confirm JSON: <font face='Courier'>team_reviews/poster_data_confirm.json</font> · "
        "Poster: <font face='Courier'>team_reviews/JGI_Poster_GenomeOcean_MoE_42x36.pptx</font> · "
        "Speaker briefing: <font face='Courier'>team_reviews/poster_presentation_briefing.pdf</font>",
        s["small"],
    ))
    story.append(Paragraph(
        "Jobs / confirmation gap (LRC): development gap job 24143689 (Δ ≈ −0.121); "
        "confirmation gap job 24143927 (Δ ≈ −0.126). Confirmation artifact path: "
        "<font face='Courier'>phase0/retrieval_phase2/gap_confirm/</font>. "
        "Regenerate this report: "
        "<font face='Courier'>python team_reviews/build_final_project_report.py</font>.",
        s["small"],
    ))

    story.append(Paragraph("9. One-page scorecard (for quick reference)", s["h1"]))
    story.append(table([
        ["Stage", "Question", "Outcome", "Remember"],
        ["G1", "MoE vs composition (primary)", "Fail", "0.75 vs 0.85; Δ≈−0.10"],
        ["G2", "Residual MoE after composition", "Fail", "ΔF1≈+0.005; CI∋0"],
        ["G3", "DIAMOND vs fingerprints", "Descriptive", "~0.92; ~40% neighbor shortfall"],
        ["Win/harm", "MoE-only niche vs BC3", "Exploratory", "283 vs 787; 4/4 genomes"],
        ["P2 product", "Selective DIAMOND sealed", "Pass", "~0.98 prec @ ~0.85 cov"],
        ["P2 gap", "MoE vs BC3 on DIAMOND gaps", "Fail", "39% vs 51%; beats_bc3=False"],
        ["Product path", "What to ship first?", "DIAMOND+abstain", "MoE secondary / niche only"],
    ], [0.85*inch, 2.0*inch, 1.15*inch, 2.4*inch], s))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Bottom line in one sentence: <b>DIAMOND-first selective annotation is the "
        "validated product path; MoE routing is not a primary or gap-filling annotator "
        "under current sealed evidence, though minority niches remain worth hunting.</b>",
        s["body"],
    ))

    doc = SimpleDocTemplate(
        str(OUT), pagesize=letter,
        leftMargin=0.7 * inch, rightMargin=0.7 * inch,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
        title="GenomeOcean MoE Annotation — Final Project Report",
        author="Anthony Wang",
    )
    doc.build(story)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
