"""Convert the authored CivicActions question table into the dataset schema.

One row per wording in, one object per base question out, plus the paraphrase
review sheet, the paraphrase check list and the control items kept aside.


The question set was authored as one row per wording
(``base_id,variant,type,question,gold_answer,gold_source,is_control``). The
pipeline expects one object per base question with three distinct wordings, the
gold answer as a reference answer, and the claims a judge may check. This script
does that translation, writes the paraphrase-review sheet with two review slots
per wording, and keeps the eight control items in a separate file because they
are not part of the analysed set.

Nothing here decides research content: a question whose type is ``unanswerable``
gets no required claims (the pipeline rejects an abstention question that carries
claims), and the gold answer is copied verbatim rather than paraphrased.

Usage
    python scripts/convert_civic_questions.py --csv data/external/civicactions/questions.csv \
        --dataset-dir data-civic
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

CATEGORY = {"fact": "factual", "procedure": "procedural", "multihop": "synthesis",
            "unanswerable": "insufficient"}
VARIANTS = ("orig", "para1", "para2")
REVIEW_COLUMNS = ("question_id", "variation", "review_slot", "reviewer_id", "meaning_preserved", "notes")


def doc_id_for(source_path: str) -> str:
    """Map a corpus path to the document id the corpus converter produced."""
    return source_path[:-3].replace("/", "__") if source_path.endswith(".md") else source_path


def readable(value: str) -> str:
    return " ".join(part for part in value.replace("-", " ").replace("_", " ").split()).capitalize()


def build(csv_path: Path) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (questions, control questions, paraphrase checks) in pipeline schema."""
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{csv_path} is empty")
    missing = {"base_id", "variant", "type", "question", "gold_answer", "gold_source", "is_control"} - set(rows[0])
    if missing:
        raise ValueError(f"{csv_path} is missing the column(s): {', '.join(sorted(missing))}")

    grouped: dict[str, dict[str, dict]] = {}
    controls: list[dict] = []
    for row in rows:
        is_control = row["is_control"].strip() == "1"
        if is_control:
            controls.append(row)
            continue
        grouped.setdefault(row["base_id"].strip(), {})[row["variant"].strip()] = row

    questions, checks = [], []
    for base_id, variants in grouped.items():
        unknown = [v for v in variants if v not in VARIANTS]
        if unknown:
            raise ValueError(f"{base_id} has unexpected variant(s): {unknown}")
        if set(variants) != set(VARIANTS):
            raise ValueError(f"{base_id} has {sorted(variants)}; expected {list(VARIANTS)}")
        orig = variants["orig"]
        kind = orig["type"].strip().lower()
        if kind not in CATEGORY:
            raise ValueError(f"{base_id} has unknown type {orig['type']!r}")
        should_abstain = kind == "unanswerable"
        sources = [variants[v]["gold_source"].strip() for v in VARIANTS]
        evidence = []
        for source in sources:
            if not source:
                continue
            doc_id = doc_id_for(source)
            if doc_id not in evidence:
                evidence.append(doc_id)
        gold = orig["gold_answer"].strip()
        # An abstention question has no supporting document by definition: the
        # topic is mentioned somewhere but the fact is not in the corpus.
        topic = readable(Path(sources[0]).stem) if sources[0] else "not stated in corpus"
        questions.append({
            "question_id": base_id,
            "category": CATEGORY[kind],
            "topic": topic,
            "variations": [variants[v]["question"].strip() for v in VARIANTS],
            "required_claims": [] if should_abstain else [gold],
            "reference_answer": gold,
            "should_abstain": should_abstain,
            "evidence_doc_ids": evidence,
            "paraphrase_status": "pending_human_review",
        })
        for variation in (1, 2):
            checks.append({"question_id": base_id, "variation": variation,
                           "topic_preserved": None, "human_checked": False})

    if not questions:
        raise ValueError("no base questions found (every row was a control item)")
    return questions, controls, checks


def existing_reviews(path: Path) -> dict[tuple[str, str, str], dict]:
    """Reviewer decisions already recorded, keyed by question, wording and slot."""
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {(r.get("question_id", ""), str(r.get("variation", "")), str(r.get("review_slot", ""))): r
            for r in rows if str(r.get("reviewer_id", "")).strip()}


def write_review_sheet(path: Path, questions: list[dict], keep: dict | None = None) -> int:
    """Two review slots per paraphrase, so two independent reviewers can sign off.

    Rebuilding the question set must not cost a reviewer their work: decisions in
    ``keep`` are written back for the paraphrase they belong to.
    """
    keep = keep or {}
    rows = 0
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        for question in questions:
            for variation in (1, 2):
                for slot in (1, 2):
                    row = {"question_id": question["question_id"], "variation": variation,
                           "review_slot": slot, "reviewer_id": "", "meaning_preserved": "", "notes": ""}
                    kept = keep.get((question["question_id"], str(variation), str(slot)))
                    if kept:
                        row.update(reviewer_id=str(kept.get("reviewer_id", "")).strip(),
                                   meaning_preserved=str(kept.get("meaning_preserved", "")).strip(),
                                   notes=str(kept.get("notes", "")))
                    writer.writerow(row)
                    rows += 1
    return rows


def convert(csv_path: Path, dataset_dir: Path, force: bool = False) -> dict:
    """Write questions.json, paraphrase sheets and control items; return a summary."""
    target = dataset_dir / "questions.json"
    if target.exists() and not force:
        raise FileExistsError(f"{target} exists; rebuild with force")
    questions, controls, checks = build(csv_path)
    dataset_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(questions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (dataset_dir / "paraphrase_checks.json").write_text(
        json.dumps(checks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    control_rows = [{"control_id": row["base_id"].strip(), "variant": row["variant"].strip(),
                     "type": row["type"].strip(), "question": row["question"].strip(),
                     "gold_answer": row["gold_answer"].strip(),
                     "evidence_doc_id": doc_id_for(row["gold_source"].strip())} for row in controls]
    (dataset_dir / "control_questions.json").write_text(
        json.dumps(control_rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    review_path = dataset_dir / "paraphrase_review.csv"
    previous = existing_reviews(review_path)
    review_rows = write_review_sheet(review_path, questions, keep=previous)
    categories = sorted({question["category"] for question in questions})
    return {"dataset_dir": str(dataset_dir), "questions": len(questions),
            "by_category": {c: sum(1 for q in questions if q["category"] == c) for c in categories},
            "abstention_questions": sum(1 for q in questions if q["should_abstain"]),
            "control_items_kept_separately": len(control_rows),
            "review_slots_to_fill": review_rows,
            "reviewer_decisions_preserved": len(previous)}
