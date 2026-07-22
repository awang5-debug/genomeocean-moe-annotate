# MoE concordant rescue complementarity dossier (non-product)

**status:** `powered`  
**power_floors_met:** `True`  
**niche_hypotheses_passed:** `False`  
**product_pass_authorized:** `False`  
**pursue_entropy_weighted_arm:** `False`

## Claim scope

Complementarity where DIAMOND and composition fail, under multi-def concordance. MoE is not the default gap filler; this dossier never authorizes product Pass.

## Concordant sets

- R_concordant (broad ∩ hit MoE-only): `208`  
- R_triple (+ precision@10): `102`  
- R_broad_only (metric-fragile): `1337`  
- Neither(broad): `9002`  
- Neither(hit): `3279`  
- Neither_concordant (broad ∩ hit): `3279`  
- Jaccard broad vs hit: `0.07538963392533526`  
- broad_conditional: `True`  
- N note: `|A∩B|≈J(|A|+|B|)/(1+J)≈208 from sealed counts; not Jaccard×|MoE-only_broad|`

## Help / harm

### Absolute (broad MoE-only vs Comp-only)

- MoE-only: `1545`  
- Comp-only: `4081`  
- Neither: `9002`

### Concordant help vs Comp-only harm (A3)

- n(R_concordant): `208`  
- n(Comp-only broad): `4081`  
- harm:help ratio: `19.620192307692307`

## D2 oracle ceiling

- oracle_lift_vs_bc3: `0.07212885154061624`  
- always_bc3_rate: `0.507609710550887`  
- always_moe_rate: `0.3892156862745098`

## Niches — primary (R_concordant vs Neither broad)

- `q1_routing_entropy`: delta=`-0.0046401663611003495` CI=[`-0.011475577176312944`, `0.002195244454112244`] status=`ok` genomes=`65`
- `q3_aa_length`: delta=`-21.14421197300824` CI=[`-53.0898051724147`, `10.801381226398224`] status=`ok` genomes=`65`
- `q3_gc_content`: delta=`0.004567754649276457` CI=[`-0.0023687441258442594`, `0.011504253424397173`] status=`ok` genomes=`65`
- `q2_multidomain`: delta=`0.0` CI=[`0.0`, `0.0`] status=`incomplete` genomes=`65` reason=`phase2_multidomain_labels_missing_or_empty`

- q5 genomes with both strata: `65`

### Q4 phenotype (primary)

- `low_bitscore`: n=87 pos_frac=0.034482758620689655 interpretable=True
- `low_qcov`: n=820 pos_frac=0.045121951219512194 interpretable=True
- `no_raw_alignment`: n=1959 pos_frac=0.021439509954058193 interpretable=True
- `postmask_shortfall`: n=6344 pos_frac=0.01986128625472888 interpretable=True

### Entropy tertiles (all levels; descriptive)

- high: n=3069 rescue_rate=0.022808732486151843 interpretable=True
- low: n=3071 rescue_rate=0.019211983067404754 interpretable=True
- mid: n=3070 rescue_rate=0.025732899022801303 interpretable=True
- unknown: n=0 rescue_rate=None interpretable=False

## Niches — secondary (R_concordant vs Neither_concordant)

contrast: `R_concordant vs Neither_concordant`  
control_fragile_fields: `[]`

- `q1_routing_entropy`: delta=`-0.003717016074556152` status=`ok` ci_excludes_0=`False`
- `q3_aa_length`: delta=`3.1134185499962044` status=`ok` ci_excludes_0=`False`
- `q3_gc_content`: delta=`0.004133288027023855` status=`ok` ci_excludes_0=`False`
- `q2_multidomain`: delta=`0.0` status=`incomplete` ci_excludes_0=`False`

## Decision

- decision: `no_locked_covariate_niche`  
- hypotheses: `[]`  
- control_fragile: `None`

## Forbidden

`moe_product_pass`, `DIAMOND_MoE_BC3`, `length_D1`, `entropy_gpu`, `panel_expansion`, `low_entropy_only_filter`, `single_metric_niche_pass`

