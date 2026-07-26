# Conclusion figures (MoE-primary closeout)

Regenerate:

```bash
module load python/3.11.0-2iadih5   # Dori; or any env with matplotlib
python3 team_reviews/build_conclusion_figures.py
```

| File | Content |
|------|---------|
| `fig1_baseline_scoreboard` | DIAMOND / DIAMOND+BC3 precision–coverage (scoreboard, not product) |
| `fig2_gap_always_correct` | MoE vs BC3 vs oracle on formal gaps |
| `fig3_concordant_help_harm` | Concordant help vs Comp-only harm |
| `fig4_workstream_c_ceiling` | BLAST/DIAMOND-ultra vs MoE/BC3 on hard gaps |
| `fig5_moe_improvement_roadmap` | MoE research directions (P0–P2) |

Each figure is written as `.png`, `.pdf`, and `.svg`. Numbers match `team_reviews/artifacts/`.
