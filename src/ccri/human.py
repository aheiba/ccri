"""Blinded rating forms, independent simulation and strict label integration."""
from __future__ import annotations

import itertools
import random
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score

from .io import seed_for, write_csv, write_jsonl
from .judge import DIMENSIONS, abstains, claim_coverage, normalized

RATING_FIELDS = ["response_id", "question_id", "rater_id", "source", "acceptable", *DIMENSIONS, "notes"]


def export_forms(folder: Path, responses: list[dict], questions: dict[str, dict], seed: int) -> None:
    """Randomized presentation without machine scores or model identities."""
    shuffled = responses.copy()
    random.Random(seed).shuffle(shuffled)
    write_csv(folder / "human_rating_form.csv", [
        {**dict.fromkeys(RATING_FIELDS, ""), "response_id": r["response_id"], "question_id": r["question_id"], "source": "human"}
        for r in shuffled], RATING_FIELDS)
    write_jsonl(folder / "human_review_packet.jsonl", [
        {"response_id": r["response_id"], "question_id": r["question_id"], "query": r["query"],
         "answer": r["answer"], "retrieved_passages": r["retrieved_passages"],
         "reference_answer": questions[r["question_id"]]["reference_answer"],
         "required_claims": questions[r["question_id"]]["required_claims"]} for r in shuffled])


def simulate(responses: list[dict], questions: dict[str, dict], seed: int) -> list[dict]:
    """Three simulated raters inspect gold claims and text, never judge features.

    Shared references still create structural dependence; this is a software
    demonstration, not independent human evidence or a realistic psychometric model.
    """
    ratings = []
    for r in responses:
        q = questions[r["question_id"]]
        refusal = abstains(r["answer"])
        coverage = claim_coverage(r["answer"], q["required_claims"])
        adequate = (refusal if q["should_abstain"] else not refusal and coverage == 1)
        for i in range(3):
            rng = random.Random(seed_for(seed, r["response_id"], "rater", i))
            label = int(not adequate if rng.random() < 0.06 else adequate)
            base = float(refusal) if q["should_abstain"] else coverage
            dimensions = {d: float(np.clip(base + rng.gauss(0, 0.12), 0, 1)) for d in DIMENSIONS}
            ratings.append({"response_id": r["response_id"], "question_id": r["question_id"],
                            "rater_id": f"simulated_{i+1}", "source": "simulated", "acceptable": label,
                            **dimensions, "notes": "SIMULATED; 6% independent label flip; no human participated."})
    return ratings


def import_ratings(path: Path, responses: pd.DataFrame, expected_source: str) -> tuple[pd.DataFrame, dict]:
    labels = pd.read_csv(path, keep_default_na=False)
    if set(RATING_FIELDS) - set(labels.columns):
        raise ValueError("Human rating file has missing columns")
    if labels.empty or labels.duplicated(["response_id", "rater_id"]).any():
        raise ValueError("Empty labels or duplicate response/rater annotations")
    if not labels["source"].eq(expected_source).all():
        raise ValueError("Rating provenance does not match configured rating_source")
    if labels["rater_id"].astype(str).str.strip().eq("").any():
        raise ValueError("Every annotation requires a rater_id")
    lookup = responses.set_index("response_id")["question_id"]
    if not labels["response_id"].isin(lookup.index).all():
        raise ValueError("Rating file references unknown response IDs")
    if not labels["question_id"].eq(labels["response_id"].map(lookup)).all():
        raise ValueError("Rating question_id does not match response")
    # `acceptable` is the primary label and must be complete. The four dimension
    # columns are optional for human raters: the analysis uses the judge's scores
    # as features, so a rater who only gives the verdict is not contributing a
    # half-filled row. Blank stays blank; anything present must still be valid.
    values = pd.to_numeric(labels["acceptable"], errors="raise")
    if not np.isfinite(values).all() or not values.isin([0, 1]).all():
        raise ValueError("acceptable must be 0 or 1 and complete")
    labels["acceptable"] = values.astype(float)

    for column in DIMENSIONS:
        raw = labels[column].replace("", pd.NA)
        present = raw.notna()
        if not present.any():
            labels[column] = np.nan
            continue
        values = pd.to_numeric(raw, errors="raise")
        filled = values[present]
        if not np.isfinite(filled).all() or not filled.between(0, 1).all():
            raise ValueError(f"Invalid rating dimension {column}")
        labels[column] = values.astype(float)
    agreements = []
    for a, b in itertools.combinations(sorted(labels["rater_id"].unique()), 2):
        paired = labels[labels.rater_id.eq(a)][["response_id", "acceptable"]].merge(
            labels[labels.rater_id.eq(b)][["response_id", "acceptable"]], on="response_id", suffixes=("_a", "_b"))
        if not paired.empty:
            x, y = paired.acceptable_a, paired.acceptable_b
            # Constant identical labels yield undefined kappa, not perfect kappa.
            kappa = None if len(set(x) | set(y)) < 2 else float(cohen_kappa_score(x, y))
            agreements.append({"rater_a": a, "rater_b": b, "n": len(paired), "kappa": kappa,
                               "raw_agreement": float(x.eq(y).mean())})
    agg = labels.groupby("response_id").acceptable.agg(["mean", "count"])
    ties = agg["mean"].eq(0.5)
    # A tie means one independent rater rejected the answer. Counting it as
    # acceptable would let a single approval override a documented rejection, so
    # the conservative rule is used: a rejection by either rater stands. The
    # number of ties is reported either way, so the rule can be audited.
    included = agg.copy()
    included["acceptable"] = included["mean"].gt(0.5).astype(int)
    report = {"source": expected_source, "annotations": len(labels), "rated_responses": len(agg),
              "unrated_responses": len(responses) - len(agg), "ties_resolved_as_reject": int(ties.sum()),
              "tie_response_ids": agg.index[ties].tolist(),
              "aggregation": "any rejection stands; a tie is not acceptable",
              "pairwise_agreement": agreements}
    return included[["acceptable"]].reset_index(), report
