#!/usr/bin/env python3
"""Strict leave-one-genome residual probe for Phase 1C Claim G2.

For every held-out genome, F2/F5 standardization and PCA-20 are fit only on
training genomes. Balanced multinomial logistic regression compares BC3_aa,
fold-specific F7_pca20, and concat(BC3_aa || F7_pca20). Broad labels are the
only confirmatory endpoint. Requires scikit-learn; no scientific fallback.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import os
import sys
import time
import warnings
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.paired_stats import bootstrap_delta  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("probe_beyond_bc3")
METHODS = ("BC3_aa", "F7_pca20_foldfit", "concat_BC3_F7_pca20_foldfit")


def fold_f7_pca20(
    f2: np.ndarray,
    f5: np.ndarray,
    train_mask: np.ndarray,
    test_mask: np.ndarray,
    n_components: int = 20,
    *,
    solver: str = "randomized",
    random_state: int = 7,
) -> tuple[np.ndarray, np.ndarray]:
    """Fit F2/F5 scaling and PCA on train rows, transform train/test."""
    blocks = []
    tests = []
    for mat in (f2, f5):
        tr = mat[train_mask].astype(np.float64)
        te = mat[test_mask].astype(np.float64)
        mean = tr.mean(axis=0)
        std = tr.std(axis=0)
        std = np.where(std < 1e-8, 1.0, std)
        blocks.append((tr - mean) / std)
        tests.append((te - mean) / std)
    x_train = np.concatenate(blocks, axis=1)
    x_test = np.concatenate(tests, axis=1)
    if solver == "exact":
        # Smoke-test path only; the scientific G2 run locks randomized sklearn PCA.
        pca_mean = x_train.mean(axis=0)
        centered = x_train - pca_mean
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        components = vt[:min(n_components, vt.shape[0])]
        return (
            ((x_train - pca_mean) @ components.T).astype(np.float32),
            ((x_test - pca_mean) @ components.T).astype(np.float32),
        )
    if solver != "randomized":
        raise ValueError(f"unknown PCA solver {solver!r}")
    try:
        from sklearn.decomposition import PCA
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("randomized G2 PCA requires scikit-learn") from exc
    pca = PCA(
        n_components=n_components,
        svd_solver="randomized",
        random_state=random_state,
        iterated_power=4,
        n_oversamples=10,
    )
    return (
        pca.fit_transform(x_train).astype(np.float32),
        pca.transform(x_test).astype(np.float32),
    )


def _requirements():
    try:
        import sklearn
        from sklearn.linear_model import LogisticRegression
        from sklearn.exceptions import ConvergenceWarning
        from sklearn.metrics import (
            accuracy_score,
            balanced_accuracy_score,
            confusion_matrix,
            f1_score,
            matthews_corrcoef,
            precision_recall_fscore_support,
        )
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "G2 requires a working scikit-learn; fallback backends are prohibited"
        ) from exc
    return {
        "version": sklearn.__version__,
        "LogisticRegression": LogisticRegression,
        "ConvergenceWarning": ConvergenceWarning,
        "accuracy_score": accuracy_score,
        "balanced_accuracy_score": balanced_accuracy_score,
        "confusion_matrix": confusion_matrix,
        "f1_score": f1_score,
        "matthews_corrcoef": matthews_corrcoef,
        "precision_recall_fscore_support": precision_recall_fscore_support,
        "make_pipeline": make_pipeline,
        "StandardScaler": StandardScaler,
    }


def _classifier(sk):
    kwargs = dict(
        class_weight="balanced",
        solver="lbfgs",
        max_iter=1000,
        C=1.0,
        random_state=7,
    )
    try:
        model = sk["LogisticRegression"](multi_class="multinomial", **kwargs)
    except TypeError:
        model = sk["LogisticRegression"](**kwargs)
    return sk["make_pipeline"](sk["StandardScaler"](), model)


def _fit_predict_with_convergence(sk, x_train, y_train, x_test):
    clf = _classifier(sk)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", sk["ConvergenceWarning"])
        clf.fit(x_train, y_train)
    convergence_warnings = [
        str(w.message) for w in caught
        if issubclass(w.category, sk["ConvergenceWarning"])
    ]
    model = clf.steps[-1][1]
    n_iter = [int(x) for x in np.asarray(model.n_iter_).ravel()]
    converged = not convergence_warnings and all(x < model.max_iter for x in n_iter)
    return clf.predict(x_test), {
        "converged": converged,
        "n_iter": n_iter,
        "max_iter": int(model.max_iter),
        "warnings": convergence_warnings,
    }


def _metric_block(sk, truth, pred, classes) -> dict:
    precision, recall, f1, support = sk["precision_recall_fscore_support"](
        truth, pred, labels=classes, zero_division=0,
    )
    return {
        "macro_f1": float(sk["f1_score"](
            truth, pred, labels=classes, average="macro", zero_division=0,
        )),
        "accuracy": float(sk["accuracy_score"](truth, pred)),
        "balanced_accuracy": float(sk["balanced_accuracy_score"](truth, pred)),
        "mcc": float(sk["matthews_corrcoef"](truth, pred)),
        "per_class": {
            str(c): {
                "precision": float(precision[i]),
                "recall": float(recall[i]),
                "f1": float(f1[i]),
                "support": int(support[i]),
            }
            for i, c in enumerate(classes)
        },
        "confusion_matrix": sk["confusion_matrix"](
            truth, pred, labels=classes,
        ).astype(int).tolist(),
    }


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2) + "\n")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--min-folds", type=int, default=18)
    p.add_argument("--output", type=Path, default=Path("phase0/reports/probe_beyond_bc3.md"))
    p.add_argument("--predictions-output", type=Path, default=None)
    p.add_argument("--benchmark-fold", default="",
                   help="Run one non-confirmatory timing fold "
                        "('median', 'first', or genome_id).")
    p.add_argument("--benchmark-output", type=Path,
                   default=Path("phase0/reports/probe_beyond_bc3_benchmark.json"))
    p.add_argument("--checkpoint-dir", type=Path, default=None)
    p.add_argument("--resume", action="store_true",
                   help="Reuse only manifest-compatible completed fold checkpoints.")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        sk = _requirements()
    except RuntimeError as exc:
        LOG.error("%s", exc)
        return 2

    rows = list(csv.DictReader(open(args.metadata), delimiter="\t"))
    panel_fingerprint = hashlib.sha256(args.metadata.read_bytes()).hexdigest()
    vectors = np.load(args.vectors)
    bc3 = np.asarray(vectors["aa_composition"], dtype=np.float32)
    f2 = np.load(args.features_dir / "F2.npy")
    f5 = np.load(args.features_dir / "F5.npy")
    if not (len(rows) == len(bc3) == len(f2) == len(f5)):
        LOG.error("row mismatch metadata=%d BC3=%d F2=%d F5=%d",
                  len(rows), len(bc3), len(f2), len(f5))
        return 1
    code_commit = git_head_sha(_HERE.parents[1]) or ""
    input_manifest = {
        "code_commit": code_commit,
        "panel_fingerprint_sha256": panel_fingerprint,
        "f2_sha256": _file_sha256(args.features_dir / "F2.npy"),
        "f5_sha256": _file_sha256(args.features_dir / "F5.npy"),
        "vectors_sha256": _file_sha256(args.vectors),
        "sklearn_version": sk["version"],
        "endpoint": "broad",
        "preprocessing": "fold_fit_F2_F5_standardize_then_PCA20",
        "classifier": "balanced_multinomial_logistic",
    }
    manifest_id = hashlib.sha256(
        json.dumps(input_manifest, sort_keys=True).encode()
    ).hexdigest()

    idx = np.asarray([
        i for i, r in enumerate(rows)
        if r.get("eligible") == "True"
        and r.get("broad_label")
        and r.get("broad_label") not in NON_EVAL_LABELS
        and np.isfinite(bc3[i]).all()
        and np.isfinite(f2[i]).all()
        and np.isfinite(f5[i]).all()
    ], dtype=int)
    if not len(idx):
        LOG.error("no eligible finite broad-labeled rows")
        return 1

    ids = np.asarray([rows[i]["cds_id"] for i in idx])
    genomes = np.asarray([rows[i]["genome_id"] for i in idx])
    y = np.asarray([rows[i]["broad_label"] for i in idx])
    classes = np.asarray(sorted(set(y.tolist())))
    expected_folds = sorted(set(genomes.tolist()))
    if args.benchmark_fold:
        if args.benchmark_fold == "first":
            benchmark_genome = expected_folds[0]
        elif args.benchmark_fold == "median":
            by_size = sorted(
                expected_folds,
                key=lambda genome: (int((genomes == genome).sum()), genome),
            )
            benchmark_genome = by_size[len(by_size) // 2]
        else:
            benchmark_genome = args.benchmark_fold
        if benchmark_genome not in expected_folds:
            LOG.error("benchmark genome %r not in %s", benchmark_genome, expected_folds)
            return 1
        folds_to_run = [benchmark_genome]
    else:
        benchmark_genome = ""
        folds_to_run = expected_folds
    predictions: list[dict[str, str]] = []
    fold_metrics: dict[str, dict[str, dict]] = {}
    skipped: dict[str, str] = {}

    timing: dict[str, dict[str, float]] = {}
    convergence_failures: list[dict[str, str]] = []
    checkpoint_dir = args.checkpoint_dir or args.output.with_name(
        args.output.stem + "_folds"
    )
    if not args.benchmark_fold:
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
    for genome in folds_to_run:
        checkpoint_name = (
            hashlib.sha256(genome.encode()).hexdigest()[:16] + ".json"
        )
        checkpoint_path = checkpoint_dir / checkpoint_name
        if args.resume and not args.benchmark_fold and checkpoint_path.is_file():
            saved = json.loads(checkpoint_path.read_text())
            if (
                saved.get("manifest_id") == manifest_id
                and saved.get("fold_genome") == genome
                and saved.get("complete") is True
                and all(method in saved.get("fold_metrics", {}) for method in METHODS)
            ):
                fold_metrics[genome] = saved["fold_metrics"]
                timing[genome] = saved.get("timing_seconds", {})
                predictions.extend(saved.get("predictions", []))
                LOG.info("resumed completed fold %s from %s", genome, checkpoint_path)
                continue
            LOG.warning("ignoring incompatible fold checkpoint %s", checkpoint_path)
        test = genomes == genome
        train = ~test
        if not test.any():
            skipped[genome] = "no_test_rows"
            continue
        train_classes = set(y[train].tolist())
        if len(train_classes) < 2:
            skipped[genome] = "fewer_than_two_training_classes"
            continue

        started = time.perf_counter()
        try:
            x_f7_train, x_f7_test = fold_f7_pca20(
                f2[idx], f5[idx], train, test, n_components=20,
                solver="randomized", random_state=7,
            )
        except Exception as exc:  # noqa: BLE001
            skipped[genome] = f"pca_error:{type(exc).__name__}:{exc}"
            convergence_failures.append({
                "fold_genome": genome,
                "method": "F7_pca20_foldfit",
                "reason": "pca_error",
            })
            continue
        timing[genome] = {"pca_seconds": time.perf_counter() - started}
        matrices = {
            "BC3_aa": (bc3[idx][train], bc3[idx][test]),
            "F7_pca20_foldfit": (x_f7_train, x_f7_test),
            "concat_BC3_F7_pca20_foldfit": (
                np.concatenate([bc3[idx][train], x_f7_train], axis=1),
                np.concatenate([bc3[idx][test], x_f7_test], axis=1),
            ),
        }
        fold_metrics[genome] = {}
        failure_start = len(convergence_failures)
        for method, (x_train, x_test) in matrices.items():
            fit_started = time.perf_counter()
            try:
                pred, convergence = _fit_predict_with_convergence(
                    sk, x_train, y[train], x_test,
                )
            except Exception as exc:  # noqa: BLE001
                skipped[f"{genome}:{method}"] = f"fit_error:{type(exc).__name__}:{exc}"
                convergence_failures.append({
                    "fold_genome": genome, "method": method, "reason": "fit_error",
                })
                continue
            timing[genome][f"{method}_fit_predict_seconds"] = (
                time.perf_counter() - fit_started
            )
            metrics = _metric_block(sk, y[test], pred, classes)
            metrics["convergence"] = convergence
            fold_metrics[genome][method] = metrics
            if not convergence["converged"]:
                convergence_failures.append({
                    "fold_genome": genome,
                    "method": method,
                    "reason": "convergence_warning_or_max_iter",
                })
            for cid, truth, guess in zip(ids[test], y[test], pred):
                predictions.append({
                    "cds_id": str(cid),
                    "fold_genome": genome,
                    "method": method,
                    "true_label": str(truth),
                    "predicted_label": str(guess),
                    "correct": "1" if truth == guess else "0",
                })
        fold_complete = (
            all(method in fold_metrics[genome] for method in METHODS)
            and len(convergence_failures) == failure_start
        )
        if fold_complete and not args.benchmark_fold:
            fold_predictions = [
                row for row in predictions if row["fold_genome"] == genome
            ]
            _atomic_json(checkpoint_path, {
                "manifest_id": manifest_id,
                "input_manifest": input_manifest,
                "fold_genome": genome,
                "complete": True,
                "fold_metrics": fold_metrics[genome],
                "timing_seconds": timing[genome],
                "predictions": fold_predictions,
                "generated_utc": utc_now(),
            })

    if args.benchmark_fold:
        benchmark_complete = (
            benchmark_genome in fold_metrics
            and all(
                method in fold_metrics[benchmark_genome] for method in METHODS
            )
            and not convergence_failures
        )
        fold_timing = timing.get(benchmark_genome, {})
        one_fold_seconds = float(sum(fold_timing.values()))
        projected_seconds = one_fold_seconds * len(expected_folds) * 1.25
        _atomic_json(args.benchmark_output, {
            "status": "benchmark_only" if benchmark_complete else "benchmark_error",
            "confirmatory": False,
            "fold_genome": benchmark_genome,
            "n_train": int((genomes != benchmark_genome).sum()),
            "n_test": int((genomes == benchmark_genome).sum()),
            "pca": {
                "solver": "randomized",
                "n_components": 20,
                "random_state": 7,
                "iterated_power": 4,
                "n_oversamples": 10,
            },
            "timing_seconds": fold_timing,
            "one_fold_total_seconds": one_fold_seconds,
            "projection_safety_factor": 1.25,
            "projected_full_run_seconds": projected_seconds,
            "projected_full_run_hours": projected_seconds / 3600.0,
            "convergence_failures": convergence_failures,
            "skipped": skipped,
            "panel_fingerprint_sha256": panel_fingerprint,
            "manifest_id": manifest_id,
            "input_manifest": input_manifest,
            "code_commit": code_commit,
            "generated_utc": utc_now(),
        })
        print(f"wrote {args.benchmark_output}")
        return 0 if benchmark_complete else 3

    completed_folds = sorted(
        genome for genome, blocks in fold_metrics.items()
        if all(method in blocks for method in METHODS)
    )
    all_converged = not convergence_failures
    complete = len(completed_folds) == len(expected_folds) and all_converged
    powered = len(completed_folds) >= args.min_folds
    primary_present = all(
        all(method in fold_metrics[g] for method in METHODS)
        for g in completed_folds
    ) and bool(completed_folds)

    method_summary: dict[str, dict] = {}
    for method in METHODS:
        metric_values = {
            metric: [
                fold_metrics[g][method][metric] for g in completed_folds
                if method in fold_metrics[g]
            ]
            for metric in ("macro_f1", "accuracy", "balanced_accuracy", "mcc")
        }
        vals = metric_values["macro_f1"]
        method_summary[method] = {
            "mean_fold_macro_f1": float(np.mean(vals)) if vals else None,
            "std_fold_macro_f1": float(np.std(vals)) if vals else None,
            "fold_macro_f1": vals,
            "mean_fold_accuracy": (
                float(np.mean(metric_values["accuracy"])) if vals else None
            ),
            "mean_fold_balanced_accuracy": (
                float(np.mean(metric_values["balanced_accuracy"])) if vals else None
            ),
            "mean_fold_mcc": (
                float(np.mean(metric_values["mcc"])) if vals else None
            ),
        }

    bc3_f1 = method_summary["BC3_aa"]["fold_macro_f1"]
    cat_f1 = method_summary["concat_BC3_F7_pca20_foldfit"]["fold_macro_f1"]
    if primary_present:
        delta, lo, hi = bootstrap_delta(cat_f1, bc3_f1)
    else:
        delta = lo = hi = float("nan")
    win = bool(complete and powered and np.isfinite(lo) and delta > 0 and lo > 0)
    status = (
        "incomplete" if not complete or not primary_present
        else "underpowered" if not powered
        else "pass" if win
        else "fail"
    )

    pred_path = args.predictions_output or args.output.with_name(
        args.output.stem + "_predictions.tsv"
    )
    pred_path.parent.mkdir(parents=True, exist_ok=True)
    with open(pred_path, "w", newline="") as f:
        fields = ["cds_id", "fold_genome", "method", "true_label",
                  "predicted_label", "correct"]
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(predictions)

    lines = [
        "# Probe beyond BC3 (Phase 1C · RQ-G2)",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        "**Endpoint:** broad macro-F1 only",
        "**CV:** strict leave-one-genome; fold-fit F2/F5 scaling and PCA-20",
        "**PCA:** sklearn randomized, random_state=7, iterated_power=4, n_oversamples=10",
        "**Classifier:** balanced multinomial logistic regression (scikit-learn)",
        "",
        "## Results",
        "",
        "| representation | folds | macro-F1 | accuracy | balanced accuracy | MCC |",
        "|----------------|------:|---------:|---------:|------------------:|----:|",
    ]
    for method in METHODS:
        b = method_summary[method]
        mean = b["mean_fold_macro_f1"]
        std = b["std_fold_macro_f1"]
        mean_text = f"{mean:.4f}" if mean is not None else "—"
        std_text = f"{std:.4f}" if std is not None else "—"
        acc = b["mean_fold_accuracy"]
        bal = b["mean_fold_balanced_accuracy"]
        mcc = b["mean_fold_mcc"]
        lines.append(
            f"| `{method}` | {len(b['fold_macro_f1'])} | "
            f"{mean_text} ± {std_text} | "
            f"{f'{acc:.4f}' if acc is not None else '—'} | "
            f"{f'{bal:.4f}' if bal is not None else '—'} | "
            f"{f'{mcc:.4f}' if mcc is not None else '—'} |"
        )
    lines.extend([
        "",
        "## G2 gate",
        "",
        f"- Expected/completed folds: **{len(expected_folds)}/{len(completed_folds)}**",
        f"- All {len(expected_folds) * len(METHODS)} classifier fits converged: "
        f"**{'YES' if all_converged else 'NO'}**",
        f"- Δ macro-F1 (concat − BC3): **{delta:.4f}**, "
        f"95% CI [{lo:.4f}, {hi:.4f}] (genome-fold bootstrap)",
        f"- Status: **{status}**",
        f"- Per-CDS predictions: `{pred_path}`",
        "",
        "The approximately 20-fold bootstrap has limited resolution.",
        "A Pass supports development of a supervised MoE sidecar; it does not "
        "establish a retrieval sidecar.",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    sidecar = {
        "claim": "G2",
        "endpoint": "broad",
        "backend": "sklearn_balanced_multinomial_logistic",
        "preprocessing": "fold_fit_F2_F5_standardize_then_PCA20",
        "pca": {
            "solver": "sklearn_randomized",
            "n_components": 20,
            "random_state": 7,
            "iterated_power": 4,
            "n_oversamples": 10,
        },
        "expected_folds": expected_folds,
        "completed_folds": completed_folds,
        "skipped_folds": skipped,
        "n_expected_folds": len(expected_folds),
        "n_folds": len(completed_folds),
        "min_folds": args.min_folds,
        "complete": complete,
        "all_converged": all_converged,
        "convergence_failures": convergence_failures,
        "primary_comparison_present": primary_present,
        "powered": powered,
        "status": status,
        "g2_win": win,
        "delta_macro_f1": None if not np.isfinite(delta) else delta,
        "ci_lo": None if not np.isfinite(lo) else lo,
        "ci_hi": None if not np.isfinite(hi) else hi,
        "classes": classes.tolist(),
        "method_summary": method_summary,
        "fold_metrics": fold_metrics,
        "timing_seconds": timing,
        "predictions": str(pred_path),
        "panel_fingerprint_sha256": panel_fingerprint,
        "manifest_id": manifest_id,
        "input_manifest": input_manifest,
        "checkpoint_dir": str(checkpoint_dir),
        "code_commit": code_commit,
        "generated_utc": utc_now(),
    }
    args.output.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n")
    print(f"wrote {args.output}")
    print(f"G2_STATUS={status}")
    return 0 if status not in {"incomplete"} else 3


if __name__ == "__main__":
    raise SystemExit(main())
