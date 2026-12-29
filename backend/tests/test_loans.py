import csv
import io
import json

import numpy as np
import pytest
from conftest import LOAN

from loanpredict import features, scoring, spreadsheet

ONE = {k: v for k, v in LOAN.items() if k != "applicant"}


def probability(**changes):
    return scoring.score([ONE | changes])[0]["probability"]


def test_risk_moves_the_way_it_should():
    for key, values in {"credit_score": [660, 690, 720, 760, 800], "income": [30000, 50000, 80000, 150000]}.items():
        results = [probability(**{key: v}) for v in values]
        assert results == sorted(results, reverse=True) and results[0] > results[-1], key
    for key, values in {"amount": [2000, 8000, 16000, 30000], "dti": [2, 12, 22, 35]}.items():
        results = [probability(**{key: v}) for v in values]
        assert results == sorted(results) and results[0] < results[-1], key


def test_reasons_add_up_to_the_score():
    result = scoring.score([ONE])[0]
    card = scoring.card()
    base = scoring.booster().predict(scoring._matrix([ONE]), pred_contrib=True)[0][-1] * card["slope"] + card["shift"]
    total = base + sum(r["effect"] for r in result["reasons"])
    assert 1 / (1 + np.exp(-total)) == pytest.approx(result["probability"], abs=1e-3)
    assert len({r["factor"] for r in result["reasons"]}) == 7


def test_scores_agree_with_what_really_happened():
    with (scoring.FOLDER / "sample_loans.csv").open("rb") as file:
        loans, problems = spreadsheet.read(file.read(), 1000)
    assert len(loans) == 300 and not problems
    p = np.array([r["probability"] for r in scoring.score(loans)])
    bad = np.array([loan["outcome"] == "Defaulted" for loan in loans])
    order = np.argsort(p)
    assert bad[order[200:]].mean() > 1.5 * bad[order[:100]].mean()
    assert p.mean() == pytest.approx(bad.mean(), abs=0.06)


def test_published_numbers_are_sound():
    card = scoring.card()
    assert card["metrics"]["auc"] > card["metrics"]["auc_score_only"] + 0.05
    rates = [g["actual"] for g in card["groups"]]
    assert rates == sorted(rates)
    assert "second_lender" in card
    json.dumps(card, allow_nan=False)


def test_low_scores_always_go_to_a_person(user):
    result = user.post("/api/score", json=ONE | {"credit_score": 600, "amount": 1000, "income": 200000, "dti": 1}).json()
    assert result["risk"] != "low" and result["largest_low_risk_amount"] is None
    assert "probably higher" in result["warnings"][0]
    saved = user.post("/api/assessments", json=LOAN | {"credit_score": 600, "amount": 1000, "income": 200000, "dti": 1}).json()
    assert user.get("/api/assessments?risk=low").json()["total"] == 0
    assert user.get("/api/assessments?risk=medium").json()["items"][0]["id"] == saved["id"]


def test_largest_low_risk_amount_is_right(user):
    best = user.post("/api/score", json=ONE).json()["largest_low_risk_amount"]
    assert probability(amount=best) < 0.15
    assert best == 40000 or probability(amount=best + 500) >= 0.15


def test_life_of_an_assessment(user):
    made = user.post("/api/assessments", json=LOAN)
    assert made.status_code == 201
    row = made.json()
    assert row["risk"] == "low" and row["decision"] is None and 0 < row["probability"] < 0.15
    path = f"/api/assessments/{row['id']}"
    decided = user.patch(path, json={"decision": "approved", "note": " Checked payslips "}).json()
    assert decided["decision"] == "approved" and decided["note"] == "Checked payslips" and decided["decided_at"]
    assert user.get("/api/overview").json()["decisions"] == {"open": 0, "approved": 1, "declined": 0}
    assert user.patch(path, json={"decision": None}).json()["decided_at"] is None
    assert user.delete(path).status_code == 204
    assert user.get(path).status_code == 404


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"credit_score": 900}, "at most 850"),
        ({"credit_score": None}, "number"),
        ({"income": 0}, "at least 1,000"),
        ({"amount": 50000}, "at most 40,000"),
        ({"dti": -1}, "at least 0"),
        ({"home": "Castle"}, "must be one of"),
        ({"purpose": "fun"}, "must be one of"),
        ({"applicant": ""}, "required"),
        ({"income": "lots"}, "number"),
    ],
)
def test_wrong_values_are_explained(user, change, says):
    answer = user.post("/api/assessments", json=LOAN | change)
    assert answer.status_code == 422 and says in answer.json()["detail"], answer.json()


def test_limits_change_the_risk_everywhere(user):
    row = user.post("/api/assessments", json=LOAN).json()
    percent = int(row["probability"] * 100)
    assert user.patch("/api/me", json={"low_below": 40, "high_from": 30}).status_code == 422
    assert user.get("/api/me").json()["low_below"] == 15
    user.patch("/api/me", json={"low_below": 5, "high_from": max(6, percent)})
    assert user.get(f"/api/assessments/{row['id']}").json()["risk"] in ("medium", "high")
    assert user.get("/api/assessments?risk=low").json()["total"] == 0


def test_search_filter_sort_and_pages(user):
    for i in range(30):
        user.post("/api/assessments", json=LOAN | {"applicant": f"Person {i:02}", "amount": 1000 + i * 1000, "purpose": "car" if i % 2 else "medical"})
    first = user.get("/api/assessments").json()
    assert (first["total"], first["pages"], len(first["items"])) == (30, 2, 25)
    assert len(user.get("/api/assessments?page=99").json()["items"]) == 5
    assert user.get("/api/assessments?q=person 07").json()["total"] == 1
    assert user.get("/api/assessments?q=medical").json()["total"] == 15
    assert user.get("/api/assessments?q=%25").json()["total"] == 0
    assert user.get("/api/assessments?sort=largest").json()["items"][0]["amount"] == 30000
    risky = [r["probability"] for r in user.get("/api/assessments?sort=riskiest").json()["items"]]
    assert risky == sorted(risky, reverse=True)
    assert user.get("/api/assessments/99999999999999999999").status_code == 422


def upload(client, text, name="loans.csv"):
    content = text if isinstance(text, bytes) else text.encode()
    return client.post("/api/batches", files={"file": (name, content, "text/csv")})


def test_upload_the_real_loans_and_download_the_results(user):
    sample = user.get("/api/sample.csv").content
    result = upload(user, sample, "real.csv").json()
    assert result["problems"] == [] and result["batch"]["loans"] == 300
    batch = result["batch"]["id"]
    assert result["batch"]["low"] + result["batch"]["medium"] + result["batch"]["high"] == 300
    rows = list(csv.DictReader(io.StringIO(user.get(f"/api/assessments.csv?batch={batch}").content.decode("utf-8-sig"))))
    assert len(rows) == 300 and rows[0]["applicant"] == "Loan 1" and rows[0]["outcome"] in ("Repaid", "Defaulted")
    # One at a time gives exactly the same answer as the whole file.
    one = user.get(f"/api/assessments?batch={batch}&q=Loan 17").json()["items"][-1]
    alone = user.post("/api/score", json={k: one[k] for k in ONE}).json()
    assert alone["probability"] == one["probability"]
    assert user.delete(f"/api/batches/{batch}").status_code == 204
    assert user.get("/api/assessments").json()["total"] == 0


def test_upload_reports_bad_lines_and_keeps_good_ones(user):
    text = 'Name;FICO;Annual Income;Loan Amount;DTI;Emp Length;Home Ownership;Loan Purpose\nZoë;720;"$85,000";9000;12%;12;rent;Credit card payoff\nBad;999;50000;9000;12;2 years;rent;car\nWorse;700;abc;;12;2;rent;yacht\n\n'
    result = upload(user, text).json()
    assert result["batch"]["loans"] == 1
    row = user.get("/api/assessments").json()["items"][0]
    assert (row["applicant"], row["income"], row["employment"], row["home"], row["purpose"]) == ("Zoë", 85000, "10+ years", "Rent", "credit_card")
    assert [p["line"] for p in result["problems"]] == [3, 4]
    assert "at most 850" in result["problems"][0]["problem"]
    assert "“abc” is not understood" in result["problems"][1]["problem"] and "Loan amount is empty" in result["problems"][1]["problem"]


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (b"", "Missing"),
        (b"a,b\n1,2", "Missing"),
        (b"PK\x03\x04\x00\x00", "not a CSV"),
        (b"credit_score,income,amount,dti,home,purpose\n", "no loans"),
        (b"credit_score,income,amount,dti,home,purpose\n" + b"700,50000,9000,1,Rent,car\n" * 5001, "more than 5,000"),
        (b"x" * 2_000_001, "larger than 2 MB"),
    ],
)
def test_unusable_files_are_explained(user, content, says):
    answer = upload(user, content)
    assert answer.status_code in (413, 422) and says in answer.json()["detail"], answer.json()
    assert user.get("/api/batches").json() == []


def test_downloads_cannot_run_formulas(user):
    user.post("/api/assessments", json=LOAN | {"applicant": "=HYPERLINK(1)"})
    assert "'=HYPERLINK(1)" in user.get("/api/assessments.csv").text


def test_every_choice_can_be_scored(user):
    options = user.get("/api/options").json()
    assert len(options["purpose"]) == len(features.PURPOSES)
    for key in ("employment", "home"):
        for value in options[key]:
            assert user.post("/api/score", json=ONE | {key: value}).status_code == 200


def test_pages_and_unknown_addresses(visitor):
    client = visitor()
    assert client.get("/api/nothing").status_code == 404
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/..%2f..%2fREADME.md").status_code in (200, 503)
    assert "# " not in client.get("/..%2f..%2fREADME.md").text[:2]
