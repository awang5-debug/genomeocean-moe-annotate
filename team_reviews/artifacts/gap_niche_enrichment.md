# Gap niche enrichment report

**Overarching RQ:** Where does MoE help when DIAMOND and composition both fail?

**Generated:** 2026-07-21T19:06:36Z
**Predictions:** `phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv`
**Status:** ok
**Decision:** **niche_hypotheses**

## Claim boundary

Overall gap gate remains Fail (MoE trails composition on all gaps). This report quantifies the MoE-only niche among composition-fail gaps only. Length niche is provisional until effect size + confounders (Q2/Q4/GC) are shown.

## Outcome counts (DIAMOND gaps)

- both: 6792
- moe_only: 1545
- comp_only: 4081
- neither: 9002

## Primary niche: composition-fail gaps

- Definition: composition_fail_gaps = moe_only + neither (DIAMOND gap and composition incorrect); moe_rescue = moe_only
- n composition-fail gaps: 10547
- n MoE rescues (moe_only): 1545
- pooled MoE rescue rate: 0.14648715274485635
- genome-mean MoE rescue rate: 0.13978279692768167

## Q5 genome replication

- GCF_000020485.1: MoE-only=9, Neither=68, Comp-only=26, Both=46
- GCF_000024805.1: MoE-only=112, Neither=261, Comp-only=92, Both=233
- GCF_000172995.2: MoE-only=19, Neither=170, Comp-only=86, Both=98
- GCF_000196535.1: MoE-only=6, Neither=71, Comp-only=35, Both=39
- GCF_000217815.1: MoE-only=15, Neither=59, Comp-only=32, Both=51
- GCF_000231015.2: MoE-only=18, Neither=95, Comp-only=64, Both=69
- GCF_000487995.2: MoE-only=10, Neither=81, Comp-only=22, Both=45
- GCF_000503895.1: MoE-only=12, Neither=118, Comp-only=51, Both=63
- GCF_000512915.1: MoE-only=7, Neither=82, Comp-only=22, Both=38
- GCF_000800805.1: MoE-only=18, Neither=60, Comp-only=40, Both=42
- GCF_000934545.1: MoE-only=9, Neither=118, Comp-only=29, Both=46
- GCF_000948985.2: MoE-only=36, Neither=292, Comp-only=89, Both=152
- GCF_001187785.1: MoE-only=26, Neither=86, Comp-only=41, Both=56
- GCF_001189295.1: MoE-only=111, Neither=269, Comp-only=101, Both=280
- GCF_001701025.1: MoE-only=33, Neither=210, Comp-only=157, Both=320
- GCF_001787355.1: MoE-only=15, Neither=83, Comp-only=41, Both=46
- GCF_001878675.1: MoE-only=34, Neither=94, Comp-only=45, Both=86
- GCF_001886735.1: MoE-only=23, Neither=172, Comp-only=51, Both=139
- GCF_001984825.2: MoE-only=29, Neither=227, Comp-only=107, Both=100
- GCF_002269385.1: MoE-only=15, Neither=87, Comp-only=44, Both=71
- GCF_002706425.1: MoE-only=14, Neither=116, Comp-only=43, Both=53
- GCF_002893765.1: MoE-only=14, Neither=100, Comp-only=48, Both=78
- GCF_003065605.1: MoE-only=13, Neither=59, Comp-only=38, Both=102
- GCF_003611035.1: MoE-only=20, Neither=83, Comp-only=52, Both=96
- GCF_003795145.1: MoE-only=14, Neither=90, Comp-only=50, Both=74
- GCF_003991565.1: MoE-only=19, Neither=113, Comp-only=56, Both=48
- GCF_004524775.2: MoE-only=9, Neither=67, Comp-only=34, Both=35
- GCF_006349365.1: MoE-only=3, Neither=82, Comp-only=27, Both=97
- GCF_007990365.1: MoE-only=13, Neither=118, Comp-only=31, Both=51
- GCF_008694105.1: MoE-only=23, Neither=120, Comp-only=52, Both=85
- GCF_009740285.1: MoE-only=16, Neither=75, Comp-only=48, Both=97
- GCF_013201665.1: MoE-only=19, Neither=124, Comp-only=53, Both=82
- GCF_013285385.1: MoE-only=14, Neither=203, Comp-only=72, Both=80
- GCF_013340765.1: MoE-only=10, Neither=85, Comp-only=49, Both=74
- GCF_013745115.1: MoE-only=10, Neither=57, Comp-only=30, Both=48
- GCF_014054725.1: MoE-only=5, Neither=64, Comp-only=21, Both=38
- GCF_014524565.1: MoE-only=14, Neither=74, Comp-only=45, Both=47
- GCF_015159595.1: MoE-only=15, Neither=112, Comp-only=53, Both=91
- GCF_015240255.1: MoE-only=14, Neither=114, Comp-only=39, Both=74
- GCF_016638705.1: MoE-only=24, Neither=156, Comp-only=80, Both=120
- GCF_017329545.1: MoE-only=28, Neither=180, Comp-only=86, Both=105
- GCF_017742995.1: MoE-only=31, Neither=163, Comp-only=82, Both=92
- GCF_018389385.1: MoE-only=14, Neither=127, Comp-only=38, Both=73
- GCF_019175485.1: MoE-only=35, Neither=137, Comp-only=82, Both=83
- GCF_019598945.1: MoE-only=24, Neither=191, Comp-only=70, Both=70
- GCF_019669985.1: MoE-only=17, Neither=126, Comp-only=39, Both=88
- GCF_019740355.2: MoE-only=19, Neither=96, Comp-only=45, Both=82
- GCF_019797845.1: MoE-only=20, Neither=226, Comp-only=88, Both=90
- GCF_020447175.2: MoE-only=10, Neither=90, Comp-only=37, Both=40
- GCF_021054785.1: MoE-only=15, Neither=63, Comp-only=29, Both=32
- GCF_023373525.1: MoE-only=15, Neither=104, Comp-only=54, Both=124
- GCF_023923225.1: MoE-only=19, Neither=112, Comp-only=63, Both=146
- GCF_024266705.1: MoE-only=41, Neither=218, Comp-only=95, Both=139
- GCF_024498295.1: MoE-only=4, Neither=49, Comp-only=24, Both=36
- GCF_026650945.1: MoE-only=36, Neither=131, Comp-only=79, Both=172
- GCF_027557445.1: MoE-only=7, Neither=72, Comp-only=33, Both=44
- GCF_029625215.1: MoE-only=15, Neither=101, Comp-only=49, Both=70
- GCF_029981845.1: MoE-only=5, Neither=68, Comp-only=22, Both=28
- GCF_029982035.1: MoE-only=13, Neither=101, Comp-only=28, Both=36
- GCF_030295955.1: MoE-only=9, Neither=90, Comp-only=42, Both=61
- GCF_032926325.1: MoE-only=11, Neither=50, Comp-only=49, Both=72
- GCF_033798665.1: MoE-only=19, Neither=89, Comp-only=54, Both=107
- GCF_035917475.1: MoE-only=51, Neither=230, Comp-only=147, Both=412
- GCF_036894225.1: MoE-only=58, Neither=166, Comp-only=115, Both=144
- GCF_039880525.1: MoE-only=8, Neither=44, Comp-only=30, Both=60
- GCF_039954625.1: MoE-only=12, Neither=66, Comp-only=26, Both=70
- GCF_040833995.1: MoE-only=28, Neither=219, Comp-only=48, Both=80
- GCF_047456285.1: MoE-only=28, Neither=135, Comp-only=57, Both=88
- GCF_048595715.1: MoE-only=10, Neither=99, Comp-only=39, Both=55
- GCF_050500235.1: MoE-only=20, Neither=154, Comp-only=57, Both=65
- GCF_051307055.1: MoE-only=27, Neither=148, Comp-only=81, Both=78
- GCF_051903075.1: MoE-only=32, Neither=282, Comp-only=101, Both=334
- GCF_900105025.1: MoE-only=15, Neither=57, Comp-only=41, Both=45
- GCF_900289045.1: MoE-only=9, Neither=103, Comp-only=55, Both=81

## Q1 routing entropy (MoE-only vs Neither)

- status=ok contrast=moe_only - neither genome_mean_delta=0.00524821152330651 CI=[0.003332042989777582, 0.007164380056835439] excludes_0=True genomes=74 delta_pos_genomes=54 delta_neg_genomes=20
- pooled means: pos=1.674952817242896 (n=1545) neg=1.6702417772265192 (n=9002)

## Q1 routing entropy (MoE-only vs Comp-only) — secondary / footnote only

- status=ok contrast=moe_only - comp_only genome_mean_delta=-0.0020455729804108322 CI=[-0.004019245787138417, -7.190017368324721e-05] excludes_0=True genomes=74 delta_pos_genomes=34 delta_neg_genomes=40
- pooled means: pos=1.674952817242894 (n=1545) neg=1.6763222717527086 (n=4081)

## Q2 multidomain (MoE-only vs Neither)

- status=ok contrast=moe_only - neither genome_mean_delta=0.0 CI=[0.0, 0.0] excludes_0=False genomes=74

## Q2 broad_label (MoE-only vs Neither)

- status=ok contrast=moe_only vs neither
- `biosynthetic-gene-cluster-associated`: n_pos=0 n_neg=15 pos_fraction=0.0 genome_mean_pos_fraction=0.0 interpretable=False
- `cell-envelope-related`: n_pos=8 n_neg=1248 pos_fraction=0.006369426751592357 genome_mean_pos_fraction=0.005419001453079009 interpretable=True
- `central-metabolism-enzyme-like`: n_pos=1208 n_neg=505 pos_fraction=0.705195563339171 genome_mean_pos_fraction=0.6802030481605555 interpretable=True
- `cofactor-vitamin-metabolite-biosynthesis-related`: n_pos=0 n_neg=133 pos_fraction=0.0 genome_mean_pos_fraction=0.0 interpretable=True
- `defense-system-associated`: n_pos=11 n_neg=1129 pos_fraction=0.009649122807017544 genome_mean_pos_fraction=0.014788994607837364 interpretable=True
- `dna-replication-repair-recombination-related`: n_pos=10 n_neg=703 pos_fraction=0.014025245441795231 genome_mean_pos_fraction=0.010940922705628587 interpretable=True
- `energy-metabolism-related`: n_pos=9 n_neg=627 pos_fraction=0.014150943396226415 genome_mean_pos_fraction=0.013285912053517687 interpretable=True
- `membrane-protein-like`: n_pos=0 n_neg=89 pos_fraction=0.0 genome_mean_pos_fraction=0.0 interpretable=True
- `phage-mobile-element-related`: n_pos=38 n_neg=1076 pos_fraction=0.03411131059245961 genome_mean_pos_fraction=0.03625318563006669 interpretable=True
- `protein-folding-chaperone-like`: n_pos=0 n_neg=282 pos_fraction=0.0 genome_mean_pos_fraction=0.0 interpretable=True
- `ribosomal-protein-like`: n_pos=15 n_neg=78 pos_fraction=0.16129032258064516 genome_mean_pos_fraction=0.17767857142857144 interpretable=True
- `rna-metabolism-related`: n_pos=0 n_neg=182 pos_fraction=0.0 genome_mean_pos_fraction=0.0 interpretable=True
- `secretion-system-related`: n_pos=3 n_neg=797 pos_fraction=0.00375 genome_mean_pos_fraction=0.0022299953605352477 interpretable=True
- `signal-transduction-like`: n_pos=3 n_neg=389 pos_fraction=0.007653061224489796 genome_mean_pos_fraction=0.0020716619981325864 interpretable=True
- `stress-response-related`: n_pos=0 n_neg=120 pos_fraction=0.0 genome_mean_pos_fraction=0.0 interpretable=True
- `transcription-related`: n_pos=103 n_neg=1011 pos_fraction=0.09245960502692999 genome_mean_pos_fraction=0.0779496307397497 interpretable=True
- `translation-related`: n_pos=0 n_neg=80 pos_fraction=0.0 genome_mean_pos_fraction=0.0 interpretable=True
- `transporter-like`: n_pos=137 n_neg=538 pos_fraction=0.20296296296296296 genome_mean_pos_fraction=0.21954209490532803 interpretable=True

## Q3 aa_length (MoE-only vs Neither) — provisional length niche

- status=ok contrast=moe_only - neither genome_mean_delta=35.34415851854235 CI=[14.86582427023507, 55.822492766849635] excludes_0=True genomes=74 delta_pos_genomes=47 delta_neg_genomes=27
- pooled means: pos=376.6466019417476 (n=1545) neg=288.1676294156854 (n=9002)

## Q3 gc_content (MoE-only vs Neither)

- status=ok contrast=moe_only - neither genome_mean_delta=0.0014234389555522805 CI=[-0.00169230156403601, 0.004539179475140571] excludes_0=False genomes=74 delta_pos_genomes=38 delta_neg_genomes=36
- pooled means: pos=0.5274568168284789 (n=1545) neg=0.5108115342146207 (n=9002)

## Q4 gap_phenotype (MoE-only vs Neither)

- status=ok contrast=moe_only vs neither
- `low_bitscore`: n_pos=13 n_neg=84 pos_fraction=0.13402061855670103 genome_mean_pos_fraction=0.1159504452187379 interpretable=True
- `low_qcov`: n_pos=266 n_neg=783 pos_fraction=0.25357483317445184 genome_mean_pos_fraction=0.1742460330776028 interpretable=True
- `no_raw_alignment`: n_pos=229 n_neg=1917 pos_fraction=0.10671015843429636 genome_mean_pos_fraction=0.1045801641458906 interpretable=True
- `postmask_shortfall`: n_pos=1037 n_neg=6218 pos_fraction=0.14293590627153688 genome_mean_pos_fraction=0.1419329462051464 interpretable=True

## Q4 phenotype join provenance

- n_gap_genes: 21420
- n_joined_from_diamond: 21420
- derivation: locked priority: no_raw_alignment > postmask_shortfall > low_bitscore > low_qcov > abstain > unknown_fail_closed
- phenotype_counts: {'postmask_shortfall': 15554, 'no_raw_alignment': 3469, 'low_qcov': 2230, 'low_bitscore': 167}

## Hypotheses / stop

≤3 hypotheses meet preregistered replication rules on the primary rescue contrast (MoE-only vs Neither). Secondary entropy vs Comp-only is recorded as a footnote only.
- **H_length_rescue** [moe_only_vs_neither]: Among DIAMOND-gap genes where composition fails, MoE rescues enrich among longer proteins relative to remaining double-failures; requires sealed niche confirmation.

### Secondary footnotes (not co-equal niches)

- footnote_entropy_vs_comp_only: Secondary only: MoE-only vs Comp-only routing entropy (genome_mean_delta=-0.00204557, CI=[-0.004019245787138417, -7.190017368324721e-05]). Not a primary niche; does not open Workstream B.

**Pursue entropy-weighted representation arm:** False

