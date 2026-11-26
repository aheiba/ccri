"""Versioned synthetic enterprise corpus, gold claims and paraphrase review gates."""
from __future__ import annotations

import csv
import re
from pathlib import Path

from .io import digest, read_json, write_csv, write_json

TOPICS = [
    ("travel expenses", "Finance Manager", "expense portal", 10, 500),
    ("remote access", "Security Officer", "access portal", 2, 24),
    ("software procurement", "IT Manager", "procurement portal", 7, 1000),
    ("customer refunds", "Support Lead", "refund portal", 5, 250),
    ("data deletion", "Privacy Officer", "privacy portal", 30, 72),
    ("incident response", "Incident Commander", "incident portal", 1, 4),
    ("employee onboarding", "HR Manager", "people portal", 14, 48),
    ("supplier registration", "Procurement Lead", "supplier portal", 8, 750),
    ("password recovery", "Service Desk Lead", "identity portal", 1, 12),
    ("equipment replacement", "Asset Manager", "asset portal", 6, 600),
    ("training requests", "Learning Manager", "learning portal", 12, 300),
    ("contract review", "Legal Counsel", "legal portal", 15, 2000),
    ("backup restoration", "Operations Lead", "backup portal", 3, 8),
    ("visitor access", "Facilities Manager", "visitor portal", 2, 16),
    ("change management", "Change Manager", "change portal", 9, 36),
]
CATEGORIES = ("factual", "procedural", "synthesis", "insufficient")


def build(root: Path) -> None:
    """Create 30 documents and 60 questions, each with two curated paraphrases.

    Two deterministic screens are recorded separately. They are NOT independent
    human judgements; the review sheet intentionally starts unapproved.
    """
    folder = root / "data"
    if (folder / "questions.json").exists():
        raise FileExistsError("Dataset exists; use a new project copy to regenerate")
    documents, questions, reviews, checks = [], [], [], []
    for i, (topic, role, portal, days, limit) in enumerate(TOPICS, 1):
        policy = [
            f"For {topic}, the approver is the {role}.",
            f"For {topic}, the submission deadline is {days} calendar days after the event.",
            f"For {topic}, the standard limit is {limit} units.",
        ]
        procedure = [
            f"For {topic}, first submit a request through the {portal}.",
            f"For {topic}, then attach the event record and obtain approval from the {role}.",
            f"For {topic}, finally retain the approval receipt for audit.",
        ]
        ids = [f"D{i:02d}-policy", f"D{i:02d}-procedure"]
        for doc_id, kind, claims in zip(ids, ("policy", "procedure"), (policy, procedure)):
            body = f"# {topic.title()} {kind}\n\n" + "\n\n".join(claims) + "\n"
            doc = {"doc_id": doc_id, "version": "1.0", "effective_date": "2026-01-01",
                   "title": f"{topic.title()} {kind}", "text": body, "sha256": digest(body)}
            documents.append(doc)
            p = folder / "documents" / f"{doc_id}.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        variants = [
            [f"Who approves {topic} requests?", f"Which role authorizes requests for {topic}?",
             f"Whose approval is required for a {topic} request?"],
            [f"What steps must I follow for {topic}?", f"Describe the required procedure for {topic}.",
             f"How should a request for {topic} be processed from start to finish?"],
            [f"For {topic}, what is the submission deadline and what evidence and approval are required?",
             f"When must I submit a {topic} request, and which record and authorizer are needed?",
             f"Explain both the timing rule and the record and approval requirements for {topic}."],
            [f"What is the weekend exception fee for {topic}?",
             f"How much is charged as a weekend exception fee for {topic}?",
             f"State the fee for a weekend exception concerning {topic}."],
        ]
        for j, category in enumerate(CATEGORIES):
            qid = f"Q{i:02d}-{category}"
            claims = [[policy[0]], procedure, [policy[1], procedure[1]], []][j]
            q = {"question_id": qid, "category": category, "topic": topic,
                 "variations": variants[j], "required_claims": claims,
                 "reference_answer": " ".join(claims) if claims else "Insufficient evidence in the documents.",
                 "should_abstain": not claims, "evidence_doc_ids": [] if not claims else ids,
                 "paraphrase_status": "curated_synthetic_pending_human_review"}
            questions.append(q)
            for v in (1, 2):
                # Screen 1: original topic is intact; screen 2: no new numeric constraint.
                checks.append({"question_id": qid, "variation": v,
                               "topic_preserved": topic in variants[j][v],
                               "numeric_constraints_preserved": re.findall(r"\d+", variants[j][0]) == re.findall(r"\d+", variants[j][v]),
                               "human_checked": False})
                for slot in (1, 2):
                    reviews.append({"question_id": qid, "variation": v, "review_slot": slot,
                                    "reviewer_id": "", "meaning_preserved": "", "notes": ""})
    write_json(folder / "documents.json", documents)
    write_json(folder / "questions.json", questions)
    write_json(folder / "paraphrase_checks.json", checks)
    write_csv(folder / "paraphrase_review.csv", reviews)


def load(root: Path, limit: int | None = None, require_review: bool = False,
         dataset_dir: str = "data") -> tuple[list[dict], list[dict]]:
    docs, qs = read_json(root / dataset_dir / "documents.json"), read_json(root / dataset_dir / "questions.json")
    if limit is not None:
        if not isinstance(limit, int) or not 8 <= limit <= len(qs):
            raise ValueError("question_limit must be an integer from 8 to dataset size")
        qs = qs[:limit]
    if len({q["question_id"] for q in qs}) != len(qs):
        raise ValueError("Duplicate question IDs")
    if len({d["doc_id"] for d in docs}) != len(docs):
        raise ValueError("Duplicate document IDs")
    for q in qs:
        if len(q["variations"]) != 3 or len(set(q["variations"])) != 3:
            raise ValueError("Each question needs three distinct query variations")
        if bool(q["required_claims"]) == bool(q["should_abstain"]):
            raise ValueError("Abstention flag and gold claims conflict")
    if require_review:
        with (root / dataset_dir / "paraphrase_review.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        for q in qs:
            for variation in (1, 2):
                approved = [r for r in rows if r["question_id"] == q["question_id"]
                            and r["variation"] == str(variation) and r["meaning_preserved"] == "1"
                            and r["reviewer_id"].strip()]
                if len({r["reviewer_id"].strip() for r in approved}) < 2:
                    raise ValueError(f"Two independent paraphrase approvals missing: {q['question_id']} v{variation}")
    return docs, qs
