# Gap metric / label sensitivity (Workstream A)

**Generated:** 2026-07-21T22:27:16Z
**Status:** **incomplete**
**Family mode:** family_retrieval
**Strengthen sealed Fail allowed:** False

Supporting sensitivity only. Primary product endpoint remains broad precision–coverage. No MoE Pass from A. Incomplete runs must not strengthen the sealed MoE-gap Fail.

## Incomplete reasons
- `family_mv_k10`
- `unequal_n_evaluable_across_defs`

## Per-definition gates (does MoE beat BC3?)

- **broad_mv_k10**: status=ok n=21420 moe_rate=0.3892156862745098 bc3_rate=0.507609710550887 Δ=-0.12644507786578552 CI=[-0.1361059077166736, -0.11678424801489742] **does_not_beat_bc3** counts={'both': 6792, 'moe_only': 1545, 'comp_only': 4081, 'neither': 9002}
- **hit_at_10**: status=ok n=21420 moe_rate=0.6775443510737629 bc3_rate=0.7805322128851541 Δ=-0.10519920969857345 CI=[-0.1160952754691491, -0.0943031439279978] **does_not_beat_bc3** counts={'both': 13091, 'moe_only': 1422, 'comp_only': 3628, 'neither': 3279}
- **precision_at_10_ge_0.5**: status=ok n=21420 moe_rate=0.2672268907563025 bc3_rate=0.4331932773109244 Δ=-0.17226714207139393 CI=[-0.18217735794916845, -0.1623569261936194] **does_not_beat_bc3** counts={'both': 4321, 'moe_only': 1403, 'comp_only': 4958, 'neither': 10738}
- **family_mv_k10**: status=incomplete n=0 moe_rate=None bc3_rate=None Δ=None CI=[None, None] **False** counts=None

## MoE-only overlap vs broad_mv_k10

- broad_mv_k10_vs_hit_at_10: jaccard=0.07538963392533526 broad_conditional=True
- broad_mv_k10_vs_precision_at_10_ge_0.5: jaccard=0.42003853564547206 broad_conditional=True
- broad_mv_k10_vs_family_mv_k10: jaccard=0.0 broad_conditional=True

