# Phase 0 external-tool audit

**Aligned to:** Final Phase 0 Plan §28 immediate action #9.
**Scope:** Which of the tools referenced in `schemas/traditional_tool_results.md`, `schemas/identity_clusters.md`, and `schemas/feature_manifest.md` are actually installed / runnable in the environments we work in.

Machine-readable output: `phase0/data/tools_audit_dori.json` (and analogous file per host once LRC audit is run).
Audit script: `phase0/p0a/audit_tools.sh` (portable; re-run with `bash phase0/p0a/audit_tools.sh --json` on any host).

## Cluster topology

Two environments are in play:

| Cluster | Login node(s) | Filesystem | Role |
|---------|---------------|------------|------|
| **Dori (JGI)** | `ln005.jgi` (current) | `/clusterfs/jgi/groups/gentech/homes/awang5/` | Git repo, schema editing, stdlib scripts, low-compute work. |
| **LRC (Lawrencium)** | `lrc-login`, `ln00*.lr` | `/global/scratch/users/junhohong2028/` | GPU jobs, containerised heavy tools, MoE feature extraction. Junho's shared workspace lives here. |

`/global/scratch/*` is **not mounted on Dori** — the eggNOG-mapper container, NeMo container, and downloaded databases (~30 GB eggNOG DB, Pfam, etc.) are only reachable from LRC.

## Findings — Dori `ln005.jgi` (audited 2026-07-02)

### Binaries in scope

| Tool | Status on Dori | Location / note |
|------|----------------|-----------------|
| **DIAMOND 2.1.11** | OK | `~/bin/diamond` (personal install) |
| **MMseqs2 18.8cc5c** | OK | `/clusterfs/jgi/groups/gentech/homes/klabutti/bin/mmseqs` (K. Labutti's install; symlink into own bin recommended) |
| **HMMER (hmmscan / hmmsearch / hmmpress)** | MISSING | Not in `$PATH`, not in any personal bin, no lmod module. Prior submit script referenced `module load hmmer` but no such module is exposed on `ln005.jgi`. Options: build from source (5 min, ~50 MB), install via `pyhmmer` Python wheel, or use LRC install if present there. |
| **eggNOG-mapper (`emapper.py`)** | MISSING (Dori); container on LRC | `submit/eggnog_annotate.sh` references `/global/scratch/users/junhohong2028/genomeocean_moe/eggnog_mapper.sif` + `eggnog_data/` on LRC only. |
| **InterProScan** | MISSING | Not installed anywhere reachable; ~50 GB data pack; heavy. Deferred unless needed. |
| **Foldseek** | MISSING | Optional in Phase 0 (structure-based); deferred. |
| **BLAST+ / prodigal / esl-sfetch** | MISSING | Optional. |

### Python scientific stack

| Interpreter | numpy | pandas | scipy | biopython | pyhmmer | yaml |
|-------------|-------|--------|-------|-----------|---------|------|
| `python3` (3.6.8, system) | 1.14 | — | — | — | — | 3.12 |
| `/usr/bin/python3.11` | — | — | — | — | — | — |
| `module load python/3.11.0-2iadih5` | (not tested here) | | | | | |

**Bottom line:** Dori login has zero pandas/biopython/scipy. Any script needing those must:
- run on a compute node with a conda env loaded, **or**
- run on LRC where Junho's env presumably has them, **or**
- ship its own venv in `~/.venvs/phase0/` (bootstrapped via `pip install --user`).

## Actions needed

Ordered by urgency for the next few pipeline scripts:

1. **Symlink `mmseqs`** into `~/bin` so it's callable without the full path:
   ```bash
   ln -s /clusterfs/jgi/groups/gentech/homes/klabutti/bin/mmseqs ~/bin/mmseqs
   ```
   Or add `klabutti/bin` to `$PATH` in `.bashrc`. Blocks `04_identity_clusters.py`.

2. **Provide HMMER**. Cheapest path is a personal build (unblocks `02_traditional_labels.py` Pfam scanning):
   ```bash
   # ~5-min build, no root needed
   mkdir -p ~/src && cd ~/src
   wget http://eddylab.org/software/hmmer/hmmer.tar.gz
   tar xf hmmer.tar.gz && cd hmmer-3.4
   ./configure --prefix="$HOME/hmmer-3.4" && make -j8 && make install
   ln -s "$HOME/hmmer-3.4/bin/"* ~/bin/
   ```
   Alternative: `pip install --user pyhmmer` (Python wheel, works but slightly different API).

3. **Verify LRC availability**. Log into an LRC login node (e.g. `ssh lrc-login`) and run:
   ```bash
   cd /path/to/genomeocean-moe-j
   bash phase0/p0a/audit_tools.sh --json > phase0/data/tools_audit_lrc.json
   bash phase0/p0a/audit_tools.sh   # human-readable
   ```
   Then commit `tools_audit_lrc.json`. That tells us definitively what the compute side has.

4. **Bootstrap a scientific-Python env** for downstream scripts (needed for `02` onwards):
   ```bash
   /usr/bin/python3.11 -m venv ~/.venvs/phase0
   source ~/.venvs/phase0/bin/activate
   pip install numpy pandas scipy scikit-learn biopython pyhmmer pyarrow h5py pyyaml matplotlib
   ```
   Or use conda if preferred. Record whichever choice in `phase0/data/tools_audit.md`.

5. **Pfam-A HMM database** (needed for the Pfam scan step). ~1.5 GB. Download once, `hmmpress` once:
   ```bash
   mkdir -p phase0/data/pfam && cd phase0/data/pfam
   wget https://ftp.ebi.ac.uk/pub/databases/Pfam/current_release/Pfam-A.hmm.gz
   gunzip Pfam-A.hmm.gz
   hmmpress Pfam-A.hmm
   ```

6. **InterProScan** — decide whether Phase 0 requires it (Plan §13 lists it under "baseline coverage" but P0-A can be scoped down). Deferring by default.

7. **Foldseek** — Phase 0 optional per Final Plan §12; defer unless a P0-C stretch goal picks it up.

## What we can build right now (no further tools needed)

- `04_identity_clusters.py` — MMseqs2 easy-cluster at 90/70/50%.
- DIAMOND baseline (already used in `phase0/diamond/hits_*.tsv` scratch).
- `05_splits.py` — pure Python, needs only cluster IDs from step 4.
- `06_atlas_build.py` — needs splits + labels; can be built now with placeholder labels for P0-A.

## What's blocked

- `02_traditional_labels.py` Pfam/TIGRFAM columns → needs HMMER (action #2).
- `02_traditional_labels.py` eggNOG columns → needs container access on LRC.
- Full `07_features_moe.py` → needs LRC access + NeMo container.
