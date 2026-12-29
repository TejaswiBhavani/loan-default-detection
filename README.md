# LoanPredict

Estimates the chance that a loan will not be repaid, and shows what moved the estimate. The model learned from real Lending Club loans.

**Try it: https://loanpredict-sevf.onrender.com**

It runs on a free plan, so the first page can take a minute to open.

![Overview: 300 real loans sorted into low, medium and high risk](docs/overview.png)

- Create an account and sign in, or try it as a guest with 60 real loans
- Assess one application, or a CSV file with up to 5,000
- See why each loan got its estimate, and try other amounts, incomes and credit scores
- Approve or decline with a note, search and filter, and download the results
- See how well the model really does, including where it fails

![One loan: a 27.1% chance of default and what moved the estimate](docs/loan.png)

## Run it

You need Python 3.13 and Node.js 20 or newer.

```
pip install -r requirements.txt
cd frontend
npm ci
npm run build
cd ../backend
python -m loanpredict
```

Open http://localhost:8000 and create an account. Everything is saved in `data/loanpredict.db`.

With Docker instead:

```
docker build -t loanpredict .
docker run -p 8000:8000 -v loanpredict:/app/data loanpredict
```

To use PostgreSQL, set `DATABASE_URL`. Online hosts often empty their disk at every restart, so use it there.

Forgot a password? In `backend`, run `python -m loanpredict reset-password`.

## How good is the model?

It was trained on 453,804 loans issued up to 2014, tuned on 162,745 from early 2015, and then judged on 730,599 later loans it had never seen.

| | |
|---|---|
| Puts a bad loan above a good one (AUC) | 66.7% of the time |
| The same with the credit score alone | 59.7% |
| Safest tenth of loans | 6.5% defaulted |
| Riskiest tenth of loans | 41.7% defaulted |
| Expected and real default rate | 19.0% and 21.7% |

That is better than guessing and better than the credit score, but far from certain. It cannot tell what will happen to one person.

- On loans from another company, Prosper, it still ranked them usefully (AUC 65.4%) but expected too few defaults: 15.5% against 23.0%.
- Lending Club approved nobody with a credit score below 660, so the app warns about such scores and never calls them low risk.
- Age, gender, name and address are not used. The model may still treat groups differently in other ways.

This is a learning project, not a system for real lending decisions.

## How it is built

One Python program (FastAPI, SQLAlchemy, LightGBM) serves both the API and the React and TypeScript screens. The API is described at `/api/docs`.

| Folder | What is in it |
|---|---|
| `backend` | Accounts, assessments, files, the trained model, and tests |
| `frontend` | The screens |
| `training` | Downloads the real data and trains the model |

Run the tests with `pip install -r requirements-dev.txt`, then `pytest` in `backend`. To train the model again, run `python training/train.py`. It downloads 168 MB the first time.

For work on the screens, start the backend, then run `npm run dev` in `frontend`.

## Data

[Lending Club loan dataset for granting models](https://doi.org/10.5281/zenodo.11295916), 1.3 million loans from 2007 to 2018, licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). `backend/loanpredict/model/sample_loans.csv` has 300 of them, with columns renamed for the app.
