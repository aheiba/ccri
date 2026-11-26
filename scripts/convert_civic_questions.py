"""Convert the CivicActions question table into the dataset schema the pipeline loads.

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

import argparse
import csv
import json
import sys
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


def write_review_sheet(path: Path, questions: list[dict]) -> int:
    """Two review slots per paraphrase, so two independent reviewers can sign off."""
    rows = 0
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        for question in questions:
            for variation in (1, 2):
                for slot in (1, 2):
                    writer.writerow({"question_id": question["question_id"], "variation": variation,
                                     "review_slot": slot, "reviewer_id": "", "meaning_preserved": "", "notes": ""})
                    rows += 1
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", type=Path, required=True, help="One row per wording")
    parser.add_argument("--dataset-dir", type=Path, default=Path("data-civic"))
    parser.add_argument("--force", action="store_true", help="Overwrite an existing questions.json")
    args = parser.parse_args()

    target = args.dataset_dir / "questions.json"
    if target.exists() and not args.force:
        parser.error(f"{target} exists; pass --force to rebuild it")

    questions, controls, checks = build(args.csv)
    args.dataset_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(questions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (args.dataset_dir / "paraphrase_checks.json").write_text(
        json.dumps(checks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    controls_out = [{"control_id": row["base_id"].strip(), "variant": row["variant"].strip(),
                     "type": row["type"].strip(), "question": row["question"].strip(),
                     "gold_answer": row["gold_answer"].strip(),
                     "evidence_doc_id": doc_id_for(row["gold_source"].strip())} for row in controls]
    (args.dataset_dir / "control_questions.json").write_text(
        json.dumps(controls_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    review_rows = write_review_sheet(args.dataset_dir / "paraphrase_review.csv", questions)

    categories = {question["category"] for question in questions}
    print(json.dumps({
        "dataset_dir": str(args.dataset_dir),
        "questions": len(questions),
        "by_category": {category: sum(1 for q in questions if q["category"] == category)
                        for category in sorted(categories)},
        "abstention_questions": sum(1 for q in questions if q["should_abstain"]),
        "control_items_kept_separately": len(controls_out),
        "review_slots_to_fill": review_rows,
    }, indent=2))
    if review_rows:
        print(f"Two independent reviewers must fill {review_rows} slots before a real run.", file=sys.stderr)


if __name__ == "__main__":
    main()
