"""
Checks the trained model on loans from a different company, Prosper, that it never learned from,
and adds the result to the model card.

    python training/second_lender.py --data prosperLoanData.csv

The file is not included here. It is public at
https://s3.amazonaws.com/udacity-hosted-downloads/ud651/prosperLoanData.csv
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from loanpredict import features as f  # noqa: E402
from loanpredict import scoring  # noqa: E402

PURPOSE = {
    1: "debt_consolidation",
    2: "home_improvement",
    3: "small_business",
    5: "educational",
    6: "car",
    13: "major_purchase",
    15: "medical",
    18: "vacation",
    20: "wedding",
}


def employment(months: float) -> str:
    return f.NOT_STATED if np.isnan(months) else f.EMPLOYMENT[min(int(months // 12), 10)]


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--data", type=Path, required=True)
    d = pd.read_csv(args.parse_args().data, low_memory=False)
    d = d[d.LoanStatus.isin(["Completed", "Chargedoff", "Defaulted"])]
    d = d.assign(income=d.StatedMonthlyIncome * 12, score=d.CreditScoreRangeLower + 10)
    d = d[(d.income >= 1000) & d.DebtToIncomeRatio.notna() & (d.score >= 300)]
    x = f.matrix(
        d.score,
        d.income,
        d.LoanOriginalAmount,
        d.DebtToIncomeRatio * 100,
        [employment(m) for m in d.EmploymentStatusDuration],
        np.where(d.IsBorrowerHomeowner, "Mortgage", "Rent"),
        d["ListingCategory (numeric)"].map(PURPOSE).fillna("other"),
    )
    p = scoring._probability(scoring.booster().predict(x, raw_score=True))
    y = (d.LoanStatus != "Completed").to_numpy()
    result = {}
    for name, rows in (("usual", (d.score >= scoring.MIN_SCORE).to_numpy()), ("low_score", (d.score < scoring.MIN_SCORE).to_numpy())):
        result[name] = {
            "loans": int(rows.sum()),
            "auc": float(roc_auc_score(y[rows], p[rows])),
            "predicted": float(p[rows].mean()),
            "actual": float(y[rows].mean()),
        }
    print(json.dumps(result, indent=1))
    path = scoring.FOLDER / "card.json"
    card = json.loads(path.read_text(encoding="utf-8")) | {"second_lender": result}
    path.write_text(json.dumps(card, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
