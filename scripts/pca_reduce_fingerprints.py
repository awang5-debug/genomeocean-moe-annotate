#!/usr/bin/env python3
"""PCA-reduce dense embedding fingerprints to a target dimension.

Loads .npz with key `fingerprints` (N, D), fits sklearn PCA(n_components=K)
with whitening off, saves new .npz with key `fingerprints` (N, K) at the
output path. Also writes a small JSON sidecar with explained-variance and
the source path so the result is auditable.
"""

import argparse
import json
import os
import sys

import numpy as np
from sklearn.decomposition import PCA


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="input .npz with key 'fingerprints'")
    ap.add_argument("--output", required=True, help="output .npz path")
    ap.add_argument("--n-components", type=int, default=96)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.output), exist_ok=True)

    data = np.load(args.input)
    if "fingerprints" not in data.files:
        print(f"ERROR: {args.input} has keys {data.files}, expected 'fingerprints'", file=sys.stderr)
        sys.exit(1)
    X = data["fingerprints"].astype(np.float32)
    print(f"loaded {args.input}: shape={X.shape}, dtype={X.dtype}")

    pca = PCA(n_components=args.n_components, random_state=args.seed)
    Z = pca.fit_transform(X).astype(np.float32)
    cum_var = float(pca.explained_variance_ratio_.cumsum()[-1])
    print(f"PCA -> shape={Z.shape}, cumulative explained variance={cum_var:.4f}")

    np.savez(args.output, fingerprints=Z)
    sidecar = args.output.replace(".npz", "_pca.json")
    with open(sidecar, "w") as f:
        json.dump({
            "source": args.input,
            "n_components": args.n_components,
            "input_shape": list(X.shape),
            "output_shape": list(Z.shape),
            "cumulative_explained_variance": cum_var,
            "per_component_var_top10": [float(v) for v in pca.explained_variance_ratio_[:10]],
            "seed": args.seed,
        }, f, indent=2)
    print(f"saved {args.output} and {sidecar}")


if __name__ == "__main__":
    main()
