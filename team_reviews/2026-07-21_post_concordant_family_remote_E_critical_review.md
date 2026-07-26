# Post-concordant family / remote / E bundle — critical review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_post_concordant_family_remote_E_for_reviewer.md` (`2bf2478`)  
**Implementation:** `448bca2` (`68`, `69`, `70`, umbrella submit, checklist, tests)  
**Parent:** accepted concordant negative + B Pass

---

## Verdict

**Approve-with-fixes.** The work plan matches the locked science (product = `DIAMOND_BC3`; MoE not default filler; concordant non-product negative). LRC umbrella is the right shape.

**Do not authorize “external packaging complete” or a clean E package until A1–A2 below are fixed.** HMMER / family retrieval may start now.

---

## Answers to the five asks

| # | Ask | Answer |
|---|-----|--------|
| 1 | Phase2 HMMER → finish A (`family_mv_k10` mode b)? | **Yes** — mandatory for “all four defs / strengthen Fail.” |
| 2 | Remote = max MMseqs `%id` to any **development-atlas** member as fraction; ≤0.35 = remote? | **Yes on definition**, with **A1 no-hit amend** |
| 3 | `external_packaging_complete` = Pass ∧ BC3-fill ∧ remote populated (family optional)? | **Yes** — family is A/E science, not a B packaging hard gate |
| 4 | E package = Pass + MoE-gap status + concordant negative + non-claims? | **Yes**, after **A2 field-path fix** |
| 5 | Authorize LRC umbrella? | **Conditional yes** — start HMMER/family; fix remote no-hit + E concordant join before trusting reseal/`external_packaging_complete` / E MD |

**Not authorized:** MoE default filler, `DIAMOND_MoE_BC3`, D1, entropy GPU, panel expansion, broad-only length niche sales.

---

## What is solid

1. Locked table correctly preserves B Pass, MoE-as-filler closed, concordant powered negative, broad-only length metric-fragile.  
2. Stage order is dependency-correct: labels → family retrieval → `63` → remote join → `FORCE_REBIND` reseal → E.  
3. Family mode (b) only; mode (a) not smuggled.  
4. `strengthen_sealed_fail_allowed` only when A complete and no def beats BC3 — right Fail-strengthening rule.  
5. Completeness formula matches prior review (family optional for packaging).  
6. Forbidden / non-claims align with sealed complementarity stop.  
7. Tests present (`test_phase2_post_complementarity_bundle.py`, 4 passed locally) for join/merge/seal/E skeleton.

---

## Blocking fixes

### A1 — No MMseqs hit must **not** equal remote (scientific)

`68_join_remote_identity.py` sets missing hits to `max_atlas_identity=0.0`.  
`47` then classifies `ident ≤ 0.35` as `remote_le_35`.

**Effect:** every no-hit / ID-mismatch / missing FAA query is labeled **remote**, not “unknown.” Remote precision–coverage becomes a mixture of true ≤35% homologs and search failures — not defensible supporting strata.

**Required:**

```text
no MMseqs hit → leave max_atlas_identity empty / NA (exclude from remote_le_35)
report n_no_hit, n_with_hit, no_hit_rate in join provenance
remote_identity_populated ⇔ remote_le_35 n_eligible > 0
  AND no_hit_rate reported (optional floor: e.g. with_hit / n_rows ≥ tipped threshold)
```

Update the unit test that currently asserts `q3 → 0.0` as remote.

### A2 — Workstream E mis-reads sealed concordant JSON (code bug)

Sealed dossier stores counts under `sets.n_concordant`, `decision.*`, `power_floors_met`, etc.

`69_phase2_decision_package._concordant_block` checks **top-level** `n_concordant` → on current artifact this yields **`status=incomplete`** and null n/genomes even though the dossier is powered.

**Required:** read `sets.n_concordant`, `niches.q5_n_genomes_with_both` (or explicit top-level mirrors), `decision.decision`, `power_floors_met`, `niche_hypotheses_passed`. Add a regression test that loads the real sealed dossier schema (or a fixture matching it).

Until A2 lands, E will **under-report** the accepted complementarity negative.

---

## Non-blocking / tip hygiene

| Item | Note |
|------|------|
| HMMER wall time | Bundle stage 1 is long; checklist `SKIP_STAGES` is good — document expected hours |
| Metadata overwrite | `70` merge must provenance-backup `cds_metadata.tsv` (SHA before/after) |
| Reseal | `FORCE_REBIND=1` must re-run eval so `remote_le_35_*` gets `n_eligible>0` — confirm seal script path in checklist |
| Concordant not re-run in bundle | OK — sealed negative stands; E only **packages** it (after A2) |
| Hidden / protein-LM | Correctly “new tip only” |
| Checklist accept box | `strengthen_sealed_fail_allowed=true` only if family completes **and** no def beats BC3 — if family still fails, E must say Fail **not** strengthened |

---

## Claim boundary after this bundle (intended)

| Layer | Allowed outcome |
|-------|-----------------|
| Product | `DIAMOND_BC3` Pass; packaging complete **iff** remote join is scientifically clean (A1) |
| MoE-on-gaps | Fail **strengthened** only if all four defs complete and none beat BC3 |
| Concordant | Remains non-product negative (n=208; no covariate niche; ~20:1 harm:help) |
| MoE in stack | Still **false** |

---

## Suggested tip line

```text
Tip: AW  Date: ________
Authorize LRC post-complementarity bundle WITH amendments:
  (A1) no MMseqs hit ≠ identity 0 / not auto-remote; report no_hit stats
  (A2) E package reads sealed concordant sets.* fields
Family mode (b); external_packaging_complete = Pass ∧ BC3-fill ∧ remote populated
Family not required for packaging complete; required to strengthen MoE-gap Fail
FORBID: MoE Pass, DIAMOND_MoE_BC3, D1, entropy GPU, panel expansion, broad-only niche sales
```

---

## Ordered next steps

1. Coder: patch `68` + `69` (+ tests) for A1–A2; re-commit.  
2. Science lead: tip as amended; LRC umbrella (or HMMER first while patches land).  
3. After LRC: sync `gap_metric_sensitivity.*`, resealed `phase2_diamond_bc3_confirm.*`, `phase2_decision_package.*` → reviewer accept E.  
4. Still out of scope until new tip: hidden / protein-LM.
