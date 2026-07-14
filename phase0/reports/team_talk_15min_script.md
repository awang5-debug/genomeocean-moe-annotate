# Team talk script — MoE vs composition (~15 min)

**Speaker:** Anthony Wang  
**Deck:** `team_talk_15min_jgi.pptx`  
**Tone:** casual, team already knows the project background.

---

## Slide 1 — Title

Alright — quick update on the MoE retrieval annotator. Same 20-genome panel, same honest controls. I’m going to skip the primer and go straight to what we asked, what we got, and what I’m asking the team to decide.

About 15 minutes. Interrupt anytime.

---

## Slide 2 — Research questions

Here are the five questions we’ve been running.

**RQ1:** with leave-genus and hard identity masking, does frozen GenomeOcean MoE routing — that F7 fingerprint — beat the amino-acid composition control, BC3?

**RQ2:** if mean pooling is washing things out, do the fancy pooling views fix it — max, tertile, sliding windows?

**RQ3:** maybe broad labels are too coarse — does exact Pfam family retrieval flip the story?

**RQ4:** the localization / multidomain product claim — can MoE recover the query’s Pfam components better than composition?

**RQ5:** Phase 1B — is there a niche where composition is weak and MoE actually wins? Remote families, short fragments, hypo-but-evidenced.

That’s the whole scientific arc.

---

## Slide 3 — Win rule

Quick reminder how a “win” works, because I’ll keep saying Δ negative.

Same panel the whole way. Leave-genus so you’re not cheating with same-genus neighbors. Hard means we drop same cluster-70 atlas mates before kNN. Metric is hit at 10. And we score it paired — MoE minus BC3 per query — with a confidence interval. Win needs the lower bound above zero.

BC3 is just a twenty-dimensional composition vector. It’s the control, not the product.

---

## Slide 4 — RQ1 figure (Phase 0)

This is where we were after Phase 0.

Blue is F7, gray is composition. On hard leave-genus broad retrieval, MoE sits around 0.76, composition around 0.85. That’s about nine points down. Very-hard is the same story.

So RQ1 answer is no. That was already honest last Monday; Phase 1 was whether we could reverse it.

---

## Slide 5 — RQ2 figure (pooling)

Next we asked: maybe mean pooling is the problem.

We re-extracted max, mean-plus-max, tertile — five-prime / mid / three-prime — and slide-max over 300-base windows.

Best MoE bar is the green one, tertile, at 0.769. That’s less than one point better than mean F7. Composition is still up at 0.853. So you’re still about eight points behind.

Pooling is real but tiny. It does not clear the control. RQ2 is also no.

---

## Slide 6 — RQ3 / RQ4 family and multidomain

Left panel is family — exact primary Pfam. Absolute numbers are low for everyone, which we expected under hard cross-genus matching. But MoE is at 0.043 and composition at 0.257. That’s about twenty-one points, with a tight confidence interval.

Right panel is multidomain full hit — did you recover all the query’s Pfams from the top ten? Same story: composition around 0.24, MoE variants around 0.03. Pooling doesn’t help here either.

So finer labels do not rescue MoE. If anything the gap gets worse.

---

## Slide 7 — RQ4 recall detail

Same multidomain set, but now showing mean component recall next to full hit.

Gray pair on the left is BC3. It recovers a meaningful fraction of domains. All the F7 views are clustered near the floor. So the localization product claim is not supported under the locked paired test.

---

## Slide 8 — All endpoints

One board for the whole Phase 0 to Phase 1 progression.

Every bar is MoE minus BC3 in percentage points. All negative. Broad improved a little with pooling — from minus 9.2 to minus 8.4 — but family and multidomain sit around minus 20 to minus 21.

Phase 1 did not reverse Phase 0. That’s the headline.

---

## Slide 9 — RQ5 Phase 1B

We started the composition-weak follow-up after closeout. Hygiene QC from today is in.

Regime A — remote same-family neighbors under 40% AA identity — about thirty-four hundred queries. MoE still loses, about fifteen points. Regime C — hypothetical broad label but HMMER finds a family — six hundred ninety-five queries, still about twenty-one points down.

Regime B — short fragments — prep is done; MoE fragment features and retrieval aren’t finished. So B is incomplete, not a fail.

Today’s slice QC: twenty-one point eight percent zero-id — seven hundred forty-four out of three thousand four hundred seventeen. That sits in the caution band. Important caveat: this is descriptive QC on the older AC slice. It does not have the m8 hit counts yet, and we have not run the confirmatory rebuild with require-observed-pident. So I’m not claiming a pipeline bug explains the minus fifteen. If we want that sensitivity check, that’s a separate rebuild job.

Decision language from today: fail on the arms we finished; don’t treat that as a fragment fail; don’t scale to P0-B.

---

## Slide 10 — Ask

So I’m asking the team to close Phase 1 as a valid negative on this panel.

Then pick one next bet:

**A** — reframe the product. MoE maybe for coding / OOD / abstain; composition or HMMER for labels. Matches the evidence, cheapest.

**B** — finish or deliberately abandon short fragments. Only if we still want that composition-weak shot.

**C** — one controlled F6/F8 probe with a leakage audit and a pre-registered win rule. Last “same frozen MoE” shot.

**D** — representation repair or retrain. That’s new project scope, not a Phase 1 patch.

My recommendation is A, or finish-or-drop B on purpose. I do not want to reopen pooling campaigns or P0-B scaling.

Happy to take questions.
