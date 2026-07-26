# Personal GitHub repo — LeAnn durable code handoff

**Anthony GitHub user:** `awang5-debug`  
**Org upstream (no fork allowed):** `jgi-genomeocean/genomeocean-moe-j`  
**Internship branch:** `retrieval-based-pipeline-awang`  
**Personal durable repo:** https://github.com/awang5-debug/genomeocean-moe-annotate  

Org **forking is disabled**, so this is a **new empty repo** under your account + push of the internship branch (not a GitHub “Fork” button).

Large data stay on Drive (`leann_handover_20260726_130455`). GitHub is **code + docs + small seals only**.

---

## One-time setup (Anthony)

### 1. Create empty personal repo (browser)

1. Open https://github.com/new  
2. Owner: **`awang5-debug`**  
3. Repository name: **`genomeocean-moe-annotate`**  
4. Public  
5. **Do not** check “Add a README” / .gitignore / license (must be empty)  
6. Create repository  

### 2. Push internship branch from Dori

```bash
cd /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j
git checkout retrieval-based-pipeline-awang
git pull --ff-only origin retrieval-based-pipeline-awang

git remote remove mine 2>/dev/null || true
git remote add mine https://github.com/awang5-debug/genomeocean-moe-annotate.git

# PAT with repo scope when prompted
git push -u mine retrieval-based-pipeline-awang
```

Or:

```bash
bash submit/p0a/push_personal_fork.sh
```

Also push to org if you still have access:

```bash
git push origin retrieval-based-pipeline-awang
```

### 3. Repo settings

On https://github.com/awang5-debug/genomeocean-moe-annotate/settings :

1. **General → Default branch** → `retrieval-based-pipeline-awang` → Update  
2. **Collaborators** → invite **LeAnn’s GitHub username** → **Write**  
3. Optional description: `MoE retrieval annotator handoff (internship). Data on Drive, not in git.`

### 4. Keep org `origin`

Leave `origin` = org repo for history. Use `mine` for the durable personal copy.

---

## Email LeAnn

See [`LEANN_EMAIL_DRAFT.md`](LEANN_EMAIL_DRAFT.md).

Clone one-liner:

```bash
git clone -b retrieval-based-pipeline-awang https://github.com/awang5-debug/genomeocean-moe-annotate.git
cd genomeocean-moe-annotate
```

---

## Verify

- [ ] https://github.com/awang5-debug/genomeocean-moe-annotate opens  
- [ ] Branch `retrieval-based-pipeline-awang` has latest commits  
- [ ] Default branch set  
- [ ] LeAnn invited / accepted  
- [ ] Drive stamp still shared  
