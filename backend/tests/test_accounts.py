from datetime import timedelta

from conftest import LOAN, PERSON
from sqlalchemy import select, update

from loanpredict.db import Login, SessionLocal, User, now
from loanpredict.security import COOKIE

SIGN_IN = {"email": PERSON["email"], "password": PERSON["password"]}


def test_sign_up_sign_out_and_sign_in(visitor):
    client = visitor()
    assert client.get("/api/me").status_code == 401
    created = client.post("/api/auth/signup", json=PERSON)
    assert created.status_code == 201
    assert created.json() == {"name": "Asha", "email": "asha@example.com", "guest": False, "low_below": 15, "high_from": 30}
    assert client.get("/api/me").json()["name"] == "Asha"
    old = client.cookies[COOKIE]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401
    # The old cookie is worthless after signing out, even if someone copied it.
    assert client.get("/api/me", headers={"cookie": f"{COOKIE}={old}"}).status_code == 401
    # Capitals and spaces around the email do not matter.
    assert client.post("/api/auth/login", json=SIGN_IN | {"email": " Asha@Example.COM "}).status_code == 200
    assert client.get("/api/me").status_code == 200


def test_cookie_cannot_be_read_by_scripts_and_is_secure_over_https(visitor):
    plain = visitor().post("/api/auth/signup", json=PERSON).headers["set-cookie"].lower()
    assert "httponly" in plain and "samesite=lax" in plain and "secure" not in plain
    https = visitor().post("/api/auth/login", json=SIGN_IN, headers={"x-forwarded-proto": "https"}).headers["set-cookie"].lower()
    assert "secure" in https


def test_wrong_sign_in_says_the_same_for_unknown_people(user, visitor):
    wrong = visitor().post("/api/auth/login", json=SIGN_IN | {"password": "not this one"})
    unknown = visitor().post("/api/auth/login", json=SIGN_IN | {"email": "nobody@example.com"})
    assert (wrong.status_code, unknown.status_code) == (401, 401)
    assert wrong.json() == unknown.json() == {"detail": "Wrong email or password"}


def test_guessing_passwords_is_stopped(user, visitor):
    client = visitor()
    for _ in range(10):
        assert client.post("/api/auth/login", json=SIGN_IN | {"password": "guess"}).status_code == 401
    blocked = client.post("/api/auth/login", json=SIGN_IN)
    assert blocked.status_code == 429 and "Try again in" in blocked.json()["detail"]


def test_bad_sign_up_is_explained(user, visitor):
    client = visitor()
    bad = client.post("/api/auth/signup", json={"name": " ", "email": "asha", "password": "short"})
    assert bad.status_code == 422
    assert bad.json()["fields"] == {
        "name": "is required",
        "email": "Enter an email address, like name@example.com",
        "password": "must have at least 8 characters",
    }
    taken = client.post("/api/auth/signup", json=PERSON | {"email": "ASHA@example.com"})
    assert taken.status_code == 409 and "already an account" in taken.json()["detail"]


def test_password_is_never_stored_or_returned(user):
    with SessionLocal() as db:
        assert PERSON["password"] not in db.scalar(select(User)).password_hash
        assert user.cookies[COOKIE] != db.scalar(select(Login)).token_hash


def test_expired_session(user):
    with SessionLocal() as db:
        db.execute(update(Login).values(expires_at=now() - timedelta(minutes=1)))
        db.commit()
    assert user.get("/api/me").status_code == 401


def test_changing_the_password_signs_out_other_places(user, visitor):
    other = visitor()
    other.post("/api/auth/login", json=SIGN_IN)
    assert user.post("/api/me/password", json={"current": "wrong", "new": "another password"}).status_code == 400
    assert user.post("/api/me/password", json={"current": PERSON["password"], "new": "another password"}).status_code == 204
    assert user.get("/api/me").status_code == 200
    assert other.get("/api/me").status_code == 401
    assert visitor().post("/api/auth/login", json=SIGN_IN).status_code == 401
    assert visitor().post("/api/auth/login", json=SIGN_IN | {"password": "another password"}).status_code == 200


def test_people_only_see_their_own_loans(user, visitor):
    loan = user.post("/api/assessments", json=LOAN).json()
    other = visitor()
    other.post("/api/auth/signup", json=PERSON | {"email": "ravi@example.com"})
    assert other.get("/api/assessments").json()["total"] == 0
    assert other.get(f"/api/assessments/{loan['id']}").status_code == 404
    assert other.patch(f"/api/assessments/{loan['id']}", json={"decision": "approved"}).status_code == 404
    assert other.delete(f"/api/assessments/{loan['id']}").status_code == 404
    assert "Asha Rao" not in other.get("/api/assessments.csv").text


def test_guest_gets_real_loans_and_can_keep_them(visitor):
    client = visitor()
    assert client.post("/api/auth/guest").json()["guest"] is True
    names = {row["applicant"] for page in (1, 2, 3) for row in client.get(f"/api/assessments?page={page}").json()["items"]}
    assert names == {f"Loan {n}" for n in range(1, 61)}
    overview = client.get("/api/overview").json()
    assert overview["total"] == 60 and sum(v["loans"] for v in overview["known"].values()) == 60
    assert client.post("/api/me/keep", json=PERSON).json()["guest"] is False
    again = visitor()
    assert again.post("/api/auth/login", json=SIGN_IN).status_code == 200
    assert again.get("/api/assessments").json()["total"] == 60


def test_old_guests_are_removed(visitor):
    visitor().post("/api/auth/guest")
    with SessionLocal() as db:
        db.execute(update(User).values(created_at=now() - timedelta(hours=25)))
        db.commit()
    visitor().post("/api/auth/guest")
    with SessionLocal() as db:
        assert len(db.scalars(select(User)).all()) == 1


def test_delete_account_removes_everything(user, visitor):
    user.post("/api/assessments", json=LOAN)
    assert user.post("/api/me/delete", json={"password": "wrong"}).status_code == 400
    assert user.post("/api/me/delete", json={"password": PERSON["password"]}).status_code == 204
    assert user.get("/api/me").status_code == 401
    assert visitor().post("/api/auth/login", json=SIGN_IN).status_code == 401
    # The email is free again, and nothing of the old account comes back.
    client = visitor()
    client.post("/api/auth/signup", json=PERSON)
    assert client.get("/api/assessments").json()["total"] == 0


def test_other_websites_cannot_act_for_you(user):
    assert user.post("/api/assessments", json=LOAN, headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_everything_needs_an_account(visitor):
    client = visitor()
    for method, path in [
        ("get", "/api/overview"),
        ("get", "/api/assessments"),
        ("get", "/api/assessments.csv"),
        ("get", "/api/batches"),
        ("post", "/api/score"),
        ("post", "/api/assessments"),
        ("delete", "/api/batches/1"),
    ]:
        assert getattr(client, method)(path).status_code == 401, path
