"""
Trains the loan default model on real Lending Club loans and writes everything the app needs.

    python training/train.py            downloads the data (168 MB) the first time

It learns from loans issued up to 2014, uses the first half of 2015 to decide when to stop and to
calibrate, and is judged only on loans issued after that, which it has never seen.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from loanpredict import features as f  # noqa: E402

URL = "https://zenodo.org/api/records/11295916/files/LC_loans_granting_model_dataset.csv/content"
MD5 = "b019384d6bc65bf2a3e839362e4ff502"
OUT = ROOT / "backend" / "loanpredict" / "model"


def download(path: Path) -> None:
    if not path.exists():
        print("Downloading the data, 168 MB")
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, path)
    digest = hashlib.md5(path.read_bytes()).hexdigest()
    if digest != MD5:
        sys.exit(f"{path} is incomplete or changed (MD5 {digest}). Delete it and run this again.")


def load(path: Path) -> pd.DataFrame:
    columns = ["issue_d", "revenue", "dti_n", "loan_amnt", "fico_n", "emp_length", "purpose", "home_ownership_n", "Default"]
    raw = pd.read_csv(path, usecols=columns)
    data = pd.DataFrame(
        {
            "issued": pd.to_datetime(raw.issue_d, format="%b-%Y"),
            "credit_score": raw.fico_n,
            "income": raw.revenue,
            "amount": raw.loan_amnt,
            "dti": raw.dti_n,
            "employment": raw.emp_length.where(raw.emp_length != "NI", f.NOT_STATED),
            "home": raw.home_ownership_n.str.capitalize(),
            "purpose": raw.purpose,
            "default": raw.Default.astype(int),
        }
    )
    # Values such as 999 are placeholders for a ratio that could not be worked out.
    clean = data[(data.dti.between(0, 100)) & (data.income >= 1000)].reset_index(drop=True)
    print(f"{len(raw):,} loans, {len(raw) - len(clean):,} left out for unusable income or debt figures")
    return clean


def inputs(d: pd.DataFrame) -> np.ndarray:
    return f.matrix(d.credit_score, d.income, d.amount, d.dti, d.employment, d.home, d.purpose)


def logit(p):
    return np.log(p / (1 - p))


def ks(y, p):
    fpr, tpr, _ = roc_curve(y, p)
    return float((tpr - fpr).max())


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--data", type=Path, default=ROOT / "training" / "data" / "lending_club.csv")
    path = args.parse_args().data
    download(path)
    data = load(path)

    train = data[data.issued < "2015-01-01"]
    tune = data[(data.issued >= "2015-01-01") & (data.issued < "2015-07-01")]
    test = data[data.issued >= "2015-07-01"]
    x_train, x_tune, x_test = inputs(train), inputs(tune), inputs(test)
    print(f"train {len(train):,}  tune {len(tune):,}  test {len(test):,}")

    params = {
        "objective": "binary",
        "metric": "binary_logloss",
        "learning_rate": 0.05,
        "num_leaves": 31,
        "min_data_in_leaf": 500,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "lambda_l2": 5,
        "max_bin": 127,
        "cat_smooth": 50,
        "seed": 7,
        "deterministic": True,
        "force_row_wise": True,
        "monotone_constraints": [f.MONOTONE.get(name, 0) for name in f.FEATURES],
        "monotone_constraints_method": "advanced",
        "verbosity": -1,
    }
    options = {"feature_name": f.FEATURES, "categorical_feature": f.CATEGORICAL, "free_raw_data": False}
    fit = lgb.Dataset(x_train, train.default, **options)
    model = lgb.train(
        params, fit, 1500, valid_sets=[lgb.Dataset(x_tune, tune.default, reference=fit, **options)], callbacks=[lgb.early_stopping(50, verbose=False)]
    )

    # Two numbers that line the raw scores up with how often loans really defaulted.
    raw_tune = model.predict(x_tune, raw_score=True)
    line = LogisticRegression(C=1e6).fit(raw_tune.reshape(-1, 1), tune.default)
    slope, shift = float(line.coef_[0, 0]), float(line.intercept_[0])
    p = 1 / (1 + np.exp(-(slope * model.predict(x_test, raw_score=True) + shift)))
    y = test.default.to_numpy()

    # Simple comparisons, so the score means something.
    def plain(d):
        x = inputs(d)
        columns = [x[:, 0], np.log(x[:, 1]), np.log(x[:, 2]), x[:, 3], x[:, 4], np.nan_to_num(x[:, 5], nan=-1), np.isnan(x[:, 5])]
        columns += [x[:, 6] == i for i in range(len(f.HOME))] + [x[:, 7] == i for i in range(len(f.PURPOSES))]
        return np.column_stack(columns).astype(float)

    simple = make_pipeline(StandardScaler(), LogisticRegression(max_iter=300)).fit(plain(train), train.default)
    p_simple = simple.predict_proba(plain(test))[:, 1]

    order = np.argsort(p)
    groups = [{"predicted": float(p[i].mean()), "actual": float(y[i].mean()), "loans": len(i)} for i in np.array_split(order, 10)]
    fpr, tpr, _ = roc_curve(y, p)
    grid = np.linspace(0, 1, 41)
    cuts = []
    for cut in range(5, 61):
        below = p < cut / 100
        cuts.append(
            {
                "cut": cut,
                "share": float(below.mean()),
                "default_rate": float(y[below].mean()) if below.any() else None,
                "caught": float(y[~below].sum() / y.sum()),
            }
        )
    years = [
        {"year": int(year), "loans": int(len(i)), "default_rate": float(y[i].mean()), "predicted": float(p[i].mean()), "auc": float(roc_auc_score(y[i], p[i]))}
        for year, i in test.reset_index(drop=True).groupby(test.issued.dt.year.to_numpy()).indices.items()
    ]
    contributions = np.abs(model.predict(x_test[:100000], pred_contrib=True)[:, :-1]).mean(axis=0)

    metrics = {
        "auc": float(roc_auc_score(y, p)),
        "ks": ks(y, p),
        "brier": float(brier_score_loss(y, p)),
        "brier_constant": float(brier_score_loss(y, np.full(len(y), train.default.mean()))),
        "auc_score_only": float(roc_auc_score(y, -test.credit_score)),
        "auc_logistic": float(roc_auc_score(y, p_simple)),
        "default_rate": float(y.mean()),
        "predicted_rate": float(p.mean()),
    }
    print(json.dumps(metrics, indent=1), model.best_iteration, "trees")
    print(pd.DataFrame(groups).round(3).to_string(), pd.DataFrame(years).round(3).to_string(), sep="\n")
    print(pd.DataFrame(cuts).iloc[::5].round(3).to_string())
    print(dict(zip(f.FEATURES, contributions.round(3), strict=True)))

    OUT.mkdir(parents=True, exist_ok=True)
    model.save_model(OUT / "model.txt", num_iteration=model.best_iteration)
    typical = {name: [float(v) for v in train[name].quantile([0.005, 0.995])] for name in ["credit_score", "income", "amount", "dti"]}
    card = {
        "version": "3.0",
        "slope": slope,
        "shift": shift,
        "typical": typical,
        "trees": model.best_iteration,
        "loans": {"train": len(train), "tune": len(tune), "test": len(test)},
        "metrics": metrics,
        "groups": groups,
        "roc": [[float(v), float(np.interp(v, fpr, tpr))] for v in grid],
        "cuts": cuts,
        "years": years,
        "importance": {k: float(v) for k, v in zip(f.FEATURES, contributions, strict=True)},
    }
    (OUT / "card.json").write_text(json.dumps(card, indent=1), encoding="utf-8")

    # Real loans the model has not seen, with what happened to them, for the demo and for trying the upload.
    # Loans from 2015 have had time to finish; later ones are only partly settled.
    settled = test[test.issued < "2016-01-01"].sample(300, random_state=11)
    settled[["credit_score", "income", "amount", "dti", "employment", "home", "purpose", "default"]].assign(
        outcome=np.where(settled.default == 1, "Defaulted", "Repaid")
    ).drop(columns="default").to_csv(OUT / "sample_loans.csv", index=False)


if __name__ == "__main__":
    main()
