# Code review workflow (Cursor CLI on Dori)

## One-time setup

Files in this repo:

- `.cursor/agents/reviewer.md` — read-only scientific reviewer subagent
- `.cursor/rules/scientific-rigor.mdc` — builder standards (always on)
- `.cursor/rules/moe-pipeline-hpc.mdc` — HPC/pipeline hints

Commit and push:

```bash
cd /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j
git add .cursor/
git commit -m "Add reviewer subagent and scientific rigor rules."
git push origin retrieval-based-pipeline-awang
```

## Two-terminal workflow

### Terminal A — builder (implements)

```bash
cd /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j
cursor agent
```

Before push:

```bash
python phase0/tests/test_moe_pipeline_integration.py
```

### Terminal B — reviewer (reviews only)

```bash
cd /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j
cursor agent
```

**After code changes:**

```text
/reviewer Review uncommitted changes. Read only. Check code, design, and reproducibility.
```

**After eval / reports on LRC (paste paths or pull small .md to Dori):**

```text
/reviewer Review results and analysis. Read phase0/reports/f9_hard_reviewer_diagnostics.md and phase0/reports/f1f7_rigorous_summary.md. Judge whether MoE claims are defensible. Read only.
```

**Before team meeting / external share:**

```text
/reviewer Review whether our F7 and F9 conclusions are scientifically defensible. Check code design, metrics, diagnostics, and overclaiming. Read only.
```

**After LRC closeout (reports on scratch):**

```bash
bash submit/p0a/run_phase0_closeout.sh   # LRC login node
# Then sync small .md reports to Dori for git review (not .npy)
```

### Gate

- Fix all **Blocking Issues** in Terminal A.
- Re-run `/reviewer` until recommendation is **Safe to commit** (or **Safe to commit and share** for results).
- Push from Dori; LRC jobs separate.

## Optional built-in reviewers

```text
/review-bugbot
/review-security
```

Use **reviewer** for science, design, results, and process; Bugbot for generic bugs.

## Read-only without subagent

```bash
cursor agent --mode=ask
```

Subagent `readonly: true` is preferred for structured reviews.
