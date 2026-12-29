"""Loads the trained model, scores loans and explains each score."""

import json
import os
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
import lightgbm as lgb  # noqa: E402
import numpy as np  # noqa: E402

from . import features as f  # noqa: E402

FOLDER = Path(__file__).parent / "model"
# Lending Club did not lend below this score, and at another lender the model was far too optimistic there.
MIN_SCORE = 660

# Model inputs that say the same thing to a person are explained together.
FACTORS = {
    "credit_score": "Credit score",
    "amount": "Loan size compared with income",
    "amount_to_income": "Loan size compared with income",
    "income": "Income",
    "dti": "Existing debt payments",
    "employment": "Time in current job",
    "home": "Home",
    "purpose": "Purpose of the loan",
}


@lru_cache
def card() -> dict:
    return json.loads((FOLDER / "card.json").read_text(encoding="utf-8"))


@lru_cache
def booster() -> lgb.Booster:
    return lgb.Booster(model_file=str(FOLDER / "model.txt"))


def _matrix(loans: list[dict]) -> np.ndarray:
    return f.matrix(**{key: [loan[key] for loan in loans] for key in ("credit_score", "income", "amount", "dti", "employment", "home", "purpose")})


def _probability(raw) -> np.ndarray:
    return 1 / (1 + np.exp(-(card()["slope"] * raw + card()["shift"])))


def warnings(loan: dict) -> list[str]:
    typical = card()["typical"]
    found = []
    if loan["credit_score"] < MIN_SCORE:
        found.append(
            f"The model learned from people with a credit score of {MIN_SCORE} or more. The real risk here is probably higher than shown, so a person should decide."
        )
    for key, label in (("income", "income"), ("amount", "loan amount"), ("dti", "debt-to-income ratio")):
        low, high = typical[key]
        if not low <= loan[key] <= high:
            found.append(
                f"Few of the loans the model learned from had such a {'low' if loan[key] < low else 'high'} {label}, so this estimate is less certain."
            )
    return found


def score(loans: list[dict]) -> list[dict]:
    """For each loan: the chance of default, what moved it up or down, and any warnings."""
    if not loans:
        return []
    parts = booster().predict(_matrix(loans), pred_contrib=True, num_threads=2)
    probabilities = _probability(parts.sum(axis=1))
    results = []
    for loan, row, p in zip(loans, parts, probabilities, strict=True):
        effect: dict[str, float] = {}
        for name, value in zip(f.FEATURES, row, strict=False):
            effect[FACTORS[name]] = effect.get(FACTORS[name], 0) + float(value) * card()["slope"]
        reasons = [{"factor": k, "effect": round(v, 4)} for k, v in sorted(effect.items(), key=lambda item: -abs(item[1]))]
        results.append({"probability": round(float(p), 6), "reasons": reasons, "warnings": warnings(loan)})
    return results


def largest_amount(loan: dict, below: float) -> int | None:
    """The largest amount, in steps of 500, that keeps this applicant under the given chance of default."""
    amounts = np.arange(500, 40001, 500)
    p = _probability(booster().predict(_matrix([{**loan, "amount": a} for a in amounts]), raw_score=True, num_threads=2))
    fits = amounts[p < below]
    return int(fits.max()) if len(fits) else None
