# Team talk script — MoE vs composition (~15 minutes)

**Deck:** `team_talk_15min_jgi.pptx`  
**How to use this:** Read it almost out loud. It is written as what you say, not as slide notes.

---

## Slide 1 — Title

Hey everyone — thanks for the time. I’m going to give a quick update on the MoE retrieval annotator work, about fifteen minutes, and I’m going to skip most of the background because you already know the setup. Same twenty-genome panel, same honest evaluation controls. What I want to walk through is what we asked scientifically, what the plots actually show, and then what I’m asking the team to decide next. Feel free to jump in anytime.

---

## Slide 2 — Research questions

So here’s the arc in five questions.

First: under our strict split and identity rules, does the frozen GenomeOcean MoE routing fingerprint — that’s the F7 view we’ve been using — beat a simple amino-acid composition baseline called BC3?

Second: if the answer is no because mean pooling is washing out localized signal, do better ways of pooling the MoE tokens fix that?

Third: maybe broad functional labels are too coarse. If we go to exact Pfam family labels from HMMER, does MoE start looking better?

Fourth: there’s a localization / multidomain product story — fusion-style proteins with multiple Pfams. Can MoE recover those domain components from neighbors better than composition?

And fifth, which is the Phase 1B follow-up: even if MoE loses on the full panel, is there a niche where composition is weak — remote families, short fragments, or “hypothetical” text with HMMER evidence — where MoE actually wins?

That’s the whole scientific through-line.

---

## Slide 3 — Win rule

Before the figures, I need thirty seconds on how we decide a win, because I’ll keep saying things like “delta of minus nine points.”

Everything is under **leave_genus**: the query’s genus is not allowed in the atlas, so you can’t cheat by retrieving near-identical same-genus genes.

And **hard identity**: before we do nearest-neighbor search, we remove atlas members in the same MMseqs cluster-70 as the query. So close amino-acid identity mates are gone.

The primary metric is **retrieval@10**, or hit@10. For each query protein, we retrieve its ten nearest atlas neighbors in feature space. Then we ask a yes/no question: does *any* of those ten share the label we care about — broad function, or exact Pfam family, depending on the experiment? If yes, the query scores one; if no, zero. The number on the plot is the average of that over all queries — so 0.85 means eighty-five percent of queries had at least one correct label in the top ten.

When I say MoE versus BC3, we do that **paired**. Same queries, both methods. We look at MoE minus BC3 per query, then the mean of that difference. A pre-registered win needs that mean positive, with a confidence interval whose lower bound is above zero. Negative delta means MoE is losing.

And just to say it clearly: BC3 is a twenty-dimensional amino-acid composition vector. It’s a strong scientific control. It is not the MoE product.

---

## Slide 4 — RQ1 figure

Okay, Phase 0 baseline — this is where we were after the first closeout.

What you’re looking at is grouped bars. On the x-axis, two identity settings: hard and very_hard. On the y-axis, broad-function retrieval@10 — that same “did any of the top ten share the broad label” rate.

Blue is F7 with ordinary mean pooling over the CDS. Gray is BC3. Under hard leave-genus, MoE sits around point seven six, composition around point eight five. That red delta of about minus nine percentage points is the gap. Very-hard is basically the same story.

So research question one is a no. MoE routing does not beat composition on this panel under the locked controls. Phase 1 was basically: can we reverse that?

---

## Slide 5 — RQ2 figure

Next we asked whether mean pooling was the problem.

Same y-axis — broad retrieval@10. X-axis is how we aggregate MoE token-level routing into one vector per gene: the composition control on the left, then tertile — five-prime, middle, three-prime thirds — then max, mean-plus-max, sliding-window max over three-hundred base windows, and plain mean again.

The dashed orange line is Phase 0 mean F7, and the dotted gray line is BC3, so you can see where things sit relative to those anchors. The green bar is our best MoE view — tertile — at about point seven six nine. That’s less than one percentage point better than mean F7, and you still need about eight points to catch composition.

So pooling is real, but tiny. It does not clear the control. Research question two is also no. Localization-aware aggregation was not the main failure mode.

---

## Slide 6 — Family and multidomain overview

Now we go finer.

Left panel is family retrieval. Y-axis is family@10: among the top ten neighbors, is there an **exact** match on the primary HMMER Pfam accession? Absolute numbers are low for everyone — expected under hard cross-genus exact matching — but MoE is around point zero four, composition around point two six. That’s about minus twenty-one points, on almost ten thousand queries, with a tight confidence interval.

Right panel is the multidomain full-hit version. Here the query has at least two distinct Pfams. A full hit means the union of Pfams from the top ten neighbors recovers *every* Pfam on the query. Composition is around point two four; the MoE pooling variants are all around point zero three.

So going to finer labels does not favor MoE. If anything the gap gets worse. That answers research question three, and it sets up four.

---

## Slide 7 — RQ4 figure

This is the multidomain detail slide, and I want to linger on the metrics because they’re easy to mix up.

X-axis is feature view: BC3 on the left as control, then F7 and two pooling variants. Y-axis is the fraction of multidomain queries.

We plot two related metrics for each view. The legend shows both colors for each metric so it stays consistent with the bars.

**Mean component recall at ten** — that’s dark gray for BC3 and blue for MoE. For one query, look at its set of Pfam domains. Look at the union of domains from its top ten neighbors. What fraction of the query’s domains show up in that union? Average that over queries. So if a protein has four Pfams and neighbors recover three of them, recall is point seven five for that query.

**Full hit at ten** — light gray for BC3, orange for MoE — is the strict version: recall equals one. You recovered every domain. That’s the paired win metric we pre-registered for this claim.

What you see is composition recovering a meaningful share — recall near point two nine, full hit near point two four — while every MoE view is clustered near the floor. Tertile and slide-max don’t help. So the “MoE is better at multidomain / localization” product claim is not supported on this panel.

---

## Slide 8 — All endpoints

One board for the whole Phase 0 to Phase 1 progression.

X-axis is the paired delta — MoE minus BC3 — in percentage points. Anything left of zero means MoE loses. Y-axis is the four primary endpoints: Phase 0 broad with mean F7, Phase 1 broad with best pooling, family, and multidomain full hit.

Broad moved a little with pooling, from about minus nine point two to minus eight point four. Family and multidomain are both around minus twenty to minus twenty-one. So Phase 1 did not reverse Phase 0. That’s the headline I’d put on the closeout.

---

## Slide 9 — RQ5 figure

After that negative, we asked whether there was still a composition-weak niche — Phase 1B.

Left panel is Regime A, remote family. Same leave-genus hard setting, but we only keep queries whose best remaining same-family atlas neighbor is at most forty percent amino-acid identity. So you’re asking family retrieval when the easy near-id homologs are gone. N is about thirty-four hundred. MoE hit rate around point zero five, composition around point two zero. Delta about minus fifteen points. Even there, composition wins.

Right panel summarizes the paired gaps. A at minus fifteen, C — hypothetical broad label but HMMER still assigns a family — at about minus twenty-one. B, short fragments, is the gray hatched stub. That’s incomplete on purpose in the plot: fragment prep and BC3-on-fragment exist, but MoE fragment features and the retrieval eval are not finished, so we are *not* calling B a fail.

The footer is today’s hygiene QC. About twenty-two percent of the remote-family slice has zero percent identity in the histogram — seven hundred forty-four out of thirty-four hundred. That’s a caution that some of those may be “missing MMseqs hit” rather than truly remote. It’s descriptive QC on the older AC slice, not a confirmatory rebuild. I’m not claiming that cleaning it would flip a fifteen-point gap. Science decision from today: fail on the arms we finished; B incomplete; do not scale to more genomes — P0-B — off this.

---

## Slide 10 — Ask

So here’s what I’m asking the team.

I think we should close Phase 1 as a valid negative for frozen MoE routing as a drop-in replacement for composition on functional retrieval under these controls. The engineering is good enough that this is a science result, not a missing-job artifact.

Then pick one primary follow-up:

Option A is product reframing. Maybe MoE is useful for coding-region detection, out-of-distribution flags, or abstain — and composition or HMMER owns the label. That matches the evidence and it’s the cheapest.

Option B is finish or deliberately abandon the short-fragment regime. That’s the real composition-handicap experiment. Only worth it if we still want that shot.

Option C is one controlled probe of hidden-state features like F6 or F8, with a leakage audit and a pre-registered win rule. Last “same frozen model” attempt on retrieval.

Option D is representation repair or retraining. That’s new project scope, not a Phase 1 patch.

My recommendation is A, or finish-or-drop B on purpose. I do not want to reopen pooling campaigns or scale genomes from here.

That’s it — happy to take questions.
