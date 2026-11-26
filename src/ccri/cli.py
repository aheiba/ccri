"""Run stages separately to freeze outputs and permit real human annotation."""
from __future__ import annotations

import argparse
from pathlib import Path

import json

from .dataset import build
from .experiment import collect, evaluate, report, simulate_labels


def main() -> None:
    parser = argparse.ArgumentParser(description="CCRI experimental pipeline")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Project directory containing data/ and config/")
    sub = parser.add_subparsers(dest="stage", required=True)
    sub.add_parser("prepare", help="Create synthetic dataset (already shipped)")
    civic_cmd = sub.add_parser("corpus-civic", help="Fetch the pinned CivicActions Guidebook into a dataset directory")
    civic_cmd.add_argument("--repo", default="https://github.com/CivicActions/guidebook")
    civic_cmd.add_argument("--commit", required=True, help="Pinned guidebook commit")
    civic_cmd.add_argument("--dirs", nargs="+", required=True, help="Guidebook directories to include")
    civic_cmd.add_argument("--dataset-dir", default="data-civic")
    for stage in ("demo", "collect"):
        p = sub.add_parser(stage)
        p.add_argument("--config", type=Path, default=Path("config/demo.json"))
        p.add_argument("--output", type=Path, required=True)
        if stage == "collect":
            p.add_argument("--question-limit", type=int, default=None,
                           help="Override question_limit (minimum 8) for a smoke test")
            p.add_argument("--runs", type=int, default=None,
                           help="Override the number of repeated runs (minimum 2)")
            p.add_argument("--allow-unreviewed-paraphrases", action="store_true",
                           help="Bypass the two-reviewer paraphrase gate. Recorded in the manifest; "
                                "a run made this way cannot be reported as a result")
            p.add_argument("--resume", action="store_true",
                           help="Continue an interrupted collection in the same output directory")
            p.add_argument("--concurrency", type=int, default=None,
                           help="Parallel provider calls (default: concurrency in the config, else 1)")
    for stage in ("evaluate", "simulate", "analyze"):
        p = sub.add_parser(stage)
        p.add_argument("--run", type=Path, required=True)
        if stage == "evaluate":
            p.add_argument("--concurrency", type=int, default=None,
                           help="Parallel judge calls (default: concurrency in the frozen config, else 1)")
        if stage == "analyze":
            p.add_argument("--ratings", type=Path, required=True)
            p.add_argument("--output", type=Path, required=True)
    freeze_cmd = sub.add_parser("freeze", help="Fit and freeze a deployable CCRI artifact")
    freeze_cmd.add_argument("--run", type=Path, required=True)
    freeze_cmd.add_argument("--mode", choices=("quality", "full"), default="quality")
    freeze_cmd.add_argument("--alpha", type=float, default=0.10, help="Conformal error rate")
    freeze_cmd.add_argument("--output", type=Path, required=True)

    score_cmd = sub.add_parser("score", help="Score a run with a frozen artifact")
    score_cmd.add_argument("--run", type=Path, required=True)
    score_cmd.add_argument("--artifact", type=Path, required=True)
    score_cmd.add_argument("--output", type=Path, required=True)

    drift_cmd = sub.add_parser("drift", help="Compare two batches against a frozen artifact")
    drift_cmd.add_argument("--reference", type=Path, required=True)
    drift_cmd.add_argument("--current", type=Path, required=True)
    drift_cmd.add_argument("--artifact", type=Path, required=True)
    drift_cmd.add_argument("--output", type=Path, required=True)

    args = parser.parse_args()
    root = args.root.resolve()
    if args.stage == "prepare":
        build(root)
        print("Created 30 synthetic documents, 60 questions and paraphrase review template.")
    elif args.stage == "corpus-civic":
        from . import civic
        import sys
        result = civic.build_dataset(root, args.dataset_dir, args.repo, args.commit, args.dirs,
                                     warn=lambda message: print(f"warning: {message}", file=sys.stderr))
        print(json.dumps(result, indent=2))
    elif args.stage in ("demo", "collect"):
        if args.stage == "demo":
            from .io import read_json
            if read_json(args.config)["rating_source"] != "simulated":
                parser.error("demo requires simulated rating_source; use collect for human studies")
            collect(root, args.config, args.output)
        else:
            collect(root, args.config, args.output,
                    question_limit=args.question_limit, runs=args.runs,
                    allow_unreviewed=args.allow_unreviewed_paraphrases, resume=args.resume,
                    concurrency=args.concurrency)
        if args.stage == "demo":
            evaluate(args.output)
            labels = simulate_labels(args.output)
            result = report(args.output, labels, args.output / "analysis")
            print("SIMULATED demonstration complete:", result)
        else:
            print("Collection complete. Forms exported; run evaluate next.")
    elif args.stage == "evaluate":
        evaluate(args.run, concurrency=args.concurrency)
        print("Quality and pairwise consistency evaluation complete.")
    elif args.stage == "simulate":
        print(simulate_labels(args.run))
    elif args.stage == "analyze":
        print(report(args.run, args.ratings, args.output))
    elif args.stage == "freeze":
        from . import serving
        rows = serving.load_run_rows(args.run)
        artifact = serving.freeze(rows, mode=args.mode, alpha=args.alpha)
        serving.save(artifact, args.output)
        held_out = serving.evaluate_artifact(artifact, rows, partition="test")
        print(json.dumps({"mode": args.mode, "artifact": str(args.output),
                          "fingerprint": artifact["fingerprint"],
                          "q_conformal": artifact["q_conformal"],
                          "held_out": held_out}, indent=2))
    elif args.stage == "score":
        from . import serving
        artifact = serving.load(args.artifact)
        rows = serving.load_run_rows(args.run)
        scored = []
        for row in rows:
            result = serving.predict(artifact, row)
            scored.append({"response_id": row["response_id"],
                           "question_id": row["question_id"],
                           "split": row["split"],
                           "acceptable": row["acceptable"],
                           **result})
        args.output.parent.mkdir(parents=True, exist_ok=True)
        import csv
        with args.output.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(scored[0]))
            writer.writeheader()
            writer.writerows(scored)
        print(f"Scored {len(scored)} responses -> {args.output}")
    elif args.stage == "drift":
        from . import drift, serving
        artifact = serving.load(args.artifact)
        reference_rows = serving.load_run_rows(args.reference)
        current_rows = serving.load_run_rows(args.current)
        report_data = drift.compare(
            reference_rows, current_rows, artifact["features"],
            reference_scores=[serving.predict(artifact, r)["p_accept"] for r in reference_rows],
            current_scores=[serving.predict(artifact, r)["p_accept"] for r in current_rows],
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report_data, indent=2), encoding="utf-8")
        print(json.dumps({"verdict": report_data["verdict"],
                          "worst": report_data.get("worst"),
                          "score_drift": report_data.get("score_drift")}, indent=2))


if __name__ == "__main__":
    main()
