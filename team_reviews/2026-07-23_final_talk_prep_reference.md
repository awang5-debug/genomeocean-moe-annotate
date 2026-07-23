# Talk prep reference — GenomeOcean MoE annotation (8 min)

**Date:** 2026-07-23  
**Deck (locked for talk):** `team_reviews/final presentation (2).pptx` (17 slides, 10.00 × 5.62 in)  
**Speaker:** Linjian (Anthony) Wang  
**Mentor:** Zhong Wang, Ph.D. · JGI  

**How to use this doc**
- This is your laptop prep / teleprompter companion.
- **Slides are frozen** unless something is factually wrong (none blocking found at freeze time).
- When your slide footnotes and the on-slide claim wording disagree on *strength of claim*, **the slide wording wins**.
- `[CLICK]` = next animation on the current slide. `[NEXT]` = advance to the next slide.

---

## 1. One-sentence thesis

Frozen **GenomeOcean MoE routing** carries usable biological structure, and in a small controlled test it can **rescue a niche of DIAMOND-gap genes** that amino-acid composition also misses — as a **complement**, not a replacement for homology or composition.

---

## 2. Claim boundary (read before every rehearsal)

### You may claim
- Homology tools (DIAMOND, HMMER, eggNOG, …) are **state-of-the-art** and strong on knowns.
- Genomic LMs are a different paradigm; GenomeOcean is trained at large metagenome scale (~645.4 Gbp in the slide figure).
- GO-MoE is **(Router + 8 Experts) × 12 Layers** (matches project constants `N_EXPERTS=8`, `N_LAYERS=12`).
- Prior GO-MoE work shows encouraging structure (e.g. RNA / regulatory); CDS routing looked more indiscriminate — that motivated your project.
- Your prototype is **retrieval** with **frozen** GO-MoE, evaluated against **DIAMOND** and **amino-acid composition**.
- On confirmation gaps: DIAMOND abstains on a real slice (~15% on the figure); among gaps there is a real **MoE-only** niche (~7.2%, n=1,545 of 21,420).
- MoE-only rescues (vs Neither, on composition-fail gaps) tend to be longer: **genome-mean Δ ≈ +35 aa**, **95% CI [15, 56]** (excludes 0).
- Take-homes as on slides: GO-MoE has learned semantics; GO-MoE **may** help with annotation.

### You must not claim
- “Traditional tools” (your own footnote: say **state-of-the-art**).
- MoE **beats** composition on DIAMOND gaps (Comp-only 19.1% > MoE-only 7.2%).
- MoE **fixes** DIAMOND or yields “comprehensive” annotation with DIAMOND.
- MoE is the **default gap filler** / product Pass / `DIAMOND_MoE_BC3`.
- “Greatly simplifies protein annotation” (footnote temptation; your footnote also says don’t overstate).
- BLAST already proved under-search / rescued abstains (Workstream C not part of this deck).
- That the tested length effect is **377 − 288 = +89 aa** (that is pooled descriptive only).

---

## 3. Narrative arc (what the animations already encode)

| Block | Slides | Story beat |
|-------|--------|------------|
| Hook | 1–4 | What is function annotation → homology SOTA → gap (unknowns / many tools) → gLMs |
| Paradigm | 5–7 | gLMs ≈ fill-in-the-blank → GenomeOcean scale → classifier/AE still need labels |
| Why MoE | 8–9 | Tokens → router → 8 experts → (R+8)×12 → routing fingerprint as numbers |
| Motivation | 10 | RNA/reg OK; **CDS routed indiscriminately** → your opening |
| Method | 11 | MoE atlas → query → retrieve → label vs DIAMOND & composition |
| Results | 12–14 | DIAMOND abstains → contingency / pie → length niche |
| Close | 15–17 | Semantics learned; **may** help; thanks |

---

## 4. Timing map (~8:00)

| Time | Slides | Focus |
|------|--------|--------|
| 0:00–0:20 | 1 | Hook |
| 0:20–1:40 | 2–4 | Annotation + homology + gLM |
| 1:40–3:05 | 5–7 | gLM analogy + GO + label bottleneck |
| 3:05–4:10 | 8–9 | MoE mechanics + fingerprint |
| 4:10–4:40 | 10 | Prior wins / CDS gap |
| 4:40–5:20 | 11 | Retrieval strategy |
| 5:20–6:35 | 12–13 | **Core result** (protect this) |
| 6:35–7:15 | 14 | Length + CI |
| 7:15–7:50 | 15–16 | Take-homes |
| 7:50–8:00 | 17 | Thanks |

**If you run long:** compress slide 9 (architecture + fingerprint in one breath). **Never cut 12–14.**

---

## 5. Numbers cheat sheet

| Fact | Value |
|------|--------|
| GO training scale (slide) | ~645.4 Gbp diverse metagenomes |
| MoE shape | 8 experts × 12 layers |
| Citation | Wu et al., bioRxiv 2025 |
| DIAMOND (approx on figure) | ~84% correct · ~2% incorrect · ~15% abstain |
| Gap contingency n | 21,420 |
| Both correct | 6,792 (31.7%) |
| Composition only | 4,081 (19.1%) |
| **MoE only** | **1,545 (7.2%)** |
| Neither | 9,002 (42.0%) |
| Length pooled means | MoE only **377** aa · Neither **288** aa |
| **Genome-mean Δ (primary)** | **+35 aa** |
| **95% CI** | **[15, 56]** (excludes 0) |
| Genomes in length contrast | ~74 with both strata; 47 Δ>0 / 27 Δ<0 |

---

## 6. Genome-mean Δ (memorize for Q&A)

**Genome-mean Δ** is the average *per-genome* length gap, not the gap between the two big pooled bars.

For each genome that has both groups:

1. Mean length of its **MoE-only** gap genes  
2. Mean length of its **Neither** gap genes  
3. Δ_genome = (1) − (2)

Then:

**genome-mean Δ = average of those Δ_genome values** (here ~74 genomes) → **+35 aa**

**Why not 377 − 288 (+89)?**
- Pooled means weight genomes with many genes more heavily.
- Genome-mean Δ gives each genome **equal vote**.
- The **95% CI [15, 56]** belongs to the genome-mean Δ.

**Talk line:** “On a typical genome, MoE-only rescues run about 35 amino acids longer than the double-failures; the 95% CI stays above zero.”

---

## 7. Slide-by-slide briefing

### Slide 1 — Title
**On screen:** Exploring AI for Protein Function Annotation · Anthony · Zhong Wang · JGI  
**Animation:** none  
**Footnotes:** none  
**Intent:** Who you are + one-line question.  
**Don’t:** Promise a product or “we fixed annotation.”

---

### Slides 2–4 — Annotation → homology → gLM

**Shared footnotes (slides 2–4):**
1. What is function annotation — tell the audience.  
2. Don’t say “traditional.” They’re **state-of-the-art** tools.  
3. Challenges: manage many tools; most trained/dependent on known refs; gap = unknowns.

| Slide | Clicks | What appears |
|-------|--------|----------------|
| 2 | 1 | Functions / Applications |
| 3 | 1 | DIAMOND · eggNOG · HMMER · Many tools / Homology |
| 4 | 2 | Homology block **exits**, then **gLM** enters |

**Talking points**
- DNA → protein → function → applications.  
- Homology tools excellent on knowns.  
- Pain: tool sprawl + known-reference dependence.  
- Bridge: genomic language models.

---

### Slides 5–7 — Existing gLM approaches

**Shared footnotes (slides 5–7):**
- Want a different way to approach function annotation.  
- Intuition: GO trained on diverse genomes — does it hold the info?  
- Internals aren’t plug-and-play.  
- Classifier / autoencoder still need labeled data and per-type training = old paradigm, same limitations as homology dependence on knowns.  
- Use simpler language than “sparse autoencoder review” unless asked.

| Slide | Clicks | Content |
|-------|--------|---------|
| 5 | 2 | “My dog is ___” → “AAACCC ___” |
| 6 | 2 | Wu et al. 2025 → long DNA fill-in; ecotype donut / 645.4 Gbp |
| 7 | 2 | Autoencoder → “Labeled data / Per-type training” |

**Talking points**
- Same fill-in intuition as LLMs.  
- GenomeOcean: huge, diverse pretraining.  
- Common gLM-for-annotation patterns still need labels per type → motivation for retrieval / routing features.

---

### Slides 8–9 — Why GenomeOcean MoE?

**Shared footnotes:**
- Brief MoE explanation.  
- Your Q: does the router route based on biology / learned structure?  
- Likely need both embeddings + routing features in the long run.  
- Motivation: if routing works, maybe you don’t train a model for every annotation type.

| Slide | Clicks | Order |
|-------|--------|-------|
| 8 | 3 | DNA tokens → Router → E1–E8 |
| 9 | 6 | Hidden states → Next layer → “(Router+8)×12” → Routing fingerprint → Numbers (duplicate click on same shape) |

**Fact check:** Architecture line matches code. Fine to say.

**Talking points**
- MoE = router sends tokens to specialized experts.  
- Your handle = **routing fingerprint** (which experts used) → numeric feature vector.  
- Scientific Q: does that fingerprint carry protein-function signal?

---

### Slide 10 — Encouraging discoveries

**Footnotes:**
1. Junho trained a small-scale MoE (notes say ~8×100M class) — proof of concept.  
2. Junho + Beto: routers route on learned info (RNA, regulatory).  
3. CDS / proteins look more indiscriminate — that’s where you started.  
4. “The bars here aren’t good” — don’t lean on bar chart aesthetics; speak the three bullets.

| Clicks | Reveal |
|--------|--------|
| 1 | Annotate regulatory elements |
| 2 | Route CDS indiscriminately |

**Caution:** If unsure of exact “8×100M” wording for this audience, say “smaller-scale MoE with eight experts.”

---

### Slide 11 — Strategy: MoE-based annotation

**Footnotes:** Strategy = your approach + how you evaluate.

| Click order | Reveal |
|-------------|--------|
| 1 | MoE-based reference |
| 2 | Query |
| 3 | 2. Retrieve |
| 4 | [group] |
| 5 | 3. Label |
| 6 | vs. DIAMOND · amino acid composition |

**Three moves**
1. Freeze GO-MoE; embed labeled atlas.  
2. Embed query; retrieve neighbors.  
3. Vote / abstain.  

**Controls:** DIAMOND (homology) and AA composition (strong non-LM baseline).  
**Don’t:** Imply you fine-tuned GO-MoE end-to-end for a shipped product.

---

### Slide 12 — DIAMOND isn’t perfect

**Animation:** none  
**Figure:** Left — Correct / Incorrect / Abstain. Right — gap contingency (Both / MoE only / Comp. only / Neither). Green arrow: abstains → gap analysis.

**Talking points**
- DIAMOND is strong overall (~84% correct on the figure).  
- ~15% abstain = gap genes = where beyond-homology methods might matter.  
- Right panel asks who can still call among gaps.

---

### Slide 13 — MoE helps  *(money slide — slow down)*

**Footnotes:**
- Highlight this result.  
- Smaller model → promising direction, not a product claim.  
- MoE may help on what homology/DIAMOND misses (DIAMOND trades sensitivity for speed vs BLAST).  
- Quick test idea: can BLAST rescue abstains? — **do not claim results in this talk.**  
- Pie is the right visual; legend is on-slide.  
- Expectation: unknowns may look even more interesting with better/larger models — expectation only.

**Pie + legend (DIAMOND-gap contingency)**

| Category | n | % |
|----------|---|---|
| Both correct | 6,792 | 31.7% |
| Composition only | 4,081 | 19.1% |
| **MoE only** | **1,545** | **7.2%** |
| Neither | 9,002 | 42.0% |
| **Total** | **21,420** | 100% |

**Required honesty**
- Title “MoE helps” ≠ “MoE wins the gaps.”  
- Comp-only ≫ MoE-only; Neither is largest.  
- Frame: **niche complement** on DIAMOND gaps.

---

### Slide 14 — MoE helps long proteins

**Figure:** Length: MoE only vs Neither (composition-fail gaps)  
**Bars:** 377 vs 288 (pooled means — descriptive)  
**Title stats:** Genome-mean Δ = +35 aa · 95% CI [15, 56]

**Speak the genome-mean Δ + CI**, not +89.

---

### Slides 15–16 — Take-home

**Footnotes (resolve conflict this way):**
- Temptation in notes: “greatly simplify,” “DIAMOND + MoE → comprehensive.”  
- Same notes: **careful not to overstate; not supported by data.**  
- **On-slide text is correctly hedged** → follow slides.

| Slide | Anim | Line |
|-------|------|------|
| 15 | 1 click (MoE cartoon) | GO-MoE has learned semantics |
| 16 | none | + GO-MoE may help with annotation |

**Safe close:** Homology first; MoE is an interesting niche signal; watch as models scale.

---

### Slide 17 — Acknowledgements

**Footnotes:** Mention overall intern experience.  
Thank mentor; GenomeOcean (NW + JGI); fellow interns; Data Carpentry; Lawrencium & Dori; JGI internship program. ~20–30 seconds.

---

## 8. Phrase bank

### Say
- “State-of-the-art homology tools”
- “Frozen GO-MoE” / “retrieval-based prototype”
- “DIAMOND abstains on about fifteen percent”
- “MoE-only niche — about seven percent of the gaps”
- “Complement, not replacement”
- “Genome-mean delta about +35 amino acids; 95% CI from 15 to 56”
- “May help with annotation”

### Don’t say
- “Traditional tools”
- “MoE beats composition / fixes DIAMOND”
- “Greatly simplifies protein annotation”
- “Comprehensive annotation with DIAMOND + MoE”
- “BLAST already proved under-search”
- “MoE should be the default gap filler”
- “The effect size is 89 amino acids”

---

## 9. Likely Q&A

**Q: Does MoE beat composition?**  
A: Not on these DIAMOND gaps overall — Comp-only is larger (~19% vs ~7% MoE-only). MoE-only is a smaller but real niche.

**Q: Why not just use DIAMOND?**  
A: It’s great when it calls; ~15% abstain. That’s the residue we studied.

**Q: Is this production-ready?**  
A: No. Small-scale / controlled test. Practical path stays homology-first; composition is a strong classical control. MoE is exploratory complementarity.

**Q: What’s a routing fingerprint?**  
A: A summary of which MoE experts were used for a gene’s tokens — a numeric feature vector from the frozen model.

**Q: Why genome-mean Δ not 377 vs 288?**  
A: 377/288 pool all genes (big genomes dominate). Genome-mean averages each genome’s own MoE-only vs Neither gap so each genome votes once; the CI is on that.

**Q: BLAST vs DIAMOND?**  
A: DIAMOND is faster / less sensitive by design. Whether BLAST fills these abstains is a separate ceiling check — not claimed in this talk.

**Q: What would scale change?**  
A: Larger MoE / richer labels might grow the MoE-only niche — that’s an expectation, not a result here.

---

## 10. Click rehearsal checklist

- [ ] Slides 2–4: homology language = SOTA, not “traditional”
- [ ] Slide 7: land on “labels / per-type” as the limitation
- [ ] Slide 9: don’t rush six clicks — group into 2–3 verbal chunks
- [ ] Slide 11: end on **vs DIAMOND & composition**
- [ ] Slide 13: say MoE-only **and** that Comp-only is larger
- [ ] Slide 14: say **+35 / CI**, not +89
- [ ] Slides 15–16: “may help,” not “simplifies everything”
- [ ] Slide 17: 20–30 s max

---

## 11. Full 8-minute script (teleprompter)

Say this almost verbatim. Casual-professional tone. Times are cumulative targets.

---

### [0:00] Slide 1 — Title

Hi everyone — I’m Anthony Wang. Over this internship I asked a pretty simple question with a messy answer: can **GenomeOcean’s mixture-of-experts model** help with **protein function annotation**, especially where today’s homology tools leave gaps?

`[NEXT]`

---

### [0:20] Slide 2 — What is annotation?

When we say protein function annotation, we mean this pipeline: you start from **DNA**, you get the **protein**, and you want to know what it **does** —

`[CLICK]`  
— because those functions drive real applications in biotech, microbiomes, and so on.

`[NEXT]`

---

### [0:45] Slide 3 — Homology tools

So how do people annotate today? Mostly with **state-of-the-art homology tools** — things like DIAMOND, HMMER, eggNOG.

`[CLICK]`  
They’re excellent when a close relative is already in the databases. The challenge is practical: you’re juggling many tools, and most of them still lean on **known references** — so truly novel proteins are where things get hard.

`[NEXT]`

---

### [1:15] Slide 4 — Enter gLMs

That opens the door to a different idea.

`[CLICK]` — homology tools step aside —  
`[CLICK]` — **genomic language models**, or gLMs.  
Instead of only matching known proteins, can a model trained on huge amounts of DNA carry useful functional signal in its internals?

`[NEXT]`

---

### [1:40] Slide 5 — How gLMs think

Intuitively they’re like the text models you already know.

`[CLICK]`  
“My dog is ___.”

`[CLICK]`  
Same idea with DNA: “AAACCC ___.”  
If the model fills that in well, maybe its representations encode biology we can reuse for annotation.

`[NEXT]`

---

### [2:05] Slide 6 — GenomeOcean

The model in this story is **GenomeOcean** — trained on really diverse metagenomes, on the order of **645 Gbp** across environments.

`[CLICK]`  
That’s Wu et al., bioRxiv 2025.

`[CLICK]`  
So the bet is: with training data that broad, functional patterns *could* be inside the network — the question is how to get them out without reinventing a labeled classifier for every function type.

`[NEXT]`

---

### [2:35] Slide 7 — Old paradigm still needs labels

A lot of gLM annotation work still looks like the old paradigm.

`[CLICK]`  
You put a **classifier** on top — or you use something like an **autoencoder** probe.

`[CLICK]`  
Either way you usually need **labeled data** and **per-type training**. That gets tedious fast if you care about many functions.  
So I wanted a different route: if the MoE **router** already separates biology, maybe we can annotate by **retrieval**, without training a new head for every label.

`[NEXT]`

---

### [3:05] Slide 8 — Why MoE?

That’s why GenomeOcean’s **mixture-of-experts** design matters.

`[CLICK]`  
DNA is broken into tokens.

`[CLICK]`  
A **router** decides where each token goes.

`[CLICK]`  
Among **eight experts**.

`[NEXT]`

---

### [3:30] Slide 9 — Routing fingerprint

Zooming in one level:

`[CLICK]`  
You can read **hidden-state embeddings**.

`[CLICK]`  
Information moves to the **next layer**.

`[CLICK]`  
Architecturally it’s **(router + 8 experts) × 12 layers**.

`[CLICK]`  
And the readout I care about is the **routing fingerprint** — which experts got used along the way.

`[CLICK]` `/` `[CLICK]`  
Those are basically **numbers** we can treat as a feature vector.  
My question: does that routing carry protein-function signal — and if it does, maybe we don’t need a new model for every annotation type.

`[NEXT]`

---

### [4:10] Slide 10 — Encouraging discoveries

There’s already encouraging evidence from the GenomeOcean-MoE work — Junho’s smaller-scale MoE, and observations from Junho and Beto.

You can distinguish different types of **RNA**.

`[CLICK]`  
You can get signal on some **regulatory** elements.

`[CLICK]`  
But for **CDS — protein-coding sequence** — routing looked more indiscriminate. That’s the open problem I walked into.

`[NEXT]`

---

### [4:40] Slide 11 — Strategy

So here’s the prototype, in three moves.

`[CLICK]`  
Build an **MoE-based reference** atlas — labeled genes embedded with frozen GO-MoE.

`[CLICK]`  
Take a **query** DNA / CDS.

`[CLICK]`  
**Retrieve** nearest neighbors in that atlas.

`[CLICK]` *(group / query path)*  
`[CLICK]`  
Then **label** by neighbor vote — or abstain if the neighborhood is messy.

`[CLICK]`  
And I evaluate against strong controls people already trust: **DIAMOND** homology search, and plain **amino-acid composition**.

`[NEXT]`

---

### [5:20] Slide 12 — DIAMOND isn’t perfect

First, DIAMOND on our confirmation panel: it’s strong. Most genes are **correct**, almost none are clearly wrong, but about **fifteen percent abstain**.  
Those abstains — the **gap genes** — are where a beyond-homology method might actually matter. The right panel is asking: among those gaps, who can still call something — MoE, composition, both, or neither?

`[NEXT]`

---

### [5:50] Slide 13 — MoE helps *(slow down)*

This is the result I want you to remember — and I want to say it carefully.

We’re using a smaller MoE, so this is a **promising direction**, not a product claim.  
On DIAMOND gaps, most genes are still **neither** or shared. Composition-only wins are larger than MoE-only wins.  
But there *is* a real **MoE-only** slice — about **seven percent** of the gaps — genes composition also misses, where MoE still recovers a call.

So MoE isn’t replacing DIAMOND or composition. It’s a possible **complement** on a niche DIAMOND leaves behind — which is exactly the kind of place you’d hope a genomic LM might help.

`[NEXT]`

---

### [6:35] Slide 14 — Longer proteins

Those MoE-only rescues aren’t random. Looking at composition-fail gaps, MoE-only genes tend to be **longer** than the double-failures.  
The bars are pooled means — about **377** versus **288** amino acids — but the number we trust for inference is the **genome-mean delta**: about **+35 aa**, with a **95% CI from 15 to 56**, so it stays away from zero.  
In plain language: on a typical genome, the MoE-only rescues run longer than the ones nobody can save.

`[NEXT]`

---

### [7:15] Slide 15 — Take-home (1)

So the first take-home: **GO-MoE has learned semantics** — the router isn’t just a compute trick; prior work and this project support that routing carries usable structure.

`[CLICK]` *(MoE cartoon reminder)*  

`[NEXT]`

---

### [7:35] Slide 16 — Take-home (2)

And second: **GO-MoE may help with annotation** — in a small-scale, controlled test, as a complement on DIAMOND gaps, not as a drop-in replacement.  
I’m deliberately not claiming we “solved” annotation or that MoE should be the default filler. The honest story is: homology first, and MoE is an interesting niche signal worth watching as models scale.

`[NEXT]`

---

### [7:50] Slide 17 — Acknowledgements

Quick thanks — Zhong Wang; the GenomeOcean team at Northwestern and JGI — Junho, Lizhen, LeAnn, Rob, Fengchen; fellow interns Beto, Nicholas, Oceanus; Data Carpentry instructors; Lawrencium and Dori; and the JGI internship program. This summer was a great mix of science and engineering, and I’m grateful for it. Happy to take questions.

**(end ~8:00)**

---

## 12. Copy off Dori → laptop

```bash
# On Dori (or from a machine that can see this path):
cp "/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/team_reviews/2026-07-23_final_talk_prep_reference.md" ~/Desktop/

# Or scp from your laptop:
# scp awang5@<dori-host>:/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/team_reviews/2026-07-23_final_talk_prep_reference.md .
# scp awang5@<dori-host>:"/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/team_reviews/final presentation (2).pptx" .
```

**Companion files**
- Deck: `team_reviews/final presentation (2).pptx`
- This reference: `team_reviews/2026-07-23_final_talk_prep_reference.md`

---

## 13. Provenance / freeze note

Prepared for the internship final talk from deck `(2)` after animation + footnote extraction. Science hedges align with sealed project posture: DIAMOND/composition remain the practical reference; MoE-only gap rescues are niche complementarity, not MoE product Pass.
