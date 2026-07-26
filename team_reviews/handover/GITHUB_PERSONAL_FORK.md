# Personal GitHub fork — LeAnn durable code handoff

**Anthony GitHub user:** `awang5-debug`  
**Org upstream:** `jgi-genomeocean/genomeocean-moe-j`  
**Internship branch:** `retrieval-based-pipeline-awang`  
**LeAnn GitHub user:** *(ask LeAnn — fill in before inviting)*

Large data stay on Drive (`leann_handover_20260726_130455`). This fork is **code + docs + small seals only**.

---

## One-time setup (Anthony — browser + Dori/LRC with PAT)

### 1. Fork the org repo

1. Open https://github.com/jgi-genomeocean/genomeocean-moe-j  
2. Click **Fork** → own account `awang5-debug`  
3. Keep name `genomeocean-moe-j`  
4. Confirm fork exists: https://github.com/awang5-debug/genomeocean-moe-j  

### 2. Push the internship branch to the fork

On Dori (or LRC), with a GitHub **PAT** (repo scope):

```bash
cd /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j
git checkout retrieval-based-pipeline-awang
git pull --ff-only origin retrieval-based-pipeline-awang

git remote remove mine 2>/dev/null || true
git remote add mine https://github.com/awang5-debug/genomeocean-moe-j.git

# push (PAT prompt / token URL — do not commit the token)
git push -u mine retrieval-based-pipeline-awang
```

Optional PAT one-liner (do not save in shell history if avoidable):

```bash
read -s GITHUB_TOKEN; echo
git push "https://${GITHUB_TOKEN}@github.com/awang5-debug/genomeocean-moe-j.git" HEAD:retrieval-based-pipeline-awang
unset GITHUB_TOKEN
```

### 3. Fork settings

On https://github.com/awang5-debug/genomeocean-moe-j/settings :

1. **General → Default branch** → `retrieval-based-pipeline-awang` → Update  
2. **Collaborators** → Add LeAnn’s GitHub username → **Write**  
3. (Optional) Description: `MoE retrieval annotator internship handoff — use branch retrieval-based-pipeline-awang; data on Drive`

### 4. Keep org `origin`

Leave `origin` = `jgi-genomeocean/genomeocean-moe-j`. Use `mine` for the durable personal copy.

---

## What to email LeAnn

Subject: GenomeOcean MoE retrieval handoff — GitHub fork + Drive pack

```
Hi LeAnn,

Code (durable under my account):
  https://github.com/awang5-debug/genomeocean-moe-j
  default / branch: retrieval-based-pipeline-awang

Clone:
  git clone -b retrieval-based-pipeline-awang https://github.com/awang5-debug/genomeocean-moe-j.git
  cd genomeocean-moe-j

Readable summary (open locally; standalone has embedded figures):
  team_reviews/2026-07-25_moe_handover_summary_for_leann_standalone.html
  or team_reviews/2026-07-25_moe_handover_summary_for_leann.html + conclusion_figures/

Large data (MoE features, CDS, DIAMOND, HMMER):
  Google Drive shared folder (advisor):
  https://drive.google.com/drive/folders/1yBInmcu-n7bYiIIaGNyO5zu35uNXlO2i
  stamp: leann_handover_20260726_130455
  Download the whole stamp folder, untar 00–05 at the repo root.

Please confirm when phase0/features/F*.npy restore cleanly. I will not delete LRC scratch until then.

Please reply with your GitHub username if you have not been added as a collaborator yet.

Thanks,
Anthony
```

---

## Verify checklist

- [ ] Fork URL opens  
- [ ] Branch `retrieval-based-pipeline-awang` on fork shows latest commit  
- [ ] Default branch set  
- [ ] LeAnn invited / accepted  
- [ ] She can clone and open the standalone HTML  
- [ ] Drive stamp visible to her  
