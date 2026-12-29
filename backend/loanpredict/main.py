"""The web app: the API under /api, and the built frontend for every other address."""

import csv
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import case, delete, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config, scoring, spreadsheet
from . import features as f
from .db import Assessment, Base, Batch, User, engine, get_db, now
from .schemas import Decision, DeleteAccount, Keep, Loan, NewAssessment, NewPassword, Profile, SignIn, SignUp
from .security import (
    SessionToken,
    check_password,
    client,
    current_user,
    end_other_sessions,
    end_session,
    hash_password,
    new_accounts,
    start_session,
    wrong_passwords,
)

Db = Annotated[Session, Depends(get_db)]
Me = Annotated[User, Depends(current_user)]
Risk = Literal["low", "medium", "high"]
BatchFilter = Annotated[int | None, Query(ge=1, le=2**31 - 1)]
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(engine)
    scoring.booster()
    yield


app = FastAPI(title="LoanPredict", version=scoring.card()["version"], lifespan=lifespan, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")


@app.middleware("http")
async def protect(request: Request, call_next):
    # Other websites must not be able to act for someone who is signed in here.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return JSONResponse({"detail": "Requests from other websites are not allowed"}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, error: RequestValidationError):
    fields = {}
    for e in error.errors():
        fields.setdefault(str(e["loc"][-1]), spreadsheet.message(e))
    detail = ". ".join(f"{name.replace('_', ' ').capitalize()} {text}" if text[:1].islower() else text for name, text in fields.items())
    return JSONResponse({"detail": detail, "fields": fields}, 422)


# --- Accounts -------------------------------------------------------------------------------------------------------


def user_view(user: User) -> dict:
    return {"name": user.name, "email": None if user.guest else user.email, "guest": user.guest, "low_below": user.low_below, "high_from": user.high_from}


@app.post("/api/auth/signup", status_code=201)
def sign_up(body: SignUp, request: Request, response: Response, db: Db):
    new_accounts.check(client(request))
    user = User(name=body.name, email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    commit_email(db)
    new_accounts.add(client(request))
    start_session(db, user, request, response)
    return user_view(user)


def commit_email(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "There is already an account with this email. Sign in instead.") from None


@app.post("/api/auth/login")
def log_in(body: SignIn, request: Request, response: Response, db: Db):
    email = body.email.strip().lower()
    key = f"{client(request)} {email}"
    wrong_passwords.check(key)
    user = db.scalar(select(User).where(User.email == email, User.guest.is_(False)))
    if not check_password(body.password, user.password_hash if user else None):
        wrong_passwords.add(key)
        raise HTTPException(401, "Wrong email or password")
    wrong_passwords.clear(key)
    start_session(db, user, request, response)
    return user_view(user)


@app.post("/api/auth/guest", status_code=201)
def guest(request: Request, response: Response, db: Db):
    """A private, temporary account that already holds real example loans."""
    new_accounts.check(client(request))
    new_accounts.add(client(request))
    db.execute(delete(User).where(User.guest, User.created_at < now() - timedelta(hours=config.GUEST_HOURS)))
    user = User(name="Guest", email=f"guest-{random.SystemRandom().getrandbits(64):x}", guest=True)
    db.add(user)
    db.flush()
    with (scoring.FOLDER / "sample_loans.csv").open("rb") as file:
        loans, _ = spreadsheet.read(file.read(), config.MAX_ROWS)
    batch = Batch(user_id=user.id, name="Example: real Lending Club loans from 2015")
    db.add(batch)
    db.flush()
    save(db, user, loans[:60], batch)
    start_session(db, user, request, response)
    return user_view(user)


@app.post("/api/auth/logout", status_code=204)
def log_out(response: Response, db: Db, token: SessionToken = None):
    end_session(db, token, response)


@app.get("/api/me")
def me(user: Me):
    return user_view(user)


@app.patch("/api/me")
def update_me(body: Profile, user: Me, db: Db):
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(user, key, value)
    if user.low_below >= user.high_from:
        raise HTTPException(422, "The high risk limit must be above the low risk limit")
    db.commit()
    return user_view(user)


@app.post("/api/me/keep")
def keep(body: Keep, user: Me, db: Db):
    if not user.guest:
        raise HTTPException(400, "This is already a full account")
    user.name, user.email, user.password_hash, user.guest = body.name, body.email, hash_password(body.password), False
    commit_email(db)
    return user_view(user)


@app.post("/api/me/password", status_code=204)
def change_password(body: NewPassword, user: Me, db: Db, token: SessionToken = None):
    require_password(user, body.current)
    user.password_hash = hash_password(body.new)
    db.commit()
    end_other_sessions(db, user, token)


@app.post("/api/me/delete", status_code=204)
def delete_account(body: DeleteAccount, response: Response, user: Me, db: Db):
    if not user.guest:
        require_password(user, body.password)
    db.delete(user)
    db.commit()
    end_session(db, None, response)


def require_password(user: User, password: str) -> None:
    key = f"account {user.id}"
    wrong_passwords.check(key)
    if not check_password(password, user.password_hash):
        wrong_passwords.add(key)
        raise HTTPException(400, "That is not your current password")
    wrong_passwords.clear(key)


# --- Scoring --------------------------------------------------------------------------------------------------------


def risk_of(p: float, credit_score: int, user: User) -> Risk:
    if p >= user.high_from / 100:
        return "high"
    # Below this score the model is too optimistic, so it never calls a loan low risk.
    return "low" if p < user.low_below / 100 and credit_score >= scoring.MIN_SCORE else "medium"


def risk_column(user: User):
    return case(
        (Assessment.probability >= user.high_from / 100, "high"),
        ((Assessment.probability < user.low_below / 100) & (Assessment.credit_score >= scoring.MIN_SCORE), "low"),
        else_="medium",
    )


def save(db: Session, user: User, loans: list[dict], batch: Batch | None = None) -> list[Assessment]:
    rows = [
        Assessment(user_id=user.id, batch_id=batch.id if batch else None, model_version=scoring.card()["version"], **loan, **result)
        for loan, result in zip(loans, scoring.score(loans), strict=True)
    ]
    db.add_all(rows)
    db.flush()
    return rows


FIELDS = [
    "id",
    "applicant",
    "credit_score",
    "income",
    "amount",
    "dti",
    "employment",
    "home",
    "purpose",
    "probability",
    "decision",
    "outcome",
    "created_at",
    "batch_id",
]


def view(row: Assessment, user: User, full: bool = False) -> dict:
    data = {key: getattr(row, key) for key in FIELDS} | {"risk": risk_of(row.probability, row.credit_score, user)}
    if full:
        data |= {"reasons": row.reasons, "warnings": row.warnings, "note": row.note, "decided_at": row.decided_at, "model_version": row.model_version}
        data["largest_low_risk_amount"] = largest(data, user)
    return data


def largest(loan: dict, user: User) -> int | None:
    if loan["credit_score"] < scoring.MIN_SCORE:
        return None
    return scoring.largest_amount({key: loan[key] for key in Loan.model_fields}, user.low_below / 100)


def mine(db: Session, user: User, assessment_id: int) -> Assessment:
    row = db.scalar(select(Assessment).where(Assessment.id == assessment_id, Assessment.user_id == user.id))
    if not row:
        raise HTTPException(404, "This assessment does not exist")
    return row


@app.get("/api/options")
def options():
    return {"employment": [*f.EMPLOYMENT, f.NOT_STATED], "home": f.HOME, "purpose": [{"value": k, "label": v} for k, v in f.PURPOSES.items()]}


@app.post("/api/score")
def score(body: Loan, user: Me):
    """Scores without saving, for trying out other values."""
    loan = body.model_dump()
    result = scoring.score([loan])[0]
    return result | {"risk": risk_of(result["probability"], loan["credit_score"], user), "largest_low_risk_amount": largest(loan, user)}


@app.post("/api/assessments", status_code=201)
def create(body: NewAssessment, user: Me, db: Db):
    row = save(db, user, [body.model_dump()])[0]
    db.commit()
    return view(row, user, full=True)


SORTS = {
    "newest": (Assessment.created_at.desc(), Assessment.id),
    "riskiest": (Assessment.probability.desc(), Assessment.id),
    "safest": (Assessment.probability, Assessment.id),
    "largest": (Assessment.amount.desc(), Assessment.id),
}


def filtered(user: User, q: str, risk: Risk | None, decision: str | None, batch: int | None):
    query = select(Assessment).where(Assessment.user_id == user.id)
    if q.strip():
        safe = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(
            or_(func.lower(Assessment.applicant).like(f"%{safe}%", escape="\\"), Assessment.purpose.like(f"%{safe.replace(' ', chr(92) + '_')}%", escape="\\"))
        )
    if risk:
        query = query.where(risk_column(user) == risk)
    if decision:
        query = query.where(Assessment.decision.is_(None) if decision == "open" else Assessment.decision == decision)
    if batch:
        query = query.where(Assessment.batch_id == batch)
    return query


Decided = Literal["open", "approved", "declined"]


@app.get("/api/assessments")
def listing(
    user: Me,
    db: Db,
    q: str = "",
    risk: Risk | None = None,
    decision: Decided | None = None,
    batch: BatchFilter = None,
    sort: Literal["newest", "riskiest", "safest", "largest"] = "newest",
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
):
    size = 25
    query = filtered(user, q, risk, decision, batch)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    pages = max(1, -(-total // size))
    page = min(page, pages)
    rows = db.scalars(query.order_by(*SORTS[sort]).offset((page - 1) * size).limit(size)).all()
    return {"items": [view(r, user) for r in rows], "total": total, "page": page, "pages": pages}


@app.get("/api/assessments.csv")
def export(user: Me, db: Db, q: str = "", risk: Risk | None = None, decision: Decided | None = None, batch: BatchFilter = None):
    rows = db.scalars(filtered(user, q, risk, decision, batch).order_by(Assessment.id)).all()
    header = [
        "applicant",
        "credit_score",
        "income",
        "amount",
        "dti",
        "employment",
        "home",
        "purpose",
        "default_risk_percent",
        "risk",
        "main_reason",
        "decision",
        "note",
        "outcome",
        "assessed_on",
    ]
    lines = (
        [
            r.applicant,
            r.credit_score,
            r.income,
            r.amount,
            r.dti,
            r.employment,
            r.home,
            r.purpose,
            round(r.probability * 100, 1),
            risk_of(r.probability, r.credit_score, user),
            f"{r.reasons[0]['factor']} {'raises' if r.reasons[0]['effect'] > 0 else 'lowers'} the risk",
            r.decision or "open",
            r.note,
            r.outcome or "",
            r.created_at.date().isoformat(),
        ]
        for r in rows
    )
    return csv_file("loan-assessments.csv", spreadsheet.write(header, lines))


def csv_file(name: str, content: str) -> Response:
    return Response(content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/assessments/{assessment_id}")
def detail(assessment_id: Id, user: Me, db: Db):
    return view(mine(db, user, assessment_id), user, full=True)


@app.patch("/api/assessments/{assessment_id}")
def decide(assessment_id: Id, body: Decision, user: Me, db: Db):
    row = mine(db, user, assessment_id)
    row.decision, row.note, row.decided_at = body.decision, body.note.strip(), now() if body.decision else None
    db.commit()
    return view(row, user, full=True)


@app.delete("/api/assessments/{assessment_id}", status_code=204)
def remove(assessment_id: Id, user: Me, db: Db):
    db.delete(mine(db, user, assessment_id))
    db.commit()


# --- Files of loans -------------------------------------------------------------------------------------------------


@app.post("/api/batches", status_code=201)
def upload(file: UploadFile, user: Me, db: Db):
    content = file.file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 2 MB. Split it into smaller files.")
    try:
        loans, problems = spreadsheet.read(content, config.MAX_ROWS)
    except spreadsheet.BadFile as error:
        raise HTTPException(422, str(error)) from error
    summary = None
    if loans:
        batch = Batch(user_id=user.id, name=(file.filename or "Upload")[:120])
        db.add(batch)
        db.flush()
        save(db, user, loans, batch)
        db.commit()
        summary = next(b for b in batches(user, db) if b["id"] == batch.id)
    return {"batch": summary, "problems": problems}


@app.get("/api/batches")
def batches(user: Me, db: Db):
    risk = risk_column(user)
    count = lambda level: func.sum(case((risk == level, 1), else_=0))  # noqa: E731
    rows = db.execute(
        select(
            Batch.id,
            Batch.name,
            Batch.created_at,
            func.count(Assessment.id).label("loans"),
            func.sum(Assessment.amount).label("amount"),
            func.avg(Assessment.probability).label("average"),
            count("low").label("low"),
            count("medium").label("medium"),
            count("high").label("high"),
        )
        .join(Assessment, Assessment.batch_id == Batch.id)
        .where(Batch.user_id == user.id)
        .group_by(Batch.id, Batch.name, Batch.created_at)
        .order_by(Batch.id.desc())
    )
    return [dict(r._mapping) for r in rows]


@app.delete("/api/batches/{batch_id}", status_code=204)
def remove_batch(batch_id: Id, user: Me, db: Db):
    if not db.execute(delete(Batch).where(Batch.id == batch_id, Batch.user_id == user.id)).rowcount:
        raise HTTPException(404, "This upload does not exist")
    db.commit()


@app.get("/api/template.csv")
def template():
    return csv_file(
        "loan-template.csv",
        spreadsheet.write(
            ["applicant", "credit_score", "income", "amount", "dti", "employment", "home", "purpose"],
            [
                ["Example A", 742, 85000, 12000, 14.5, "10+ years", "Mortgage", "debt_consolidation"],
                ["Example B", 668, 41000, 15000, 27, "2 years", "Rent", "credit_card"],
            ],
        ),
    )


@app.get("/api/sample.csv")
def sample():
    with (scoring.FOLDER / "sample_loans.csv").open(encoding="utf-8", newline="") as file:
        header, *rows = csv.reader(file)
    return csv_file("real-loans.csv", spreadsheet.write(["applicant", *header], ([f"Loan {i}", *row] for i, row in enumerate(rows, 1))))


# --- Summary pages --------------------------------------------------------------------------------------------------


@app.get("/api/overview")
def overview(user: Me, db: Db):
    risk = risk_column(user)
    where = Assessment.user_id == user.id
    levels = {level: {"loans": 0, "amount": 0.0, "expected_defaults": 0.0} for level in ("low", "medium", "high")}
    for level, loans, amount, expected in db.execute(
        select(risk, func.count(), func.sum(Assessment.amount), func.sum(Assessment.probability)).where(where).group_by(risk)
    ):
        levels[level] = {"loans": loans, "amount": amount, "expected_defaults": expected}
    decisions = dict(db.execute(select(func.coalesce(Assessment.decision, "open"), func.count()).where(where).group_by(Assessment.decision)).all())
    histogram = [0] * 12
    for (p,) in db.execute(select(Assessment.probability).where(where)):
        histogram[min(int(p * 20), 11)] += 1
    waiting = db.scalars(select(Assessment).where(where, Assessment.decision.is_(None)).order_by(Assessment.probability.desc(), Assessment.id).limit(6)).all()
    known = db.execute(
        select(risk, func.count(), func.sum(case((Assessment.outcome == "Defaulted", 1), else_=0))).where(where, Assessment.outcome.is_not(None)).group_by(risk)
    ).all()
    return {
        "total": sum(v["loans"] for v in levels.values()),
        "levels": levels,
        "decisions": {k: decisions.get(k, 0) for k in ("open", "approved", "declined")},
        "histogram": histogram,
        "waiting": [view(r, user) for r in waiting],
        "known": {level: {"loans": n, "defaulted": bad} for level, n, bad in known},
    }


@app.get("/api/model")
def model():
    return scoring.card()


@app.get("/api/health")
def health(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def unknown(path: str):
    raise HTTPException(404, "There is nothing at this address")


# --- The pages ------------------------------------------------------------------------------------------------------

if (config.FRONTEND / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND / "assets"))


@app.get("/{path:path}", include_in_schema=False)
def page(path: str):
    file = (config.FRONTEND / path).resolve()
    if path and file.is_file() and file.is_relative_to(config.FRONTEND.resolve()):
        return FileResponse(file)
    index = config.FRONTEND / "index.html"
    if not index.is_file():
        return PlainTextResponse("The pages are not built yet. Run: npm run build --prefix frontend", 503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
