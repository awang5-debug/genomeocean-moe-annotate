# Team talk script — MoE vs composition (~15 min)

**Speaker:** Anthony Wang  
**Deck:** `team_talk_15min_jgi.pptx`  
**Tone:** casual. Team already knows the project — skip the long primer. Walk each figure: axes, metric, takeaway.

---

## Slide 1 — Title

Alright — quick update on the MoE retrieval annotator. Same 20-genome panel, same honest controls. I’m skipping background and going straight to what we asked, what the plots show, and what I’d like the team to decide. About 15 minutes. Interrupt anytime.

---

## Slide 2 — Research questions

Five questions, in order:

**RQ1.** Does frozen MoE routing — F7 — beat the amino-acid composition control, BC3, on retrieval?

**RQ2.** If mean pooling is washing signal out, do better pooling views fix it?

**RQ3.** Do finer Pfam family labels favor MoE?

**RQ4.** Multidomain / localization — can MoE recover a query’s Pfam components better than composition?

**RQ5.** Is there a composition-weak niche where MoE actually wins — remote families, short fragments, hypo-but-evidenced?

---

## Slide 3 — Win rule

How we score a win, since I’ll keep saying “delta negative.”

**Split:** leave_genus — query genus is not in the atlas.  
**Identity:** hard — same cluster-70 atlas mates removed before kNN.  
**Metric:** hit@10 — among the top 10 neighbors, does *any* share the target label? That’s a binary 0/1 per query.

We compare them **paired**: for each query, MoE minus BC3. Win needs the mean delta positive and the confidence interval’s lower bound above zero.

BC3 is just a 20-D amino-acid composition vector. Control, not the product.

---

## Slide 4 — RQ1 figure (Phase 0)

This is the Phase 0 baseline.

**What you’re looking at:** grouped bars.  
**X-axis:** identity masking — hard vs very_hard.  
**Y-axis:** broad-function retrieval@10 — fraction of queries where a top-10 neighbor shares the broad label.

Blue is F7 with mean pooling. Gray is BC3. On hard, MoE is about 0.76, composition about 0.85. The red Δ is about minus nine points. Very-hard is the same story.

So RQ1 answer is no. That was already honest after Phase 0; Phase 1 asked whether we could reverse it.

---

## Slide 5 — RQ2 figure (pooling)

**Y-axis** is still broad retrieval@10. **X-axis** is aggregation method — how we turn MoE token routings into one CDS vector.

Gray left bar is the BC3 control. Green is our best MoE view — tertile, meaning five-prime / middle / three-prime thirds. Then max, mean-plus-max, slide-max over 300-base windows, and plain mean.

The dashed orange line is Phase 0 mean F7; the dotted gray line is BC3. Best MoE lands at 0.769 — less than one point over mean F7, and still about eight points under composition.

**Takeaway:** pooling helps a little. It does not clear the control. RQ2 is also no.

---

## Slide 6 — RQ3 / RQ4 family and multidomain overview

Two panels, same setting: leave_genus · hard.

**Left — family.** Y-axis is family@10: exact primary HMMER Pfam match in the top 10. MoE about 0.043, composition about 0.257. Delta about minus twenty-one points, n almost ten thousand.

**Right — multidomain full hit.** Y-axis is “did you recover *all* of the query’s distinct Pfams from the top-10 neighbors?” Composition around 0.24; MoE pooling variants around 0.03.

Absolute rates are low for everyone under hard exact-Pfam matching — expected. The *relative* gap still goes against MoE. Finer labels do not rescue it.

---

## Slide 7 — RQ4 figure (component recall detail)

This zooms on multidomain metrics.

**X-axis:** feature view — BC3 control on the left, then F7 and two pooling variants.  
**Y-axis:** fraction of multidomain queries.

**Two metrics (legend — each metric shows both control and MoE colors):**

- **Mean component recall@10** — dark gray on BC3, blue on MoE views. For each query with ≥2 Pfams, what share of those Pfams appear somewhere in the union of top-10 neighbors’ architectures? Average that over queries.
- **Full hit@10** — light gray on BC3, orange on MoE. Strict version: recall equals 1 — you got every Pfam back.

Composition recovers a meaningful chunk. All F7 views sit near the floor. Pooling doesn’t help. So the localization product claim is not supported under the locked paired test.

---

## Slide 8 — All endpoints board

One summary for Phase 0 → Phase 1.

**X-axis:** paired delta, MoE minus BC3, in percentage points. Left of zero means MoE loses.  
**Y-axis:** the four primary endpoints — Phase 0 broad, Phase 1 best pooling on broad, family, multidomain full hit.

Broad improved a hair with pooling — minus 9.2 to minus 8.4. Family and multidomain sit around minus 20 to minus 21. Phase 1 did not reverse Phase 0.

---

## Slide 9 — RQ5 figure (composition-weak)

Phase 1B follow-up, including today’s QC.

**Left panel — Regime A, remote_family.** Same leave_genus · hard. Y-axis is family hit@10 on queries whose best same-family atlas AA identity is ≤40%. n about thirty-four hundred. MoE about 0.05, BC3 about 0.20. Delta minus fifteen points.

**Right panel — paired gaps by regime.** A at −15.3, C hypo-plus-HMMER at −21.0. B short fragments is the gray hatched stub: incomplete — prep exists, MoE fragment features + retrieval not done, so not a fail.

Footer: today’s descriptive QC found 21.8% zero-id on the older A slice. Caution, not “this explains the loss.” We’re not claiming a rebuild would flip it. Verdict: fail on finished arms, no P0-B.

---

## Slide 10 — Ask

I’d like to close Phase 1 as a valid negative on this panel, then pick one next bet:

**A** — reframe the product. MoE maybe for coding / OOD / abstain; composition or HMMER for labels. Matches the evidence, cheapest.

**B** — finish or deliberately abandon short fragments. Only if we still want that composition-weak shot.

**C** — one controlled F6/F8 probe with a leakage audit and a pre-registered win rule.

**D** — representation repair or retrain. New project scope, not a Phase 1 patch.

My recommendation is A, or finish-or-drop B on purpose. I don’t want to reopen pooling campaigns or P0-B scaling.

Happy to take questions.
