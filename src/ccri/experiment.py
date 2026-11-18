"""Reproducible stage orchestration with immutable runs and source manifests."""
from __future__ import annotations

import importlib.metadata
import json
import platform
import shutil
import sys
from pathlib import Path
from typing import Callable

import pandas as pd

from . import __version__
from .analysis import analyze, split_questions
from .consistency import PAIR_RUBRIC, evaluate_group
from .dataset import load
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
        if config[key]["backend"] not in ("mock", "ollama"):
            raise ValueError("Supported backends: mock, ollama")
        if not isinstance(config[key]["temperature"], (float, int)) or not 0 <= config[key]["temperature"] <= 2:
            raise ValueError("temperature must be in [0,2]")


def collect(root: Path, config_path: Path, output: Path,
            progress: Callable[[str, int, int], None] | None = None) -> None:
    """Freeze config, corpus, questions, prompts, code hashes and question split."""
    config = read_json(config_path)
    validate_config(config)
    docs, questions = load(root, config["question_limit"], config["require_human_paraphrase_checks"])
    split = split_questions(questions, config["seed"], config["test_fraction"])
    if output.exists():
        raise FileExistsError("Run output already exists; choose a new run directory")
    output.mkdir(parents=True)
    write_json(output / "config.json", config)
    write_json(output / "documents.json", docs)
    write_json(output / "questions.json", questions)
    write_json(output / "split.json", split)
    shutil.copy2(root / "data/paraphrase_review.csv", output / "paraphrase_review.csv")
    prompts = {"generation": GENERATOR_SYSTEM, "quality": QUALITY_RUBRIC, "consistency": PAIR_RUBRIC}
    write_json(output / "prompts.json", prompts)
    source_files = {str(p.relative_to(root)).replace("\\", "/"): digest(p.read_text(encoding="utf-8"))
                    for folder in ("src", "config", "scripts") for p in (root / folder).rglob("*")
                    if p.suffix in (".py", ".json")}
    packages = {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()}
    client = Ollama(config["ollama_url"])
    live = any(config[k]["backend"] == "ollama" for k in ("generator", "judge")) or config["retrieval"]["embedding"] == "ollama"
    manifest = {"version": __version__, "started_at": now(), "status": "collecting",
                "python": sys.version, "platform": platform.platform(), "packages": packages,
                "config_hash": digest(config), "documents_hash": digest(docs), "questions_hash": digest(questions),
                "split_hash": digest(split),
                "prompts_hash": digest(prompts), "source_hashes": source_files,
                "ollama_inventory": client.inventory() if live else None,
                "simulation": config["generator"]["backend"] == "mock" or config["judge"]["backend"] == "mock",
                "rating_source": config["rating_source"], "paraphrase_human_gate": config["require_human_paraphrase_checks"]}
    write_json(output / "manifest.json", manifest)
    retriever = Retriever(docs, config["retrieval"], client)
    write_json(output / "chunks.json", retriever.chunks)
    rows = []
    total = len(questions) * 3 * config["runs"]
    # Incremental append preserves completed calls if a provider request fails.
    with (output / "responses.jsonl").open("w", encoding="utf-8") as stream:
        for q in questions:
            for variation, query in enumerate(q["variations"]):
                passages = retriever.retrieve(query)
                for run in range(config["runs"]):
                    seed = seed_for(config["seed"], q["question_id"], variation, run)
                    answer, metadata = generate(query, passages, config["generator"], client, seed)
                    row = {"response_id": f"{q['question_id']}-v{variation}-r{run}", "question_id": q["question_id"],
                           "category": q["category"], "variation": variation, "run": run, "query": query,
                           "answer": answer, "retrieved_passages": passages, "timestamp": now(), "seed": seed,
                           "generation_settings": config["generator"], "retrieval_settings": config["retrieval"],
                           "provider_metadata": metadata}
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n"); stream.flush()
                    rows.append(row)
                    if progress:
                        progress("Generating answers", len(rows), total)
    export_forms(output, rows, {q["question_id"]: q for q in questions}, config["seed"])
    manifest.update(status="collected", completed_at=now(), responses=len(rows), responses_hash=digest(rows))
    write_json(output / "manifest.json", manifest)


def evaluate(folder: Path, progress: Callable[[str, int, int], None] | None = None) -> None:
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
    client = Ollama(config["ollama_url"])
    scored, features, all_pairs = [], [], []
    for qid, q in questions.items():
        if progress:
            progress(f"Scoring quality and consistency: {qid}", len(features), len(responses))
        group = [r for r in responses if r["question_id"] == qid]
        consistency, pairs = evaluate_group(group, q, config["judge"], client, seed_for(config["seed"], qid, "pairs"))
        all_pairs.extend(pairs)
        for row, con in zip(group, consistency):
            judgement = quality(row["answer"], q, row["retrieved_passages"], config["judge"], client,
                                seed_for(config["seed"], row["response_id"], "quality"))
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
