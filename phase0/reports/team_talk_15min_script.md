# Team talk script — MoE vs composition (~15 minutes)

**Deck:** `team_talk_15min_jgi.pptx`  
**How to use this:** Read it almost out loud. It is written as what you say, not as slide notes.

---

## Slide 1 — Title

Hey everyone — thanks for the time. I’m going to give a quick update on the MoE retrieval annotator work, about fifteen minutes. Same twenty-genome panel, same honest evaluation controls. I’ll start with one minute of “why this method,” including how it connects to Junho’s clustering results, then go through the research questions and the plots, and finish with interpretation and an ask. Feel free to jump in anytime.

---

## Slide 2 — Why retrieval annotation? (background)

Before the scores, why are we doing retrieval-based annotation at all, and how does that sit next to Junho’s work?

Junho’s thread — left side of the figure — asks whether MoE **routing fingerprints** carry biology. He takes per-gene routing features, reduces them, runs UMAP and Leiden, and looks for clusters that line up with function-related structure. The hopeful reading is: genes that the model routes similarly tend to sit near each other, and those neighborhoods look biologically non-random.

This project takes that same geometric intuition and turns it into a **product-style annotator**. Right side of the figure: we build a labeled **atlas** of CDS in feature space — MoE routing views, or composition as a control — then for a new unlabeled query we find its nearest atlas neighbors and **transfer labels by vote**. If neighbors share a broad category or a Pfam family, we propose that label for the query. That’s retrieval-based annotation: no new classifier training step, just “who are you close to, and what are they labeled?”

Why that is attractive: it is label-efficient, it reuses whatever representation we already extract from GenomeOcean MoE, it gives an abstain path when neighborhoods are mixed, and it is the natural productization of “neighbors in embedding space share function.” If Junho’s clustering signal is real for annotation, nearest-neighbor transfer should work. If it fails against a strong composition control under honest splits, that tells us the clustering intuition does not automatically buy a functional annotator — which is exactly what the later slides test.

You’ll also see an animated GIF of the same idea in the repo if you want it for slides elsewhere — query star, grow top-k red rings, then vote. The static two-panel figure is what I’m showing here.

---

## Slide 3 — Research questions

So here’s the arc in five questions.

First: under our strict split and identity rules, does the frozen GenomeOcean MoE routing fingerprint — that’s the F7 view we’ve been using — beat a simple amino-acid composition baseline called BC3?

Second: if the answer is no because mean pooling is washing out localized signal, do better ways of pooling the MoE tokens fix that?

Third: maybe broad functional labels are too coarse. If we go to exact Pfam family labels from HMMER, does MoE start looking better?

Fourth: there’s a localization / multidomain product story — fusion-style proteins with multiple Pfams. Can MoE recover those domain components from neighbors better than composition?

And fifth, which is the Phase 1B follow-up: even if MoE loses on the full panel, is there a niche where composition is weak — remote families, short fragments, or “hypothetical” text with HMMER evidence — where MoE actually wins?

That’s the whole scientific through-line.

---

## Slide 4 — Win rule

Before the figures, I need thirty seconds on how we decide a win, because I’ll keep saying things like “delta of minus nine points.”

Everything is under **leave_genus**: the query’s genus is not allowed in the atlas, so you can’t cheat by retrieving near-identical same-genus genes.

And **hard identity**: before we do nearest-neighbor search, we remove atlas members in the same MMseqs cluster-70 as the query. So close amino-acid identity mates are gone.

The primary metric is **retrieval@10**, or hit@10. For each query protein, we retrieve its ten nearest atlas neighbors in feature space. Then we ask a yes/no question: does *any* of those ten share the label we care about — broad function, or exact Pfam family, depending on the experiment? If yes, the query scores one; if no, zero. The number on the plot is the average of that over all queries — so 0.85 means eighty-five percent of queries had at least one correct label in the top ten.

When I say MoE versus BC3, we do that **paired**. Same queries, both methods. We look at MoE minus BC3 per query, then the mean of that difference. A pre-registered win needs that mean positive, with a confidence interval whose lower bound is above zero. Negative delta means MoE is losing.

And just to say it clearly: BC3 is a twenty-dimensional amino-acid composition vector. It’s a strong scientific control. It is not the MoE product.

---

## Slide 5 — RQ1 figure

Okay, Phase 0 baseline — this is where we were after the first closeout.

What you’re looking at is grouped bars. On the x-axis, two identity settings: hard and very_hard. On the y-axis, broad-function retrieval@10 — that same “did any of the top ten share the broad label” rate.

Blue is F7 with ordinary mean pooling over the CDS. Gray is BC3. Under hard leave-genus, MoE sits around point seven six, composition around point eight five. That red delta of about minus nine percentage points is the gap. Very-hard is basically the same story.

So research question one is a no. MoE routing does not beat composition on this panel under the locked controls. Phase 1 was basically: can we reverse that?

---

## Slide 6 — RQ2 figure

Next we asked whether mean pooling was the problem.

Same y-axis — broad retrieval@10. X-axis is how we aggregate MoE token-level routing into one vector per gene: the composition control on the left, then tertile — five-prime, middle, three-prime thirds — then max, mean-plus-max, sliding-window max over three-hundred base windows, and plain mean again.

The dashed orange line is Phase 0 mean F7, and the dotted gray line is BC3, so you can see where things sit relative to those anchors. The green bar is our best MoE view — tertile — at about point seven six nine. That’s less than one percentage point better than mean F7, and you still need about eight points to catch composition.

So pooling is real, but tiny. It does not clear the control. Research question two is also no. Localization-aware aggregation was not the main failure mode.

---

## Slide 7 — Family and multidomain overview

Now we go finer.

Left panel is family retrieval. Y-axis is family@10: among the top ten neighbors, is there an **exact** match on the primary HMMER Pfam accession? Absolute numbers are low for everyone — expected under hard cross-genus exact matching — but MoE is around point zero four, composition around point two six. That’s about minus twenty-one points, on almost ten thousand queries, with a tight confidence interval.

Right panel is the multidomain full-hit version. Here the query has at least two distinct Pfams. A full hit means the union of Pfams from the top ten neighbors recovers *every* Pfam on the query. Composition is around point two four; the MoE pooling variants are all around point zero three.

So going to finer labels does not favor MoE. If anything the gap gets worse. That answers research question three, and it sets up four.

---

## Slide 8 — RQ4 figure

This is the multidomain detail slide, and I want to linger on the metrics because they’re easy to mix up.

X-axis is feature view: BC3 on the left as control, then F7 and two pooling variants. Y-axis is the fraction of multidomain queries.

We plot two related metrics for each view. The legend shows both colors for each metric so it stays consistent with the bars.

**Mean component recall at ten** — that’s dark gray for BC3 and blue for MoE. For one query, look at its set of Pfam domains. Look at the union of domains from its top ten neighbors. What fraction of the query’s domains show up in that union? Average that over queries. So if a protein has four Pfams and neighbors recover three of them, recall is point seven five for that query.

**Full hit at ten** — light gray for BC3, orange for MoE — is the strict version: recall equals one. You recovered every domain. That’s the paired win metric we pre-registered for this claim.

What you see is composition recovering a meaningful share — recall near point two nine, full hit near point two four — while every MoE view is clustered near the floor. Tertile and slide-max don’t help. So the “MoE is better at multidomain / localization” product claim is not supported on this panel.

---

## Slide 9 — All endpoints

One board for the whole Phase 0 to Phase 1 progression.

X-axis is the paired delta — MoE minus BC3 — in percentage points. Anything left of zero means MoE loses. Y-axis is the four primary endpoints: Phase 0 broad with mean F7, Phase 1 broad with best pooling, family, and multidomain full hit.

Broad moved a little with pooling, from about minus nine point two to minus eight point four. Family and multidomain are both around minus twenty to minus twenty-one. So Phase 1 did not reverse Phase 0. That’s the headline I’d put on the closeout.

---

## Slide 10 — RQ5 figure

After that negative, we asked whether there was still a composition-weak niche — Phase 1B.

Left panel is Regime A, remote family. Same leave-genus hard setting, but we only keep queries whose best remaining same-family atlas neighbor is at most forty percent amino-acid identity. So you’re asking family retrieval when the easy near-id homologs are gone. N is about thirty-four hundred. MoE hit rate around point zero five, composition around point two zero. Delta about minus fifteen points. Even there, composition wins.

Right panel summarizes the paired gaps. A at minus fifteen, C — hypothetical broad label but HMMER still assigns a family — at about minus twenty-one. B, short fragments, is the gray hatched stub. That’s incomplete on purpose in the plot: fragment prep and BC3-on-fragment exist, but MoE fragment features and the retrieval eval are not finished, so we are *not* calling B a fail.

The footer is today’s hygiene QC. About twenty-two percent of the remote-family slice has zero percent identity in the histogram — seven hundred forty-four out of thirty-four hundred. That’s a caution that some of those may be “missing MMseqs hit” rather than truly remote. It’s descriptive QC on the older AC slice, not a confirmatory rebuild. I’m not claiming that cleaning it would flip a fifteen-point gap. Science decision from today: fail on the arms we finished; B incomplete; do not scale to more genomes — P0-B — off this.

---

## Slide 11 — Why MoE loses, and what that means

So let me say the interpretation out loud, because “MoE loses to BC3” can sound like “throw the model away,” and that is not what I think the data say.

Why does MoE lose on these tasks? A few layered reasons.

First, the labels we care about — broad function and Pfam family — are tightly tied to amino-acid chemistry and domain identity. BC3 is basically a clean summary of residue composition. On a problem that correlates hard with composition, that control is near purpose-built. We are not comparing MoE to a weak null; we are comparing it to a strong, task-aligned baseline.

Second, F7 is a routing fingerprint. It summarizes how the GenomeOcean mixture-of-experts chooses experts along a DNA sequence. That is a signal about how the language model reads nucleotides. It is not, by construction, a embedding of chemical similarity or Pfam homology. So if your product claim is “neighbors in MoE space share function,” you are asking routing geometry to do a job it was not trained to advertise.

Third — and this matters — we already tested the “mean pooling washed it out” story. Tertile and sliding windows bought less than a point over mean F7. You cannot explain an eight-to-twenty-one-point deficit to composition with aggregation alone. The failure is not an engineering footnote about pooling.

What does that mean? It means the pre-registered claim failed: frozen MoE routing is not a drop-in replacement for composition on functional retrieval under leave-genus hard controls on this panel. That is a real negative for that product bet.

Does that mean MoE is useless? No. It means this particular use — MoE features as the primary functional annotator versus composition — is the wrong claim. MoE can still be useful for things composition is bad at: coding versus noncoding, odd sequences, out-of-distribution flags, abstain logic, or other GenomeOcean tasks we have not made the primary endpoint here. Losing to BC3 on Pfam retrieval is evidence against one application, not a death certificate for the model.

---

## Slide 12 — Weaknesses and what would make this more robust

I also want to be honest about where this project is still soft, and what would make the negative harder to dismiss — or, if we keep going, what would make a future positive more trustworthy.

Weaknesses right now. The panel is twenty genomes. That is enough to block scaling under our preregistration, but it is not proof that MoE can never win on other taxa, other labels, or other tasks. Family and multidomain absolute hit rates are low for everyone under exact Pfam and hard cross-genus rules — the relative MoE gap is still clear, but the absolute numbers look grim and need careful framing. GFF Pfam on this panel was empty, so we lean on HMMER; that is scientifically better, but it is a different ground truth than the original GFF story. Regime A still has that twenty-two percent zero-id pile on descriptive QC — we have not run the confirmatory rebuild with require-observed-pident. Regime B, the true composition handicap with short fragments, is incomplete. Annotator calibration did not hit the selective-prediction targets, and earlier L3 evaluation was broken by empty GFF labels until we switched to HMMER. And we never put MoE head-to-head against a traditional search ceiling like HMMER or BLAST on the same queries in this closeout.

What would make results more robust. Finish or formally abandon Regime B so “composition-weak” is either closed or defined as incomplete. Optionally rebuild Regime A under the stricter observed-pident rule and show the paired CI barely moves — that kills the “slice bug explains the gap” objection. Add an external ceiling: same queries, HMMER or DIAMOND, so we know where MoE and BC3 sit versus the classical tool, not just versus each other. Expand only after a pre-registered win somewhere — not before. If we touch F6 or F8, require a leakage audit first. Keep reporting secondary metrics — precision at ten, MRR — next to hit at ten so binary retrieval cannot hide a different ranking story. And keep calibration honest: if the fit fails the target, say failed; do not dress a fallback threshold as a calibrated operating point.

Those are the knobs. None of them reopen “just pool better” as the main plan.

---

## Slide 13 — Ask

So here is the ask.

Close Phase 1 as a valid negative for frozen MoE routing as the functional label engine against BC3 on this panel. The pipeline is trustworthy enough that this is science, not a missing-job artifact.

Then pick one primary next bet — not four in parallel.

Option A: reframe the product. MoE is not the thing that owns Pfam labels. Composition or HMMER owns labels; MoE may still earn a role in coding detection, OOD, or abstain. That matches the evidence and costs the least.

Option B: finish or deliberately abandon short fragments. That is the remaining composition-handicap experiment. Do it on purpose, or write the dated abandon note — do not leave it half-open forever.

Option C: one controlled F6/F8 probe, only with leakage audit and a pre-registered win rule. Last same-frozen-model shot on retrieval.

Option D: representation repair or retraining. New project. Not a Phase 1 patch.

What I do not want: another pooling campaign, or scaling to P0-B genomes because maybe more data fixes a control gap this large.

My recommendation is A, or finish-or-drop B deliberately. Happy to argue the interpretation — especially the “does this mean MoE is useless” question — and then lock a decision.
