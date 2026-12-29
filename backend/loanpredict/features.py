"""The one place that turns a loan application into model inputs. Training and the live app both use it."""

import numpy as np

EMPLOYMENT = ["< 1 year", "1 year", *[f"{n} years" for n in range(2, 10)], "10+ years"]
NOT_STATED = "Not stated"
HOME = ["Mortgage", "Own", "Rent", "Other"]
PURPOSES = {
    "debt_consolidation": "Debt consolidation",
    "credit_card": "Credit card payoff",
    "home_improvement": "Home improvement",
    "major_purchase": "Major purchase",
    "small_business": "Small business",
    "car": "Car",
    "medical": "Medical",
    "moving": "Moving",
    "vacation": "Vacation",
    "house": "House",
    "wedding": "Wedding",
    "renewable_energy": "Renewable energy",
    "educational": "Education",
    "other": "Other",
}

FEATURES = ["credit_score", "income", "amount", "amount_to_income", "dti", "employment", "home", "purpose"]
CATEGORICAL = ["home", "purpose"]
# +1: a higher value may only raise the risk. -1: it may only lower it. This keeps every explanation sensible.
MONOTONE = {"credit_score": -1, "income": -1, "amount": 1, "amount_to_income": 1, "dti": 1}

_EMPLOYMENT = {name: i for i, name in enumerate(EMPLOYMENT)}
_HOME = {name: i for i, name in enumerate(HOME)}
_PURPOSE = {name: i for i, name in enumerate(PURPOSES)}


def matrix(credit_score, income, amount, dti, employment, home, purpose) -> np.ndarray:
    """Columns of equal length in, one row per loan out. Unknown employment becomes a missing value."""
    income = np.asarray(income, dtype=float)
    amount = np.asarray(amount, dtype=float)
    return np.column_stack(
        [
            np.asarray(credit_score, dtype=float),
            income,
            amount,
            amount / income,
            np.asarray(dti, dtype=float),
            [_EMPLOYMENT.get(e, np.nan) for e in employment],
            [_HOME[h] for h in home],
            [_PURPOSE[p] for p in purpose],
        ]
    )
