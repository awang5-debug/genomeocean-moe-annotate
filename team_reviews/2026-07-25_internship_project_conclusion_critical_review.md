# Critical review — internship project conclusion (MoE-primary rewrite)

**Date:** 2026-07-25  
**Responds to:** `team_reviews/2026-07-25_internship_project_conclusion_for_reviewer.md` (reframed MoE-primary)  
**Audience:** Anthony (author) + external science reviewer  

---

## Verdict

**Accept for email — framing now matches intent.**

Earlier coder draft read as a DIAMOND-product closeout. The rewrite correctly centers **MoE as the lasting goal**, treats DIAMOND/BC3/BLAST as **baselines / diagnostics**, keeps **honest negatives**, and puts **MoE-improvement** in Discussion / next steps — not “ship DIAMOND.”

---

## Structure checklist

| Section | Present? |
|---------|----------|
| Framing (MoE primary; DIAMOND = scoreboard) | **Yes** |
| Ask of reviewer (MoE-aligned) | **Yes** |
| Goals (primary MoE; non-goals exclude DIAMOND product) | **Yes** |
| Knowledge gap | **Yes** |
| Data collection + GT | **Yes** |
| Methods (P0→P2) | **Yes** |
| Results (negatives + baseline calibration + C + HMMER) | **Yes** |
| Discussion (why fail so far + how MoE can win) | **Yes** |
| Limitations | **Yes** |
| Deliverables | **Yes** |
| Next steps (MoE continuation) | **Yes** |
| Abstract | **Yes** |

---

## Framing checks (user constraints)

| Constraint | Status |
|------------|--------|
| Do **not** propose DIAMOND as primary tool / product | **OK** — explicit non-goals + “do not redefine success as ship DIAMOND_BC3” |
| Overarching goal always MoE (even though it fails) | **OK** — §1–2, framing table, abstract |
| Discussion = ways to improve MoE and beat BC3 & DIAMOND | **OK** — §7.3 table (hidden reps, family endpoints, fine-tune/probes, remote curriculum, protein-LM ceiling, selective MoE, better labels) |
| Keep negatives honest | **OK** — MoE lost to BC3; gap MoE unsafe; C = `mixed_recovery` |
| DIAMOND_BC3 Pass = scoreboard, not success | **OK** — framing + §6.2 reading |

---

## Numeric spot-check (unchanged seals)

| Claim | Status |
|-------|--------|
| DIAMOND_only ≈ 0.984 / 0.850; DIAMOND+BC3 ≈ 0.912 / 1.00 | **OK** (as baseline scoreboard) |
| Gaps n=21424; MoE ~0.39 vs BC3 ~0.51; oracle lift ~0.07 | **OK** |
| Concordant n=208; harm:help ≈ 19.6 | **OK** |
| C BLAST hit 0.299 / cov 0.015; n_correct 52 vs MoE 993 / BC3 1323 | **OK** |
| HMMER fill_rate ≈ 0.821; artifact pointer | **OK** |

---

## Ask of reviewer (matches rewrite)

| # | Question | Suggested |
|---|----------|-----------|
| 1 | Accept MoE as lasting goal; DIAMOND/BC3 as baselines MoE must beat? | **Yes** |
| 2 | Accept honest negatives (MoE lost; gap MoE unsafe; C = `mixed_recovery`)? | **Yes** |
| 3 | Accept next steps as MoE-improvement research, not DIAMOND-product roadmap? | **Yes** |
| 4 | Accept handoff for LeAnn to continue MoE work? | **Yes**, if pack inventory clean |
| 5 | Anything that forces abandoning MoE as the goal? | **No** |

---

## Non-blocking polish (optional)

| Item | Note |
|------|------|
| C table | Could add MoE/BC3 prec@called 0.286 / 0.381 (artifact has them); not required for framing |
| Critical companion | This file supersedes the earlier DIAMOND-product ask table |

---

## One-liner

> **Send the MoE-primary rewrite** — structure complete; DIAMOND is scoreboard not product; Discussion proposes MoE wins over BC3/DIAMOND.
