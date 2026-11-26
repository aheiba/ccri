"""Reproducible stage orchestration with immutable runs and source manifests."""
from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import pandas as pd

from . import __version__
from .analysis import analyze, split_questions
from .consistency import PAIR_RUBRIC, evaluate_group
from .dataset import load
from .deepseek import client_for
from .human import export_forms, import_ratings, simulate
from .io import digest, now, read_json, read_jsonl, seed_for, write_csv, write_json, write_jsonl
from .judge import QUALITY_RUBRIC, quality
from .providers import Ollama
from .rag import GENERATOR_SYSTEM, Retriever, generate


def validate_config(config: dict) -> None:
    if not isinstance(config["seed"], int) or not isinstance(config["runs"], int) or config["runs"] < 2:
        raise ValueError("Integer seed and >=2 repeated runs required")
    if config["rating_source"] not in ("simulated", "human"):
        raise ValueError("rating_source must be simulated or human")
    for key in ("generator", "judge"):
        if config[key]["backend"] not in ("mock", "ollama", "deepseek"):
            raise ValueError("Supported backends: mock, ollama, deepseek")
        if not isinstance(config[key]["temperature"], (float, int)) or not 0 <= config[key]["temperature"] <= 2:
            raise ValueError("temperature must be in [0,2]")
        if config[key]["backend"] == "deepseek":
            if not (config[key].get("model") and config[key].get("api_key_env")):
                raise ValueError("DeepSeek backend requires model and api_key_env")
            if not os.environ.get(config[key]["api_key_env"], ""):
                raise ValueError(f"Set {config[key]['api_key_env']} in the environment before collecting")


def collect(root: Path, config_path: Path, output: Path,
            progress: Callable[[str, int, int], None] | None = None, *,
            question_limit: int | None = None, runs: int | None = None,
            allow_unreviewed: bool = False, resume: bool = False,
            concurrency: int = 1) -> None:
    """Freeze config, corpus, questions, prompts, code hashes and question split.

    ``question_limit`` and ``runs`` override the frozen configuration for a
    smoke test and are recorded in the manifest. ``allow_unreviewed`` waives the
    two-reviewer paraphrase gate; a run made that way is a technical check and
    cannot be reported as a result, so the manifest says so. ``resume``
    continues an interrupted collection, skipping the answers already written to
    responses.jsonl, but only while the frozen configuration and question set
    are unchanged.
    """
    config = read_json(config_path)
    configured_limit = config.get("question_limit")
    if runs is not None:
        config["runs"] = int(runs)
    if question_limit is not None:
        config["question_limit"] = int(question_limit)
    validate_config(config)
    if allow_unreviewed:
        config["require_human_paraphrase_checks"] = False
    dataset_dir = config.get("dataset_dir", "data")
    docs, questions = load(root, config["question_limit"], config["require_human_paraphrase_checks"], dataset_dir)
    # A run is a smoke test when it covers part of the question set or waives the
    # paraphrase gate: either way it cannot be reported as a result.
    try:
        total_questions = len(read_json(root / dataset_dir / "questions.json"))
    except (OSError, ValueError):
        total_questions = len(questions)
    smoke = bool(runs is not None or (question_limit is not None and question_limit != configured_limit)
                 or allow_unreviewed or len(questions) < total_questions)
    split = split_questions(questions, config["seed"], config["test_fraction"])

    if output.exists():
        if not resume:
            raise FileExistsError("Run output already exists; choose a new run directory or use --resume")
        if not (output / "manifest.json").exists():
            raise FileNotFoundError(f"{output} has no manifest.json; it is not a run directory")
        manifest = read_json(output / "manifest.json")
        if (manifest.get("config_hash") != digest(config)
                or manifest.get("questions_hash") != digest(questions)):
            raise ValueError("Cannot resume: the frozen configuration or question set differs from this run")
        if manifest.get("status") == "collected":
            raise FileExistsError("This run already completed collection; evaluate it instead")
        rows = read_jsonl(output / "responses.jsonl")
    else:
        output.mkdir(parents=True)
        write_json(output / "config.json", config)
        write_json(output / "documents.json", docs)
        write_json(output / "questions.json", questions)
        write_json(output / "split.json", split)
        shutil.copy2(root / dataset_dir / "paraphrase_review.csv", output / "paraphrase_review.csv")
        prompts = {"generation": GENERATOR_SYSTEM, "quality": QUALITY_RUBRIC, "consistency": PAIR_RUBRIC}
        write_json(output / "prompts.json", prompts)
        source_files = {str(p.relative_to(root)).replace("\\", "/"): digest(p.read_text(encoding="utf-8"))
                        for folder in ("src", "config", "scripts") for p in (root / folder).rglob("*")
                        if p.suffix in (".py", ".json")}
        packages = {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()}
        manifest = {"version": __version__, "started_at": now(), "status": "collecting",
                    "python": sys.version, "platform": platform.platform(), "packages": packages,
                    "config_hash": digest(config), "documents_hash": digest(docs),
                    "questions_hash": digest(questions),
                    "split_hash": digest(split),
                    "prompts_hash": digest(prompts), "source_hashes": source_files,
                    "deepseek_models": {k: config[k]["model"] for k in ("generator", "judge")
                                        if config[k]["backend"] == "deepseek"} or None,
                    "simulation": config["generator"]["backend"] == "mock" or config["judge"]["backend"] == "mock",
                    "rating_source": config["rating_source"],
                    "paraphrase_human_gate": config["require_human_paraphrase_checks"],
                    "gate_bypassed": bool(allow_unreviewed),
                    "smoke_test": smoke,
                    "question_limit": config["question_limit"], "runs": config["runs"],
                    "concurrency": max(1, int(concurrency or 1))}
        if allow_unreviewed:
            manifest["caveat"] = ("Paraphrase review was bypassed: this run verifies the pipeline and "
                                  "must not be reported as a result")
        rows = []

    ollama = Ollama(config["ollama_url"])
    client = client_for(config["generator"], config["ollama_url"])
    ollama_used = (any(config[k]["backend"] == "ollama" for k in ("generator", "judge"))
                   or config["retrieval"]["embedding"] == "ollama")
    if ollama_used:
        inventory = ollama.inventory()
        if manifest.get("ollama_inventory") != inventory:
            manifest["ollama_inventory"] = inventory
    write_json(output / "manifest.json", manifest)
    retriever = Retriever(docs, config["retrieval"], ollama)
    if not (output / "chunks.json").exists():
        write_json(output / "chunks.json", retriever.chunks)
    done = {row["response_id"] for row in rows}
    total = sum(len(q["variations"]) for q in questions) * config["runs"]
    tasks = []
    for q in questions:
        for variation, query in enumerate(q["variations"]):
            passages = retriever.retrieve(query)
            for run in range(config["runs"]):
                if f"{q['question_id']}-v{variation}-r{run}" not in done:
                    tasks.append((q, variation, query, run, passages))
    skipped = total - len(tasks)

    def generate_one(task):
        q, variation, query, run, passages = task
        seed = seed_for(config["seed"], q["question_id"], variation, run)
        answer, metadata = generate(query, passages, config["generator"], client, seed)
        return {"response_id": f"{q['question_id']}-v{variation}-r{run}", "question_id": q["question_id"],
                "category": q["category"], "variation": variation, "run": run, "query": query,
                "answer": answer, "retrieved_passages": passages, "timestamp": now(), "seed": seed,
                "generation_settings": config["generator"], "retrieval_settings": config["retrieval"],
                "provider_metadata": metadata}

    workers = max(1, min(int(concurrency or 1), 32))
    mode = "a" if (output / "responses.jsonl").exists() else "w"
    # Incremental append preserves completed calls if a provider request fails;
    # map() keeps the answers in question order whatever order they arrive in.
    with (output / "responses.jsonl").open(mode, encoding="utf-8") as stream, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        for row in pool.map(generate_one, tasks):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n"); stream.flush()
            rows.append(row)
            if progress:
                progress("Generating answers", len(rows), total)
    export_forms(output, rows, {q["question_id"]: q for q in questions}, config["seed"])
    manifest.update(status="collected", completed_at=now(), responses=len(rows),
                    responses_hash=digest(rows))
    if skipped:
        manifest["resumed_skipped"] = skipped
    write_json(output / "manifest.json", manifest)


def evaluate(folder: Path, progress: Callable[[str, int, int], None] | None = None,
             concurrency: int = 1) -> None:
    config = read_json(folder / "config.json")
    manifest = read_json(folder / "manifest.json")
    if digest(config) != manifest["config_hash"] or digest(read_json(folder / "questions.json")) != manifest["questions_hash"]:
        raise ValueError("Frozen configuration or questions were modified")
    if manifest["status"] not in ("collected", "evaluated"):
        raise ValueError("Collection did not complete")
    if (folder / "features.csv").exists():
        raise FileExistsError("Evaluation exists; create a new run to change judges")
    responses = read_jsonl(folder / "responses.jsonl")
    questions = {q["question_id"]: q for q in read_json(folder / "questions.json")}
    if digest(responses) != manifest["responses_hash"]:
        raise ValueError("Responses were modified after collection")
    client = client_for(config["judge"], config["ollama_url"])
    scored, features, all_pairs = [], [], []
    workers = max(1, min(int(concurrency or 1), 32))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for qid, q in questions.items():
            if progress:
                progress(f"Scoring quality and consistency: {qid}", len(features), len(responses))
            group = [r for r in responses if r["question_id"] == qid]
            consistency, pairs = evaluate_group(group, q, config["judge"], client,
                                                seed_for(config["seed"], qid, "pairs"), pool=pool)
            all_pairs.extend(pairs)
            judgements = list(pool.map(
                lambda row: quality(row["answer"], q, row["retrieved_passages"], config["judge"], client,
                                    seed_for(config["seed"], row["response_id"], "quality")),
                group))
            for row, con, judgement in zip(group, consistency, judgements):
                scored.append({"response_id": row["response_id"], **judgement})
                features.append({**con, "category": q["category"],
                                 **{k: judgement[k] for k in ("correctness", "groundedness", "completeness", "relevance")}})
            if progress:
                progress("Scoring quality and consistency", len(features), len(responses))
    write_jsonl(folder / "judge_scores.jsonl", scored)
    write_jsonl(folder / "consistency_pairs.jsonl", all_pairs)
    pd.DataFrame(features).to_csv(folder / "features.csv", index=False)
    pd.DataFrame([{k: v for k, v in p.items() if k != "provider_metadata"} for p in all_pairs]).to_csv(folder / "consistency_pairs.csv", index=False)
    # Blank hooks; no heuristic annotation is represented as a human decision.
    write_csv(folder / "consistency_review.csv", [
        {"question_id": p["question_id"], "response_a": p["response_a"], "response_b": p["response_b"],
         "reviewer_id": "", "human_relation": "", "notes": ""} for p in all_pairs])
    manifest.update(status="evaluated", evaluated_at=now(), pair_count=len(all_pairs), features_hash=digest(features),
                    feature_file_hash=digest((folder / "features.csv").read_text(encoding="utf-8")))
    write_json(folder / "manifest.json", manifest)


def simulate_labels(folder: Path) -> Path:
    config = read_json(folder / "config.json")
    if config["rating_source"] != "simulated":
        raise ValueError("Simulation forbidden in a human-rating experiment")
    path = folder / "simulated_ratings.csv"
    if path.exists():
        raise FileExistsError(path)
    qs = {q["question_id"]: q for q in read_json(folder / "questions.json")}
    write_csv(path, simulate(read_jsonl(folder / "responses.jsonl"), qs, config["seed"]))
    return path


def report(folder: Path, ratings: Path, destination: Path) -> dict:
    config = read_json(folder / "config.json")
    manifest = read_json(folder / "manifest.json")
    if manifest["status"] != "evaluated":
        raise ValueError("Evaluation must complete before analysis")
    if digest(config) != manifest["config_hash"]:
        raise ValueError("Frozen configuration was modified")
    if digest(read_json(folder / "split.json")) != manifest["split_hash"]:
        raise ValueError("Frozen question split was modified")
    if digest((folder / "features.csv").read_text(encoding="utf-8")) != manifest["feature_file_hash"]:
        raise ValueError("Frozen features were modified")
    features = pd.read_csv(folder / "features.csv")
    labels, agreement = import_ratings(ratings, features, config["rating_source"])
    result = analyze(features, labels, read_json(folder / "split.json"), config, destination)
    write_json(destination / "human_agreement.json", agreement)
    shutil.copy2(ratings, destination / "ratings_used.csv")
    result["ratings_hash"] = digest(ratings.read_text(encoding="utf-8-sig"))
    result["features_hash"] = digest((folder / "features.csv").read_text(encoding="utf-8"))
    write_json(destination / "analysis_manifest.json", result)
    return result
