import os
import tempfile
from pathlib import Path

# Each parallel worker gets its own database. Set TEST_DATABASE_URL to run on PostgreSQL instead, without -n.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{Path(tempfile.mkdtemp(prefix='loanpredict-')).as_posix()}/test.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from loanpredict import main, security  # noqa: E402
from loanpredict.db import Base, User, engine  # noqa: E402

# Real strength is slow on purpose; tests do not need that.
security._COST["n"] = 2**4
security._NOBODY = security.hash_password("nobody")
Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)

LOAN = {
    "applicant": "Asha Rao",
    "credit_score": 742,
    "income": 85000,
    "amount": 9000,
    "dti": 12,
    "employment": "10+ years",
    "home": "Mortgage",
    "purpose": "debt_consolidation",
}
PERSON = {"name": "Asha", "email": "asha@example.com", "password": "a long password"}


@pytest.fixture(autouse=True)
def clean():
    with engine.begin() as connection:
        connection.execute(delete(User))
    security.wrong_passwords.events.clear()
    security.new_accounts.events.clear()


@pytest.fixture
def visitor():
    def new():
        return TestClient(main.app)

    return new


@pytest.fixture
def user(visitor):
    client = visitor()
    assert client.post("/api/auth/signup", json=PERSON).status_code == 201
    return client
